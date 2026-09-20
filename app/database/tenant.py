import threading

from sqlalchemy import URL, Engine, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.catalog.models import Tenant
from app.config import settings
from app.core.security import decrypt_db_password


class TenantBase(DeclarativeBase):
    """Base de todos os models de tenant (tabelas do schema.sql)."""


# Engine é caro: criado uma vez por tenant e reusado (o pool mantém as conexões vivas).
# Para muitos tenants, adicionar eviction de engines ociosas (etapa posterior).
_engines: dict[int, Engine] = {}
_sessionmakers: dict[int, sessionmaker] = {}
_lock = threading.Lock()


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


def get_tenant_engine(tenant: Tenant) -> Engine:
    engine = _engines.get(tenant.id)
    if engine is not None:
        return engine
    with _lock:  # evita engine duplicada sob concorrência (threadpool do FastAPI sync)
        engine = _engines.get(tenant.id)
        if engine is None:
            engine = create_engine(
                _build_url(tenant),
                pool_size=settings.TENANT_POOL_SIZE,
                max_overflow=settings.TENANT_MAX_OVERFLOW,
                pool_pre_ping=True,  # descarta conexão morta antes de usar
                pool_recycle=1800,
            )
            _engines[tenant.id] = engine
        return engine


def descartar_conexoes(tenant_id: int) -> None:
    """Esquece engine e sessionmaker de um tenant.

    Usado quando o tenant deixa de existir (provisionamento desfeito): o id é
    reaproveitável pelo auto_increment, e uma engine velha apontaria para um
    banco que já foi removido.
    """
    with _lock:
        _sessionmakers.pop(tenant_id, None)
        engine = _engines.pop(tenant_id, None)
    if engine is not None:
        engine.dispose()


def get_tenant_sessionmaker(tenant: Tenant) -> sessionmaker:
    sm = _sessionmakers.get(tenant.id)
    if sm is not None:
        return sm
    engine = get_tenant_engine(tenant)  # resolvido antes de travar o lock abaixo
    with _lock:
        sm = _sessionmakers.get(tenant.id)
        if sm is None:
            sm = sessionmaker(bind=engine, expire_on_commit=False)
            _sessionmakers[tenant.id] = sm
        return sm
