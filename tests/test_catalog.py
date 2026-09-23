"""Provisionamento de empresa (catálogo).

É o caminho que cria um cliente novo do zero: tenant, banco, papéis, admin e
dados iniciais. Não tinha teste nenhum, e uma falha aqui só aparece quando
alguém tenta cadastrar uma empresa.
"""
import pytest
from sqlalchemy import text

from app.catalog import service as catalog_service
from app.catalog.models import Tenant
from app.catalog.schemas import TenantCreate, TenantProvisionRequest
from app.core.permissions import PERMISSOES_VENDEDOR
from app.core.security import decode_token, verify_password
from app.modules.empresa.models import Empresa
from app.modules.financeiros.models import CategoriaFinanceira, FormaPagamento
from app.modules.pessoas.models import Pessoa, Role, Usuario


@pytest.fixture
def provisionar(db, catalog_db, monkeypatch):
    """Executa o provisionamento apontando o banco do tenant para a memória."""
    monkeypatch.setattr(catalog_service, "get_tenant_engine", lambda _t: db.get_bind())
    monkeypatch.setattr(catalog_service, "get_tenant_sessionmaker", lambda _t: (lambda: db))
    # O banco do tenant é o SQLite em memória: não há CREATE DATABASE a emitir.
    monkeypatch.setattr(catalog_service, "_criar_banco_do_tenant", lambda _nome: None)

    def executar(**campos):
        dados = {
            "nome_empresa": "Loja do João",
            "identificador": "loja_joao",
            "admin_nome": "João Victor",
            "admin_email": "joao@lojadojoao.com",
            "admin_senha": "senhaInicial1",
            "telefone": "35999998888",
        }
        dados.update(campos)
        return catalog_service.provision_tenant(catalog_db, TenantProvisionRequest(**dados))

    return executar


# ── Tenant no catálogo ───────────────────────────────────────────────────────

def test_provisionamento_registra_o_tenant(provisionar, catalog_db):
    resposta = provisionar()

    tenant = catalog_db.query(Tenant).one()
    assert tenant.identificador == "loja_joao"
    assert tenant.nome == "Loja do João"
    assert tenant.ativo is True
    assert resposta.tenant.identificador == "loja_joao"


def test_auto_cadastro_nunca_cria_administrador_da_plataforma(provisionar, catalog_db):
    """A flag dá acesso à gestão de todas as empresas: só por marcação manual."""
    provisionar()
    assert catalog_db.query(Tenant).one().is_platform_admin is False


def test_identificador_e_normalizado(provisionar, catalog_db):
    provisionar(identificador="Loja do João!")
    assert catalog_db.query(Tenant).one().identificador == "loja_do_jo_o_"


def test_identificador_duplicado_e_recusado(provisionar):
    provisionar()
    with pytest.raises(ValueError) as erro:
        provisionar()
    assert "já está em uso" in str(erro.value)


def test_identificador_vazio_e_recusado(provisionar):
    with pytest.raises(ValueError):
        provisionar(identificador="   ")


# ── Sementes dentro do banco da empresa ──────────────────────────────────────

def test_cria_os_tres_papeis_padrao(provisionar, db):
    provisionar()
    papeis = {r.nome: r for r in db.query(Role).all()}

    assert set(papeis) == {"Administrador", "Vendedor", "Caixa"}
    assert papeis["Administrador"].is_admin is True
    assert papeis["Administrador"].permissoes == []  # acesso total, sem lista fixa

    vendedor = {p.permissao for p in papeis["Vendedor"].permissoes}
    assert vendedor == {p.value for p in PERMISSOES_VENDEDOR}
    assert "financeiro:ler" not in vendedor


def test_cria_o_administrador_com_login_funcional(provisionar, db):
    provisionar()

    pessoa = db.query(Pessoa).one()
    usuario = db.query(Usuario).one()
    admin = db.query(Role).filter_by(nome="Administrador").one()

    assert pessoa.nome == "João Victor"
    assert pessoa.is_funcionario is True
    assert pessoa.role_id == admin.id
    assert usuario.email == "joao@lojadojoao.com"
    assert usuario.ativo is True
    assert verify_password("senhaInicial1", usuario.senha_hash)


def test_cria_o_cadastro_da_empresa(provisionar, db):
    provisionar()
    empresa = db.query(Empresa).one()

    assert empresa.nome == "Loja do João"
    assert empresa.email == "joao@lojadojoao.com"
    assert empresa.telefone == "35999998888"  # gravado só com dígitos


def test_cria_formas_de_pagamento_e_categorias(provisionar, db):
    provisionar()

    formas = {f.nome: f for f in db.query(FormaPagamento).all()}
    assert {"Dinheiro", "PIX", "Cartão de Débito"} <= set(formas)
    assert formas["Dinheiro"].dias_recebimento == 0
    assert formas["Cartão de Crédito 3x"].numero_parcelas == 3

    categorias = {c.nome: c.tipo for c in db.query(CategoriaFinanceira).all()}
    assert "receita" in categorias.values() and "despesa" in categorias.values()


