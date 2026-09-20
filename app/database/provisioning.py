"""Provisionamento de tabelas para catálogo e tenants."""

from sqlalchemy import Engine

from app.catalog.models import Tenant  # noqa: F401 – garante que o model seja registrado
from app.database.catalog import CatalogBase
from app.database.catalog import engine as catalog_engine
from app.database.tenant import TenantBase, get_tenant_engine
from app.database.versionamento import marcar_catalogo_como_atual, marcar_tenant_como_atual


def create_catalog_tables() -> None:
    """Cria todas as tabelas do banco de catálogo (tenants, etc.)."""
    CatalogBase.metadata.create_all(bind=catalog_engine)
    marcar_catalogo_como_atual(catalog_engine)


def create_tenant_tables(tenant: Tenant) -> None:
    """Cria todas as tabelas no banco de dados de um tenant específico.

    Importa o registry para garantir que todos os models de tenant
    estejam registrados no TenantBase.metadata antes do create_all.
    """
    import app.database.registry  # noqa: F401 – registra todos os models

    engine: Engine = get_tenant_engine(tenant)
    TenantBase.metadata.create_all(bind=engine)
    marcar_tenant_como_atual(engine)
