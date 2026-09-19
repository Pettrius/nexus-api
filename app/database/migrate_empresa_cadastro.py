"""Migração: cadastro completo da empresa.

Adiciona razão social, CNPJ e endereço detalhado (número, complemento, bairro)
na tabela `empresa` de cada tenant, e normaliza para apenas dígitos os telefones
e CEPs gravados com máscara pelo provisionamento antigo.

Uso:  python -m app.database.migrate_empresa_cadastro
"""

from sqlalchemy import inspect, select, text

from app.catalog.models import Tenant
from app.core.validators import limpar_numeros
from app.database.catalog import SessionLocal
from app.database.tenant import get_tenant_engine

NOVAS_COLUNAS = [
    ("razao_social", "VARCHAR(150) NULL"),
    ("cnpj", "VARCHAR(14) NULL"),
    ("numero", "VARCHAR(20) NULL"),
    ("complemento", "VARCHAR(100) NULL"),
    ("bairro", "VARCHAR(100) NULL"),
]


def migrar_tenant(tenant: Tenant) -> None:
    print(f"-> Tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
    engine = get_tenant_engine(tenant)

    if "empresa" not in inspect(engine).get_table_names():
        print("   [--] Tabela 'empresa' não existe neste banco; ignorando.")
        return

    existentes = {c["name"].lower() for c in inspect(engine).get_columns("empresa")}
    with engine.connect() as conn:
        for coluna, definicao in NOVAS_COLUNAS:
            if coluna in existentes:
                print(f"   [=] Coluna '{coluna}' já existe.")
                continue
            conn.execute(text(f"ALTER TABLE empresa ADD COLUMN {coluna} {definicao};"))
            print(f"   [+] Coluna '{coluna}' adicionada.")

        for id_, telefone, cep in conn.execute(text("SELECT id, telefone, cep FROM empresa")).all():
            novo_tel = limpar_numeros(telefone) or None
            novo_cep = limpar_numeros(cep) or None
            if novo_tel != telefone or novo_cep != cep:
                conn.execute(
                    text("UPDATE empresa SET telefone = :tel, cep = :cep WHERE id = :id"),
                    {"tel": novo_tel, "cep": novo_cep, "id": id_},
                )
                print(f"   [+] Telefone/CEP normalizados (empresa id={id_}).")
        conn.commit()


def migrate_empresa_cadastro() -> None:
    print("=== Migração do cadastro da empresa ===")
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
    migrate_empresa_cadastro()
