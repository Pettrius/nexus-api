"""Migração: desconto da venda em percentual ou em reais.

Adiciona `desconto_tipo` e `desconto_valor` na tabela `vendas`. As vendas já
existentes ficam como 'percentual', que é exatamente o comportamento atual —
nenhum valor é recalculado.

Uso:  python -m app.database.migrate_venda_desconto
"""

from sqlalchemy import inspect, select, text

from app.catalog.models import Tenant
from app.database.catalog import SessionLocal
from app.database.tenant import get_tenant_engine

NOVAS_COLUNAS = [
    ("desconto_tipo", "ENUM('percentual','valor') NOT NULL DEFAULT 'percentual'"),
    ("desconto_valor", "DECIMAL(10,2) NOT NULL DEFAULT 0"),
]


def migrar_tenant(tenant: Tenant) -> None:
    print(f"-> Tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
    engine = get_tenant_engine(tenant)

    if "vendas" not in inspect(engine).get_table_names():
        print("   [--] Tabela 'vendas' não existe; ignorando.")
        return

    existentes = {c["name"].lower() for c in inspect(engine).get_columns("vendas")}
    with engine.connect() as conn:
        for coluna, definicao in NOVAS_COLUNAS:
            if coluna in existentes:
                print(f"   [=] Coluna 'vendas.{coluna}' já existe.")
                continue
            conn.execute(text(f"ALTER TABLE vendas ADD COLUMN {coluna} {definicao};"))
            print(f"   [+] Coluna 'vendas.{coluna}' adicionada.")
        conn.commit()


def migrate_venda_desconto() -> None:
    print("=== Migração do desconto da venda ===")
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
    migrate_venda_desconto()
