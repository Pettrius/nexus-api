"""Ponte entre o código e o histórico de revisões do Alembic.

Um banco criado com `create_all` já nasce no formato mais novo, mas o Alembic
não sabe disso: sem a marca na `alembic_version`, o próximo `alembic upgrade`
tentaria criar tudo outra vez e quebraria.
"""
from pathlib import Path

from alembic.config import Config
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import Engine

RAIZ = Path(__file__).resolve().parents[2]
INI_TENANT = RAIZ / "alembic.ini"
INI_CATALOGO = RAIZ / "alembic-catalogo.ini"


def _marcar(engine: Engine, ini: Path) -> None:
    script = ScriptDirectory.from_config(Config(str(ini)))
    with engine.begin() as conn:
        MigrationContext.configure(conn).stamp(script, "head")


def marcar_tenant_como_atual(engine: Engine) -> None:
    """Marca o banco de uma empresa recém-criada com a revisão mais nova."""
    _marcar(engine, INI_TENANT)


def marcar_catalogo_como_atual(engine: Engine) -> None:
    """Marca o banco de catálogo recém-criado com a revisão mais nova."""
    _marcar(engine, INI_CATALOGO)
