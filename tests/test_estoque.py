"""Validação de estoque no backend.

A regra existia apenas na tela de vendas: uma chamada direta à API (ou duas
vendas simultâneas) deixava o saldo negativo.
"""
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.modules.financeiros.models import FormaPagamento
from app.modules.produtos import service as produtos_service
from app.modules.produtos.models import Produto
from app.modules.produtos.schemas import MovimentacaoCreate
from app.modules.vendas import service as vendas_service
from app.modules.vendas.models import Venda
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


@pytest.fixture(autouse=True)
def dinheiro(db):
    """Venda concluída precisa estar paga por inteiro: todo teste tem uma forma à vista."""
    db.add(FormaPagamento(id=1, nome="Dinheiro", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0))
    db.commit()


def _pago(total) -> list[dict]:
    return [{"forma_pagamento_id": 1, "valor": Decimal(total)}]


@pytest.fixture
def produto(db):
    """Um produto com 10 unidades em estoque."""
    p = Produto(id=1, nome="Caneta Azul", sku="CAN-01", preco_custo=Decimal("4"),
                preco_venda=Decimal("10"), saldo_atual=Decimal("10"),
                estoque_minimo=Decimal("2"), unidade_medida="un", ativo=True)
    db.add(p)
    db.commit()
    return p


def _venda(quantidade, status="concluida", produto_id=1):
    return VendaCreate(
        itens=[{"produto_id": produto_id, "quantidade": Decimal(quantidade),
                "preco_unitario": Decimal("10")}],
        pagamentos=_pago(Decimal(quantidade) * 10), status=status,
    )


def _saldo(db, produto_id=1) -> Decimal:
    db.expire_all()
    return db.get(Produto, produto_id).saldo_atual


# ── Venda ────────────────────────────────────────────────────────────────────

def test_venda_dentro_do_saldo_baixa_o_estoque(db, produto):
    vendas_service.create_venda(db, _venda(4))
    assert _saldo(db) == Decimal("6")


def test_venda_acima_do_saldo_e_recusada(db, produto):
    with pytest.raises(HTTPException) as exc:
        vendas_service.create_venda(db, _venda(11))

    assert exc.value.status_code == 400
    assert "Estoque insuficiente" in exc.value.detail
    assert "Caneta Azul" in exc.value.detail
    assert "disponível: 10" in exc.value.detail


def test_venda_recusada_nao_altera_o_saldo_nem_grava_a_venda(db, produto):
    with pytest.raises(HTTPException):
        vendas_service.create_venda(db, _venda(11))
    db.rollback()

    assert _saldo(db) == Decimal("10")
    assert db.query(Venda).count() == 0


def test_soma_quantidades_do_mesmo_produto_em_itens_separados(db, produto):
    """6 + 6 do mesmo produto passa de 10, mesmo cada linha cabendo sozinha."""
    venda = VendaCreate(
        itens=[
            {"produto_id": 1, "quantidade": Decimal("6"), "preco_unitario": Decimal("10")},
            {"produto_id": 1, "quantidade": Decimal("6"), "preco_unitario": Decimal("10")},
        ],
        pagamentos=_pago(120), status="concluida",
    )
    with pytest.raises(HTTPException) as exc:
        vendas_service.create_venda(db, venda)
    assert "pedido: 12" in exc.value.detail


def test_erro_lista_todos_os_produtos_em_falta(db, produto):
    db.add(Produto(id=2, nome="Caderno", sku="CAD-01", preco_custo=Decimal("9"),
                   preco_venda=Decimal("20"), saldo_atual=Decimal("1"),
                   estoque_minimo=Decimal("1"), unidade_medida="un", ativo=True))
    db.commit()

    venda = VendaCreate(
        itens=[
            {"produto_id": 1, "quantidade": Decimal("50"), "preco_unitario": Decimal("10")},
            {"produto_id": 2, "quantidade": Decimal("50"), "preco_unitario": Decimal("20")},
        ],
        pagamentos=_pago(1500), status="concluida",
    )
    with pytest.raises(HTTPException) as exc:
        vendas_service.create_venda(db, venda)

    assert "Caneta Azul" in exc.value.detail and "Caderno" in exc.value.detail


def test_produto_inexistente_e_recusado(db, produto):
    with pytest.raises(HTTPException) as exc:
        vendas_service.create_venda(db, _venda(1, produto_id=999))
    assert exc.value.status_code == 400
    assert "não encontrado" in exc.value.detail


# ── Orçamento não mexe no estoque ────────────────────────────────────────────

def test_orcamento_acima_do_saldo_e_permitido(db, produto):
    """Venda em aberto não baixa estoque, então não há o que validar."""
    venda = vendas_service.create_venda(db, _venda(99, status="prospecto"))
    assert venda.status == "prospecto"
    assert _saldo(db) == Decimal("10")


def test_concluir_orcamento_sem_saldo_e_recusado(db, produto):
    venda = vendas_service.create_venda(db, _venda(99, status="prospecto"))

    with pytest.raises(HTTPException) as exc:
        vendas_service.update_venda(db, venda, VendaUpdate(status="concluida"))
    assert "Estoque insuficiente" in exc.value.detail


def test_concluir_orcamento_com_saldo_baixa_o_estoque(db, produto):
    venda = vendas_service.create_venda(db, _venda(3, status="prospecto"))
    vendas_service.update_venda(db, venda, VendaUpdate(status="concluida"))
    assert _saldo(db) == Decimal("7")


def test_cancelar_e_reconcluir_respeita_o_saldo_devolvido(db, produto):
    venda = vendas_service.create_venda(db, _venda(10))
    assert _saldo(db) == Decimal("0")

    vendas_service.update_venda(db, venda, VendaUpdate(status="cancelada"))
    assert _saldo(db) == Decimal("10")  # estorno devolveu

    vendas_service.update_venda(db, venda, VendaUpdate(status="concluida"))
    assert _saldo(db) == Decimal("0")


# ── Movimentação manual ──────────────────────────────────────────────────────

def test_saida_manual_acima_do_saldo_e_recusada(db, produto):
    with pytest.raises(HTTPException) as exc:
        produtos_service.create_movimentacao(db, MovimentacaoCreate(
            produto_id=1, tipo_movimentacao="saida", quantidade=Decimal("11"), motivo="avaria",
        ))
    assert exc.value.status_code == 400
    assert "Saída maior que o saldo" in exc.value.detail
    db.rollback()
    assert _saldo(db) == Decimal("10")


def test_saida_manual_dentro_do_saldo(db, produto):
    produtos_service.create_movimentacao(db, MovimentacaoCreate(
        produto_id=1, tipo_movimentacao="saida", quantidade=Decimal("4"), motivo="avaria",
    ))
    assert _saldo(db) == Decimal("6")


def test_entrada_manual_nao_tem_limite(db, produto):
    produtos_service.create_movimentacao(db, MovimentacaoCreate(
        produto_id=1, tipo_movimentacao="entrada", quantidade=Decimal("500"), motivo="compra",
    ))
    assert _saldo(db) == Decimal("510")


def test_quantidade_negativa_e_recusada_no_schema():
    """Uma 'saída' negativa aumentaria o saldo e burlaria a validação."""
    with pytest.raises(ValidationError):
        MovimentacaoCreate(produto_id=1, tipo_movimentacao="saida",
                           quantidade=Decimal("-5"), motivo="tentativa")
