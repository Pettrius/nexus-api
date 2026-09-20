"""Migração: autorização por papel e flag de administrador da plataforma.

O que faz:
  1. Catálogo  — adiciona `tenants.is_platform_admin` e marca o tenant 'demo'.
  2. Por tenant — adiciona `roles.is_admin` e `usuarios.deve_trocar_senha`,
     cria a tabela `role_permissoes` e distribui as permissões iniciais.

Compatibilidade: nenhum usuário perde acesso. Papéis com nome de administrador
viram is_admin (acesso total); Vendedor e Caixa recebem os padrões do catálogo;
papéis customizados recebem TODAS as permissões atuais — a empresa pode restringir
depois pela tela de papéis, sem susto no dia da atualização.

Uso:  python -m app.database.migrate_permissoes
"""

from sqlalchemy import inspect, select, text

from app.catalog.models import Tenant
from app.core.permissions import (
    PERMISSOES_CAIXA,
    PERMISSOES_VENDEDOR,
    Permissao,
)
from app.database.catalog import SessionLocal
from app.database.catalog import engine as catalog_engine
from app.database.tenant import get_tenant_engine

NOMES_ADMIN = {"admin", "administrador", "administrator", "superadmin", "master"}
NOMES_VENDEDOR = {"vendedor", "vendedora", "vendas"}
NOMES_CAIXA = {"caixa", "operador de caixa"}

TODAS = [p.value for p in Permissao]


def _adicionar_coluna(engine, tabela: str, coluna: str, definicao: str) -> None:
    inspector = inspect(engine)
    if tabela not in inspector.get_table_names():
        print(f"   [--] Tabela '{tabela}' não existe neste banco; ignorando.")
        return
    existentes = {c["name"].lower() for c in inspector.get_columns(tabela)}
    if coluna.lower() in existentes:
        print(f"   [=] Coluna '{tabela}.{coluna}' já existe.")
        return
    with engine.connect() as conn:
        conn.execute(text(f"ALTER TABLE {tabela} ADD COLUMN {coluna} {definicao};"))
        conn.commit()
    print(f"   [+] Coluna '{tabela}.{coluna}' adicionada.")


def migrar_catalogo() -> None:
    print("[1/2] Catálogo de tenants")
    _adicionar_coluna(catalog_engine, "tenants", "is_platform_admin", "BOOLEAN NOT NULL DEFAULT 0")

    with catalog_engine.connect() as conn:
        resultado = conn.execute(
            text("UPDATE tenants SET is_platform_admin = 1 WHERE LOWER(identificador) = 'demo'")
        )
        conn.commit()
    if resultado.rowcount:
        print("   [+] Tenant 'demo' marcado como administrador da plataforma.")
    else:
        print(
            "   [!] Nenhum tenant 'demo' encontrado. Marque manualmente o tenant "
            "administrador com: UPDATE tenants SET is_platform_admin = 1 WHERE id = <id>;"
        )


def _permissoes_iniciais(nome_role: str) -> tuple[bool, list[str]]:
    """Decide o que um papel existente recebe. Retorna (is_admin, permissões)."""
    nome = (nome_role or "").strip().lower()
    if nome in NOMES_ADMIN:
        return True, []
    if nome in NOMES_VENDEDOR:
        return False, [p.value for p in PERMISSOES_VENDEDOR]
    if nome in NOMES_CAIXA:
        return False, [p.value for p in PERMISSOES_CAIXA]
    # Papel customizado: preserva o acesso que ele tinha antes (tudo).
    return False, TODAS


def migrar_tenant(tenant: Tenant) -> None:
    print(f"-> Tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
    engine = get_tenant_engine(tenant)

    _adicionar_coluna(engine, "roles", "is_admin", "BOOLEAN NOT NULL DEFAULT 0")
    _adicionar_coluna(engine, "usuarios", "deve_trocar_senha", "BOOLEAN NOT NULL DEFAULT 0")

    inspector = inspect(engine)
    if "role_permissoes" not in inspector.get_table_names():
        with engine.connect() as conn:
            conn.execute(text(
                """
                CREATE TABLE role_permissoes (
                    role_id INT NOT NULL,
                    permissao VARCHAR(60) NOT NULL,
                    PRIMARY KEY (role_id, permissao),
                    CONSTRAINT fk_role_permissoes_role
                        FOREIGN KEY (role_id) REFERENCES roles(id) ON DELETE CASCADE
                ) CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci
                """
            ))
            conn.commit()
        print("   [+] Tabela 'role_permissoes' criada.")
    else:
        print("   [=] Tabela 'role_permissoes' já existe.")

    with engine.connect() as conn:
        roles = conn.execute(text("SELECT id, nome FROM roles")).all()
        if not roles:
            print("   [!] Nenhum papel cadastrado neste tenant.")
            return

        algum_admin = False
        for role_id, nome in roles:
            ja_tem = conn.execute(
                text("SELECT COUNT(*) FROM role_permissoes WHERE role_id = :rid"),
                {"rid": role_id},
            ).scalar()

            is_admin, permissoes = _permissoes_iniciais(nome)
            if is_admin:
                conn.execute(
                    text("UPDATE roles SET is_admin = 1 WHERE id = :rid"), {"rid": role_id}
                )
                algum_admin = True
                print(f"   [+] Papel '{nome}' marcado como Administrador (acesso total).")
                continue

            if ja_tem:
                print(f"   [=] Papel '{nome}' já possui permissões; mantido como está.")
                continue

            conn.execute(
                text("INSERT INTO role_permissoes (role_id, permissao) VALUES (:rid, :perm)"),
                [{"rid": role_id, "perm": p} for p in permissoes],
            )
            print(f"   [+] Papel '{nome}' recebeu {len(permissoes)} permissão(ões).")

        conn.commit()

    if not algum_admin:
        print(
            f"   [!] ATENÇÃO: nenhum papel de administrador identificado em "
            f"'{tenant.identificador}'. Os papéis receberam acesso total para não "
            "bloquear ninguém. Marque o papel correto com: "
            "UPDATE roles SET is_admin = 1 WHERE id = <id>;"
        )


def migrate_permissoes() -> None:
    print("=== Migração de permissões por papel ===")
    migrar_catalogo()

    print("[2/2] Bancos de tenant")
    catalog_db = SessionLocal()
    try:
        tenants = list(catalog_db.scalars(select(Tenant)).all())
        if not tenants:
            print("   Nenhum tenant cadastrado no catálogo.")
            return
        for tenant in tenants:
            try:
                migrar_tenant(tenant)
            except Exception as exc:
                print(f"   [ERRO] Falha ao migrar '{tenant.identificador}': {exc}")
    finally:
        catalog_db.close()

    print("=== Migração concluída ===")


if __name__ == "__main__":
    migrate_permissoes()
