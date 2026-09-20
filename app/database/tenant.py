import threading
import time
from dataclasses import dataclass, field

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.catalog.models import Tenant
from app.config import settings
from app.core.security import decrypt_db_password


class TenantBase(DeclarativeBase):
    """Base de todos os models de tenant (tabelas do schema.sql)."""


@dataclass
class _ConexaoTenant:
    """Engine (com o seu pool) e sessionmaker de uma empresa."""

    engine: Engine
    ultimo_uso: float
    fabrica: sessionmaker | None = field(default=None)


# Engine é caro: criado uma vez por empresa e reusado enquanto houver movimento.
# O cache não pode crescer sem limite — cada engine segura um pool de conexões,
# e um servidor com centenas de empresas estouraria o max_connections do MySQL.
_conexoes: dict[int, _ConexaoTenant] = {}
_lock = threading.Lock()

# Uma engine parada há mais tempo que isto sai do cache, mesmo com espaço sobrando.
TTL_OCIOSA_SEGUNDOS = 1800

# Margem antes de despejar por excesso: engine usada agora pode estar no meio de
# uma requisição, e descartá-la fecharia conexões que ainda vão ser devolvidas.
CARENCIA_SEGUNDOS = 60


def _build_url(tenant: Tenant) -> URL:
    if tenant.db_user and tenant.db_senha_cifrada:
        user, password = tenant.db_user, decrypt_db_password(tenant.db_senha_cifrada)
    else:
        user, password = settings.TENANT_DB_USER, settings.TENANT_DB_PASSWORD
    # URL.create escapa usuário/senha com segurança (caracteres especiais, espaços)
    return URL.create(
        "mysql+pymysql",
        username=user,
        password=password,
        host=tenant.db_host,
        port=tenant.db_port,
        database=tenant.db_name,
        query={"charset": "utf8mb4"},
    )


def _criar_engine(tenant: Tenant) -> Engine:
    return create_engine(
        _build_url(tenant),
        pool_size=settings.TENANT_POOL_SIZE,
        max_overflow=settings.TENANT_MAX_OVERFLOW,
        pool_pre_ping=True,  # descarta conexão morta antes de usar
        pool_recycle=1800,
    )


def _selecionar_despejo(agora: float) -> list[_ConexaoTenant]:
    """Escolhe o que sai do cache. Só roda com o lock tomado."""
    despejadas: list[_ConexaoTenant] = []

    for tenant_id, conexao in list(_conexoes.items()):
        if agora - conexao.ultimo_uso > TTL_OCIOSA_SEGUNDOS:
            despejadas.append(_conexoes.pop(tenant_id))

    excedente = len(_conexoes) - settings.TENANT_ENGINE_CACHE_MAX
    if excedente > 0:
        # As menos usadas recentemente saem primeiro, respeitando a carência.
        por_idade = sorted(_conexoes.items(), key=lambda item: item[1].ultimo_uso)
        for tenant_id, conexao in por_idade:
            if excedente <= 0:
                break
            if agora - conexao.ultimo_uso < CARENCIA_SEGUNDOS:
                break  # daqui para frente são todas ainda mais recentes
            despejadas.append(_conexoes.pop(tenant_id))
            excedente -= 1

    return despejadas


def _obter_conexao(tenant: Tenant) -> _ConexaoTenant:
    agora = time.monotonic()
    with _lock:
        conexao = _conexoes.get(tenant.id)
        if conexao is None:
            conexao = _ConexaoTenant(engine=_criar_engine(tenant), ultimo_uso=agora)
            _conexoes[tenant.id] = conexao
        else:
            conexao.ultimo_uso = agora
        despejadas = _selecionar_despejo(agora)

    # dispose() fecha conexões ociosas e pode conversar com o banco: fora do lock.
    for descartada in despejadas:
        descartada.engine.dispose()

    return conexao


def get_tenant_engine(tenant: Tenant) -> Engine:
    return _obter_conexao(tenant).engine


def get_tenant_sessionmaker(tenant: Tenant) -> sessionmaker:
    conexao = _obter_conexao(tenant)
    with _lock:  # evita duas fábricas para a mesma empresa sob concorrência
        if conexao.fabrica is None:
            conexao.fabrica = sessionmaker(bind=conexao.engine, expire_on_commit=False)
        return conexao.fabrica


def descartar_conexoes(tenant_id: int) -> None:
    """Esquece engine e sessionmaker de uma empresa.

    Usado quando a empresa deixa de existir (provisionamento desfeito): o id é
    reaproveitável pelo auto_increment, e uma engine velha apontaria para um
    banco que já foi removido.
    """
    with _lock:
        conexao = _conexoes.pop(tenant_id, None)
    if conexao is not None:
        conexao.engine.dispose()


def conexoes_em_cache() -> int:
    """Quantas empresas estão com engine viva. Existe para observabilidade e testes."""
    with _lock:
        return len(_conexoes)
