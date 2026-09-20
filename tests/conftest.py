"""Infra mínima de testes: um banco de tenant em SQLite na memória.

Não exige MySQL nem .env de produção — as variáveis obrigatórias do Settings são
preenchidas antes de importar qualquer coisa de `app`.
"""
import os

os.environ.setdefault("JWT_SECRET", "chave-de-teste-nao-usar-em-producao")
os.environ.setdefault("CATALOG_DATABASE_URL", "sqlite://")
os.environ.setdefault("TENANT_DB_USER", "teste")
os.environ.setdefault("TENANT_DB_PASSWORD", "teste")

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Registra TODOS os models do tenant antes de criar as tabelas — sem isto, o
# schema do teste depende de quais módulos já foram importados, e rodar um
# arquivo de teste isolado falha com "no such table".
import app.database.registry  # noqa: F401
from app.catalog.models import Tenant
from app.core.authz import invalidar_tudo
from app.core.permissions import PAPEIS_PADRAO
from app.core.security import hash_password
from app.database.catalog import CatalogBase
from app.database.tenant import TenantBase
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario

TENANT_ID_TESTE = 1


def _habilitar_savepoints(engine):
    """Faz SAVEPOINT funcionar no SQLite (receita da doc do SQLAlchemy).

    O driver pysqlite abre transação por conta própria e, sem isso, um
    SAVEPOINT roda fora de transação: o RELEASE grava os dados de verdade e um
    rollback posterior não desfaz nada — o oposto do que acontece no MySQL.
    """
    @event.listens_for(engine, "connect")
    def desligar_begin_implicito(dbapi_connection, _record):
        dbapi_connection.isolation_level = None

    @event.listens_for(engine, "begin")
    def emitir_begin(conn):
        # O StaticPool entrega a MESMA conexão para todas as sessões do teste
        # (a do fixture e a do login, por exemplo). Se uma delas já abriu a
        # transação, um segundo BEGIN é erro no SQLite.
        if not conn.connection.dbapi_connection.in_transaction:
            conn.exec_driver_sql("BEGIN")


@pytest.fixture
def db():
    # StaticPool + check_same_thread: um SQLite em memória tem um banco por
    # conexão, e o TestClient executa o endpoint em outra thread. Sem isso, a
    # requisição enxergaria um banco vazio.
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    _habilitar_savepoints(engine)
    TenantBase.metadata.create_all(bind=engine)
    sessao = sessionmaker(bind=engine, expire_on_commit=False)()
    sessao.info["tenant_id"] = TENANT_ID_TESTE
    invalidar_tudo()
    try:
        yield sessao
    finally:
        sessao.close()
        invalidar_tudo()


@pytest.fixture
def papeis(db):
    """Cria os papéis padrão (Administrador, Vendedor, Caixa) e devolve por nome."""
    criados = {}
    for nome, descricao, is_admin, permissoes in PAPEIS_PADRAO:
        role = Role(nome=nome, descricao=descricao, is_admin=is_admin)
        role.permissoes = [RolePermissao(permissao=p.value) for p in permissoes]
        db.add(role)
        criados[nome] = role
    db.commit()
    return criados


def criar_funcionario(db, nome: str, role: Role | None, ativo: bool = True,
                      usuario_ativo: bool = True) -> Usuario:
    pessoa = Pessoa(
        nome=nome,
        is_funcionario=True,
        role_id=role.id if role else None,
        ativo=ativo,
    )
    db.add(pessoa)
    db.flush()
    usuario = Usuario(
        pessoa_id=pessoa.id,
        email=f"{nome.lower().replace(' ', '.')}@teste.com",
        senha_hash=hash_password("senha-de-teste"),
        ativo=usuario_ativo,
    )
    db.add(usuario)
    db.commit()
    db.refresh(usuario)
    return usuario


def _engine_memoria():
    """SQLite em memória compartilhado entre threads (o TestClient usa outra)."""
    return create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )


@pytest.fixture
def catalog_db():
    """Banco de catálogo (tenants) em memória."""
    engine = _engine_memoria()
    CatalogBase.metadata.create_all(bind=engine)
    sessao = sessionmaker(bind=engine, expire_on_commit=False)()
    try:
        yield sessao
    finally:
        sessao.close()


@pytest.fixture
def tenant(catalog_db):
    """Tenant de teste registrado no catálogo, apontando para o banco do tenant."""
    registro = Tenant(
        id=TENANT_ID_TESTE,
        identificador="demo",
        nome="Empresa de Teste",
        db_host="localhost",
        db_port=3306,
        db_name="tenant_de_teste",
        ativo=True,
        is_platform_admin=False,
    )
    catalog_db.add(registro)
    catalog_db.commit()
    return registro


@pytest.fixture
def cliente_api(db, catalog_db, tenant, monkeypatch):
    """TestClient com catálogo e banco do tenant apontados para a memória.

    O login resolve o tenant no catálogo e abre sessão no banco da empresa; aqui
    os dois passam a ser os bancos em memória dos testes, sem tocar em MySQL.
    """
    from fastapi.testclient import TestClient

    from app.core.deps import get_tenant_session
    from app.database.catalog import get_catalog_session
    from app.main import app
    from app.modules.auth import router as auth_router

    # O login abre a sessão do tenant pelo sessionmaker e a fecha no fim; os
    # demais endpoints a recebem pela dependency. Damos ao login uma sessão
    # própria sobre o mesmo banco, como em produção — compartilhar a sessão do
    # teste faria o close() do endpoint desanexar os objetos do próprio teste.
    sessao_do_login = sessionmaker(bind=db.get_bind(), expire_on_commit=False)
    monkeypatch.setattr(auth_router, "get_tenant_sessionmaker", lambda _tenant: sessao_do_login)
    app.dependency_overrides[get_catalog_session] = lambda: catalog_db
    app.dependency_overrides[get_tenant_session] = lambda: db
    try:
        yield TestClient(app, raise_server_exceptions=False)
    finally:
        app.dependency_overrides.clear()
