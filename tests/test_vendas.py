"""Numeração das vendas.

O número saía de um MAX+1 lido antes do INSERT: duas vendas simultâneas
recebiam o mesmo número e uma delas quebrava contra o índice único.
"""
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.modules.produtos.models import Produto
from app.modules.vendas import service as vendas_service
from app.modules.vendas.models import Venda
from app.modules.vendas.schemas import VendaCreate


@pytest.fixture
def produto(db):
    p = Produto(id=1, nome="Caneta Azul", sku="CAN-01", preco_custo=Decimal("4"),
                preco_venda=Decimal("10"), saldo_atual=Decimal("100"),
                estoque_minimo=Decimal("2"), unidade_medida="un", ativo=True)
    db.add(p)
    db.commit()
    return p


def _vender(db):
    return vendas_service.create_venda(db, VendaCreate(
        itens=[{"produto_id": 1, "quantidade": Decimal("1"), "preco_unitario": Decimal("10")}],
        pagamentos=[], status="prospecto",
    ))


def test_numeros_sao_sequenciais(db, produto):
    numeros = [_vender(db).numero_venda for _ in range(3)]
    assert numeros == [1, 2, 3]


def test_numero_ja_usado_cede_a_vez_para_o_proximo(db, produto, monkeypatch):
    """Simula o outro caixa: o MAX+1 desta venda já foi gravado por outra."""
    primeira = _vender(db)
    original = vendas_service._proximo_numero_venda
    chamadas = []

    def numero_atrasado(sessao):
        chamadas.append(1)
        if len(chamadas) == 1:
            return primeira.numero_venda  # número que o concorrente acabou de usar
        return original(sessao)

    monkeypatch.setattr(vendas_service, "_proximo_numero_venda", numero_atrasado)

    segunda = _vender(db)

    assert len(chamadas) == 2  # precisou de uma segunda tentativa
    assert segunda.numero_venda == primeira.numero_venda + 1
    assert db.query(Venda).count() == 2


def test_venda_nao_fica_pela_metade_quando_o_numero_colide(db, produto, monkeypatch):
    """Esgotadas as tentativas, o caixa recebe um 409 — e nada é gravado."""
    primeira = _vender(db)
    monkeypatch.setattr(vendas_service, "_proximo_numero_venda", lambda _s: primeira.numero_venda)

    with pytest.raises(HTTPException) as erro:
        _vender(db)
    db.rollback()

    assert erro.value.status_code == 409
    assert db.query(Venda).count() == 1
