"""Migração: parcelamento nas formas de pagamento e fim do status 'atrasado'.

O que faz em cada tenant:
  1. Adiciona `numero_parcelas` (1) e `intervalo_dias` (30) em `formas_pagamento`.
     As formas existentes continuam com 1 parcela, ou seja, nada muda para elas.
  2. Converte títulos com status 'atrasado' para 'pendente' e remove esse valor
     do ENUM. Um título vencido continua pendente — "vencido" é calculado pela
     data. Como 'atrasado' não era nem pendente nem pago, esses títulos ficavam
     fora dos totais de contas a pagar e a receber.

Uso:  python -m app.database.migrate_financeiro_parcelas
"""

from sqlalchemy import inspect, select, text

from app.catalog.models import Tenant
from app.database.catalog import SessionLocal
from app.database.tenant import get_tenant_engine

NOVAS_COLUNAS = [
    ("numero_parcelas", "INT NOT NULL DEFAULT 1"),
    ("intervalo_dias", "INT NOT NULL DEFAULT 30"),
]

ENUM_STATUS = "ENUM('pendente','pago','cancelado') NOT NULL DEFAULT 'pendente'"


def migrar_tenant(tenant: Tenant) -> None:
    print(f"-> Tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
    engine = get_tenant_engine(tenant)
    tabelas = set(inspect(engine).get_table_names())

    if "formas_pagamento" in tabelas:
        existentes = {c["name"].lower() for c in inspect(engine).get_columns("formas_pagamento")}
        with engine.connect() as conn:
            for coluna, definicao in NOVAS_COLUNAS:
                if coluna in existentes:
                    print(f"   [=] Coluna 'formas_pagamento.{coluna}' já existe.")
                    continue
                conn.execute(text(f"ALTER TABLE formas_pagamento ADD COLUMN {coluna} {definicao};"))
                print(f"   [+] Coluna 'formas_pagamento.{coluna}' adicionada.")
            conn.commit()
    else:
        print("   [--] Tabela 'formas_pagamento' não existe; ignorando.")

    if "financeiro_titulos" in tabelas:
        with engine.connect() as conn:
            convertidos = conn.execute(
                text("UPDATE financeiro_titulos SET status = 'pendente' WHERE status = 'atrasado'")
            ).rowcount
            conn.commit()
            if convertidos:
                print(f"   [+] {convertidos} título(s) 'atrasado' convertido(s) para 'pendente'.")

            # SHOW COLUMNS traz a definição literal do ENUM; o inspector do
            # SQLAlchemy não expõe os valores de forma confiável aqui.
            definicao = conn.execute(
                text("SHOW COLUMNS FROM financeiro_titulos LIKE 'status'")
            ).first()
            if definicao is not None and "atrasado" in str(definicao[1]).lower():
                conn.execute(text(f"ALTER TABLE financeiro_titulos MODIFY COLUMN status {ENUM_STATUS};"))
                conn.commit()
                print("   [+] Status 'atrasado' removido do ENUM.")
            else:
                print("   [=] ENUM de status já está atualizado.")
    else:
        print("   [--] Tabela 'financeiro_titulos' não existe; ignorando.")


def migrate_financeiro_parcelas() -> None:
    print("=== Migração do financeiro (parcelamento e status) ===")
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
    migrate_financeiro_parcelas()
