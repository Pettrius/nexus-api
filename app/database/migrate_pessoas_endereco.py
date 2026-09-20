"""Script utilitário para adicionar colunas de endereço na tabela pessoas dos tenants."""

from sqlalchemy import inspect, select, text

from app.catalog.models import Tenant
from app.database.catalog import SessionLocal
from app.database.tenant import get_tenant_engine


def migrate_pessoas_endereco():
    print("Iniciando migração de colunas de endereço para a tabela 'pessoas'...")
    catalog_db = SessionLocal()
    try:
        tenants = list(catalog_db.scalars(select(Tenant)).all())
        if not tenants:
            print("Nenhum tenant cadastrado no catálogo.")
            return

        novas_colunas = [
            ("cep", "VARCHAR(9) NULL"),
            ("logradouro", "VARCHAR(200) NULL"),
            ("numero", "VARCHAR(20) NULL"),
            ("complemento", "VARCHAR(100) NULL"),
            ("bairro", "VARCHAR(100) NULL"),
            ("cidade", "VARCHAR(100) NULL"),
            ("uf", "VARCHAR(2) NULL"),
        ]

        for tenant in tenants:
            print(f"-> Verificando tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
            try:
                engine = get_tenant_engine(tenant)
                inspector = inspect(engine)
                colunas_existentes = {col["name"].lower() for col in inspector.get_columns("pessoas")}

                with engine.connect() as conn:
                    for nome_col, tipo_sql in novas_colunas:
                        if nome_col.lower() not in colunas_existentes:
                            print(f"   [+] Adicionando coluna '{nome_col}'...")
                            conn.execute(text(f"ALTER TABLE pessoas ADD COLUMN {nome_col} {tipo_sql};"))
                            conn.commit()
                        else:
                            print(f"   [=] Coluna '{nome_col}' já existe.")

                print(f"   [OK] Tenant '{tenant.identificador}' atualizado com sucesso.")
            except Exception as exc:
                print(f"   [ERRO] Falha ao atualizar tenant '{tenant.identificador}': {exc}")
    finally:
        catalog_db.close()
    print("Migração de endereço concluída!")


if __name__ == "__main__":
    migrate_pessoas_endereco()
