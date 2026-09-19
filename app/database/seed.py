"""
Seed de desenvolvimento — prepara os bancos e dados minimos para testar a API.

Uso:
    python -m app.database.seed
"""

from sqlalchemy import create_engine, text

from app.config import settings
from app.core.security import hash_password
from app.database.provisioning import create_catalog_tables, create_tenant_tables
from app.catalog.models import Tenant
from app.modules.pessoas.models import Pessoa, Role, Usuario


# ── helpers ──────────────────────────────────────────────────────────────────

def _root_engine():
    """Engine sem database selecionado — usado para CREATE DATABASE."""
    return create_engine(
        f"mysql+pymysql://{settings.TENANT_DB_USER}:{settings.TENANT_DB_PASSWORD}"
        f"@localhost:3306/",
        isolation_level="AUTOCOMMIT",
    )


def _create_database_if_not_exists(db_name: str) -> None:
    """Cria um schema MySQL caso ele ainda nao exista."""
    engine = _root_engine()
    with engine.connect() as conn:
        conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{db_name}` "
                          "CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci"))
    engine.dispose()
    print(f"  [OK] Banco '{db_name}' garantido.")


# ── seed principal ───────────────────────────────────────────────────────────

def run_seed() -> None:
    print("")
    print("=== Seed de Desenvolvimento ===")
    print("")

    # 1. Criar os bancos MySQL (antes de qualquer import que conecte ao catalogo)
    print("[1/5] Criando bancos de dados...")
    _create_database_if_not_exists("gestao_comercial_catalogo")
    _create_database_if_not_exists("gestao_comercial_tenant_demo")

    # 2. Criar tabelas do catalogo
    print("[2/5] Criando tabelas do catalogo...")
    create_catalog_tables()
    print("  [OK] Tabelas do catalogo criadas.")

    # 3. Inserir tenant de demo (idempotente)
    print("[3/5] Inserindo tenant de demonstracao...")
    from app.database.catalog import SessionLocal
    catalog_db = SessionLocal()
    try:
        tenant = catalog_db.query(Tenant).filter_by(identificador="demo").first()
        if tenant is None:
            tenant = Tenant(
                identificador="demo",
                nome="Empresa Demo",
                db_host="localhost",
                db_port=3306,
                db_name="gestao_comercial_tenant_demo",
                is_platform_admin=True,  # tenant de administração da plataforma
            )
            catalog_db.add(tenant)
            catalog_db.commit()
            catalog_db.refresh(tenant)
            print(f"  [OK] Tenant 'demo' criado (id={tenant.id}).")
        else:
            print(f"  [SKIP] Tenant 'demo' ja existe (id={tenant.id}).")
    finally:
        catalog_db.close()

    # 4. Criar tabelas do tenant demo
    print("[4/5] Criando tabelas do tenant demo...")
    create_tenant_tables(tenant)
    print("  [OK] Tabelas do tenant demo criadas.")

    # 5. Inserir dados de teste no tenant demo
    print("[5/5] Inserindo dados de teste no tenant demo...")
    from app.database.tenant import get_tenant_sessionmaker

    TenantSession = get_tenant_sessionmaker(tenant)
    db = TenantSession()
    try:
        # Role admin
        role = db.query(Role).filter_by(nome="admin").first()
        if role is None:
            role = Role(nome="admin", descricao="Administrador do sistema", is_admin=True)
            db.add(role)
            db.flush()
            print("  [OK] Role 'admin' criado (acesso total).")
        else:
            role.is_admin = True
            print("  [SKIP] Role 'admin' ja existe (marcado com acesso total).")

        # Pessoa
        pessoa = db.query(Pessoa).filter_by(cpf_cnpj="00000000000").first()
        if pessoa is None:
            pessoa = Pessoa(
                nome="Administrador",
                cpf_cnpj="00000000000",
                email="admin@demo.com",
                is_funcionario=True,
                role_id=role.id,
            )
            db.add(pessoa)
            db.flush()
            print("  [OK] Pessoa 'Administrador' criada.")
        else:
            print("  [SKIP] Pessoa 'Administrador' ja existe.")

        # Usuario
        usuario = db.query(Usuario).filter_by(email="admin@demo.com").first()
        if usuario is None:
            usuario = Usuario(
                pessoa_id=pessoa.id,
                email="admin@demo.com",
                senha_hash=hash_password("admin123"),
            )
            db.add(usuario)
            db.flush()
            print("  [OK] Usuario 'admin@demo.com' criado (senha: admin123).")
        else:
            print("  [SKIP] Usuario 'admin@demo.com' ja existe.")

        db.commit()
    finally:
        db.close()

    print("")
    print("=== Seed concluido com sucesso! ===")
    print("")
    print("Credenciais de teste:")
    print("  Identificador: demo")
    print("  Email:         admin@demo.com")
    print("  Senha:         admin123")
    print("")


if __name__ == "__main__":
    run_seed()
