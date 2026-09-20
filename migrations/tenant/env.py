"""Ambiente Alembic dos bancos de empresa (um banco por tenant).

Cada empresa tem o seu próprio banco e a sua própria tabela `alembic_version`:
uma execução aplica a mesma revisão em todos eles, um a um.

    alembic upgrade head                     # todas as empresas do catálogo
    alembic -x tenant=demo upgrade head      # só uma empresa
    alembic -x url=mysql+pymysql://u:s@host/banco upgrade head   # banco avulso
    alembic stamp head                       # marca bancos já no formato atual

O `-x url=` existe para o que não está no catálogo: gerar a revisão inicial
contra um banco vazio ou consertar um banco solto.
"""
from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

# Registra TODOS os models antes de ler o metadata — sem isto o autogenerate
# acha que as tabelas não importadas foram removidas.
import app.database.registry  # noqa: F401
from app.catalog.models import Tenant
from app.database.catalog import SessionLocal
from app.database.tenant import TenantBase, get_tenant_engine

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = TenantBase.metadata


def _alvos():
    """Devolve (nome_para_exibir, engine) de cada banco desta execução."""
    opcoes = context.get_x_argument(as_dictionary=True)

    url_avulsa = opcoes.get("url")
    if url_avulsa:
        yield url_avulsa.rsplit("@", 1)[-1], create_engine(url_avulsa)
        return

    identificador = opcoes.get("tenant")
    catalogo = SessionLocal()
    try:
        consulta = catalogo.query(Tenant)
        if identificador:
            consulta = consulta.filter(Tenant.identificador == identificador)
        # Empresa suspensa também migra: o banco continua lá e volta a ser usado.
        tenants = consulta.order_by(Tenant.id).all()
    finally:
        catalogo.close()

    if not tenants:
        alvo = f"a empresa '{identificador}'" if identificador else "nenhuma empresa"
        raise SystemExit(f"Catálogo não tem {alvo} para migrar.")

    for tenant in tenants:
        yield f"{tenant.identificador} ({tenant.db_name})", get_tenant_engine(tenant)


def run_migrations_online() -> None:
    for nome, engine in _alvos():
        print(f"-> {nome}")
        with engine.connect() as connection:
            context.configure(
                connection=connection,
                target_metadata=target_metadata,
                compare_type=True,  # detecta mudança de tipo de coluna, não só de nome
            )
            with context.begin_transaction():
                context.run_migrations()


if context.is_offline_mode():
    raise SystemExit(
        "Modo offline não se aplica aqui: cada empresa tem um banco e um histórico próprios."
    )

run_migrations_online()
