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
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

# Registra TODOS os models do tenant antes de criar as tabelas — sem isto, o
# schema do teste depende de quais módulos já foram importados, e rodar um
# arquivo de teste isolado falha com "no such table".
import app.database.registry  # noqa: F401
from app.core.authz import invalidar_tudo
from app.core.permissions import PAPEIS_PADRAO
from app.core.security import hash_password
from app.database.tenant import TenantBase
from app.modules.pessoas.models import Pessoa, Role, RolePermissao, Usuario

TENANT_ID_TESTE = 1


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
