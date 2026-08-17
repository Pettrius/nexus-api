"""Script utilitário para migrar/criar as tabelas de IA em todos os tenants cadastrados."""

from sqlalchemy import select

from app.catalog.models import Tenant
from app.database.catalog import SessionLocal
from app.database.tenant import TenantBase, get_tenant_engine
import app.database.registry  # noqa: F401


def migrate_ai_tables():
    print("Iniciando verificação e criação de tabelas de IA para tenants...")
    catalog_db = SessionLocal()
    try:
        tenants = list(catalog_db.scalars(select(Tenant)).all())
        if not tenants:
            print("Nenhum tenant encontrado no catálogo.")
            return

        for tenant in tenants:
            print(f"-> Atualizando tenant: {tenant.nome} ({tenant.identificador}) - DB: {tenant.db_name}")
            try:
                engine = get_tenant_engine(tenant)
                TenantBase.metadata.create_all(bind=engine)
                print(f"   [OK] Tabelas sincronizadas para '{tenant.identificador}'.")
            except Exception as exc:
                print(f"   [ERRO] Falha ao sincronizar tenant '{tenant.identificador}': {exc}")
    finally:
        catalog_db.close()
    print("Processo de migração finalizado.")


if __name__ == "__main__":
    migrate_ai_tables()
