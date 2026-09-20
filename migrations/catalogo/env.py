"""Ambiente Alembic do banco de catálogo (a tabela `tenants`).

É um banco só, separado dos bancos de empresa, por isso tem o seu próprio
histórico de revisões:

    alembic -c alembic-catalogo.ini upgrade head
    alembic -c alembic-catalogo.ini stamp head
"""
from logging.config import fileConfig

from alembic import context

# Registra o model Tenant no metadata do catálogo.
import app.catalog.models  # noqa: F401
from app.config import settings
from app.database.catalog import CatalogBase
from app.database.catalog import engine as catalog_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = CatalogBase.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=settings.CATALOG_DATABASE_URL,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    with catalog_engine.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            compare_type=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
