"""Cache de engines por empresa.

Cada empresa viva segura um pool de conexões. Sem despejo, um servidor com
muitas empresas estoura o max_connections do MySQL — e o cache nunca encolhia.

As engines destes testes nunca conectam: `create_engine` só abre conexão no
primeiro uso, e aqui ninguém usa.
"""
import time

import pytest

from app.catalog.models import Tenant
from app.config import settings
from app.database import tenant as tenant_db


@pytest.fixture(autouse=True)
def cache_limpo():
    """Cada teste começa e termina sem nada em cache."""
    tenant_db._conexoes.clear()
    yield
    tenant_db._conexoes.clear()


def _tenant(id_: int) -> Tenant:
    return Tenant(
        id=id_,
        identificador=f"empresa{id_}",
        nome=f"Empresa {id_}",
        db_host="localhost",
        db_port=3306,
        db_name=f"nexus_tenant_empresa{id_}",
        db_user=None,
        db_senha_cifrada=None,
        ativo=True,
    )


def _envelhecer(tenant_id: int, segundos: float) -> None:
    tenant_db._conexoes[tenant_id].ultimo_uso -= segundos


def test_mesma_empresa_reusa_a_engine():
    primeira = tenant_db.get_tenant_engine(_tenant(1))
    segunda = tenant_db.get_tenant_engine(_tenant(1))

    assert primeira is segunda
    assert tenant_db.conexoes_em_cache() == 1


def test_empresas_diferentes_tem_engines_diferentes():
    assert tenant_db.get_tenant_engine(_tenant(1)) is not tenant_db.get_tenant_engine(_tenant(2))
    assert tenant_db.conexoes_em_cache() == 2


def test_sessionmaker_fica_amarrado_a_engine_da_empresa():
    fabrica = tenant_db.get_tenant_sessionmaker(_tenant(1))

    assert fabrica is tenant_db.get_tenant_sessionmaker(_tenant(1))
    assert fabrica.kw["bind"] is tenant_db.get_tenant_engine(_tenant(1))


def test_engine_parada_ha_muito_tempo_sai_do_cache():
    tenant_db.get_tenant_engine(_tenant(1))
    _envelhecer(1, tenant_db.TTL_OCIOSA_SEGUNDOS + 1)

    tenant_db.get_tenant_engine(_tenant(2))  # qualquer acesso dispara a limpeza

    assert tenant_db.conexoes_em_cache() == 1
    assert 1 not in tenant_db._conexoes


def test_engine_em_uso_recente_nao_e_despejada():
    tenant_db.get_tenant_engine(_tenant(1))
    tenant_db.get_tenant_engine(_tenant(2))

    assert tenant_db.conexoes_em_cache() == 2


def test_acima_do_limite_a_menos_usada_sai(monkeypatch):
    monkeypatch.setattr(settings, "TENANT_ENGINE_CACHE_MAX", 3)

    for id_ in (1, 2, 3):
        tenant_db.get_tenant_engine(_tenant(id_))
        _envelhecer(id_, tenant_db.CARENCIA_SEGUNDOS + 10 - id_)  # 1 é a mais antiga

    tenant_db.get_tenant_engine(_tenant(4))

    assert tenant_db.conexoes_em_cache() == 3
    assert 1 not in tenant_db._conexoes
    assert {2, 3, 4} <= set(tenant_db._conexoes)


def test_empresa_dentro_da_carencia_nao_e_despejada_pelo_limite(monkeypatch):
    """Descartar uma engine em uso fecharia conexões de uma requisição em curso."""
    monkeypatch.setattr(settings, "TENANT_ENGINE_CACHE_MAX", 2)

    for id_ in (1, 2, 3):
        tenant_db.get_tenant_engine(_tenant(id_))

    assert tenant_db.conexoes_em_cache() == 3  # passa do teto, mas ninguém é derrubado


def test_descartar_conexoes_esquece_a_empresa():
    tenant_db.get_tenant_engine(_tenant(1))

    tenant_db.descartar_conexoes(1)

    assert tenant_db.conexoes_em_cache() == 0
    assert tenant_db.get_tenant_engine(_tenant(1)) is not None  # recria sem drama


def test_descartar_empresa_que_nao_esta_em_cache_nao_quebra():
    tenant_db.descartar_conexoes(999)


def test_ultimo_uso_e_atualizado_a_cada_acesso():
    tenant_db.get_tenant_engine(_tenant(1))
    _envelhecer(1, 100)
    antes = tenant_db._conexoes[1].ultimo_uso

    tenant_db.get_tenant_engine(_tenant(1))

    assert tenant_db._conexoes[1].ultimo_uso > antes
    assert tenant_db._conexoes[1].ultimo_uso <= time.monotonic()