# ── Tokens de acesso imediato ────────────────────────────────────────────────

def test_retorna_tokens_do_administrador_criado(provisionar, db, catalog_db):
    resposta = provisionar()

    usuario = db.query(Usuario).one()
    tenant = catalog_db.query(Tenant).one()

    payload = decode_token(resposta.access_token)
    assert payload["sub"] == str(usuario.id)
    assert payload["tenant_id"] == tenant.id
    assert payload["type"] == "access"
    assert decode_token(resposta.refresh_token)["type"] == "refresh"
    assert resposta.token_type == "bearer"


# ── Atomicidade ──────────────────────────────────────────────────────────────

def test_falha_ao_criar_o_banco_nao_deixa_tenant_no_catalogo(catalog_db, monkeypatch):
    """Tenant fantasma: registrado no catálogo, sem banco por trás.

    Acontecia porque o erro do CREATE DATABASE era engolido e o commit do
    catálogo já tinha sido feito antes.
    """
    def explodir(_nome):
        raise RuntimeError("sem permissão para criar banco")

    monkeypatch.setattr(catalog_service, "_criar_banco_do_tenant", explodir)

    with pytest.raises(RuntimeError):
        catalog_service.provision_tenant(
            catalog_db,
            TenantProvisionRequest(
                nome_empresa="Loja Fantasma",
                identificador="fantasma",
                admin_nome="Ninguém",
                admin_email="ninguem@fantasma.com",
                admin_senha="senhaInicial1",
                telefone="35999998888",
            ),
        )

    assert catalog_db.query(Tenant).count() == 0


def test_falha_ao_semear_desfaz_tenant_e_banco(catalog_db, monkeypatch):
    """Se a semeadura quebra, o banco recém-criado é removido junto."""
    removidos: list[str] = []
    monkeypatch.setattr(catalog_service, "_criar_banco_do_tenant", lambda _nome: None)
    monkeypatch.setattr(catalog_service, "_remover_banco_do_tenant", removidos.append)

    def explodir(_tenant, _data):
        raise RuntimeError("falha ao criar as tabelas")

    monkeypatch.setattr(catalog_service, "_semear_banco_do_tenant", explodir)

    with pytest.raises(RuntimeError):
        catalog_service.provision_tenant(
            catalog_db,
            TenantProvisionRequest(
                nome_empresa="Loja Meio Criada",
                identificador="meio_criada",
                admin_nome="Ninguém",
                admin_email="ninguem@meio.com",
                admin_senha="senhaInicial1",
                telefone="35999998888",
            ),
        )

    assert catalog_db.query(Tenant).count() == 0
    assert removidos == ["nexus_tenant_meio_criada"]


# ── Versionamento do banco ───────────────────────────────────────────────────

def test_banco_novo_nasce_marcado_na_revisao_atual(provisionar, db):
    """Sem a marca, o primeiro `alembic upgrade` tentaria recriar tudo."""
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    from app.database.versionamento import INI_TENANT

    provisionar()

    gravada = db.execute(text("SELECT version_num FROM alembic_version")).scalar()
    head = ScriptDirectory.from_config(Config(str(INI_TENANT))).get_current_head()
    assert gravada == head


def test_catalog_crud_service(catalog_db):
    assert len(catalog_service.list_tenants(catalog_db)) == 0

    novo = catalog_service.create_tenant(
        catalog_db,
        TenantCreate(
            identificador="loja_beta",
            nome="Loja Beta",
            db_name="nexus_tenant_loja_beta",
            db_user="root",
            db_senha="senhaSuperSecreta123",
        ),
    )
    assert novo.id is not None
    assert novo.identificador == "loja_beta"
    assert novo.db_senha_cifrada is not None
    assert novo.ativo is True

    # Busca por ID e por identificador
    por_id = catalog_service.get_tenant_by_id(catalog_db, novo.id)
    assert por_id is not None
    assert por_id.identificador == "loja_beta"

    por_ident = catalog_service.get_tenant_by_identificador(catalog_db, "  LOJA_BETA  ")
    assert por_ident is not None
    assert por_ident.id == novo.id

    # Listagem
    lista = catalog_service.list_tenants(catalog_db)
    assert len(lista) == 1

    # Atualização de status
    desativado = catalog_service.update_tenant_status(catalog_db, novo, False)
    assert desativado.ativo is False


def test_remover_banco_do_tenant_log_on_exception(monkeypatch):
    class MockEngine:
        def connect(self):
            raise RuntimeError("Database unreachable")

    monkeypatch.setattr("app.database.catalog.engine", MockEngine())
    # Não deve levantar exceção, apenas logar
    catalog_service._remover_banco_do_tenant("db_teste_inexistente")

