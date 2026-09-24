"""Fechamento da venda: pagamentos, arredondamento e venda concluída travada.

- Uma venda de R$ 4.200 concluída com R$ 10 lançados era aceita: baixava o
  estoque, entrava inteira no faturamento e deixava R$ 10 a receber.
- Desconto seguia o arredondamento do Python (meio centavo vai para o par) e
  a tela o comercial (meio centavo sobe): 4,525 era 4,52 no banco e 4,53 na tela.
  Item e taxa nem eram arredondados.
- A API aceitava trocar itens e pagamentos de uma venda concluída sem refazer
  estoque nem títulos.
"""
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.produtos.models import Produto
from app.modules.vendas import service
from app.modules.vendas.models import Venda, VendaPagamento
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


@pytest.fixture(autouse=True)
def cadastro(db):
    db.add_all([
        FormaPagamento(id=1, nome="Pix", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
        FormaPagamento(id=2, nome="Crédito", taxa_percentual=Decimal("2.99"), taxa_fixa=0,
                       dias_recebimento=30),
        Produto(id=1, nome="Notebook", sku="NOT", preco_custo=1, preco_venda=4200, saldo_atual=10,
                estoque_minimo=1, unidade_medida="un", ativo=True),
        Produto(id=2, nome="Queijo", sku="QJO", preco_custo=1, preco_venda=Decimal("3.33"),
                saldo_atual=100, estoque_minimo=1, unidade_medida="kg", ativo=True),
    ])
    db.commit()


def _venda(preco="4200", quantidade="1", pagamentos=None, status="concluida", **desconto):
    return VendaCreate(
        itens=[{"produto_id": 1, "quantidade": Decimal(quantidade), "preco_unitario": Decimal(preco)}],
        pagamentos=pagamentos if pagamentos is not None else [],
        status=status,
        **desconto,
    )


def _pix(valor):
    return {"forma_pagamento_id": 1, "valor": Decimal(valor)}


# ── Pagamentos x total ───────────────────────────────────────────────────────

def test_pagamento_menor_que_o_total_e_recusado_e_nada_e_gravado(db):
    with pytest.raises(HTTPException) as erro:
        service.create_venda(db, _venda(pagamentos=[_pix("10")]))
    db.rollback()

    assert erro.value.status_code == 400
    assert erro.value.detail == (
        "Os pagamentos somam R$ 10,00, mas o total da venda é R$ 4.200,00 (faltam R$ 4.190,00). "
        "Para concluir, a soma dos pagamentos precisa ser igual ao total."
    )
    assert db.query(Venda).count() == 0
    assert db.get(Produto, 1).saldo_atual == 10  # o estoque não saiu


def test_pagamento_maior_que_o_total_tambem_e_recusado(db):
    """Troco não é pagamento: lança-se o que o cliente deve."""
    with pytest.raises(HTTPException) as erro:
        service.create_venda(db, _venda(pagamentos=[_pix("5000")]))

    assert "sobram R$ 800,00" in erro.value.detail


def test_varios_pagamentos_que_fecham_o_total_concluem(db):
    venda = service.create_venda(db, _venda(pagamentos=[_pix("4000"), _pix("200")]))

    a_receber = sum(t.valor for t in db.query(FinanceiroTitulo).filter_by(venda_id=venda.id))
    assert venda.status == "concluida"
    assert a_receber == Decimal("4200.00")


def test_orcamento_pode_ficar_sem_pagamento(db):
    venda = service.create_venda(db, _venda(status="prospecto"))

    assert venda.status == "prospecto"


def test_concluir_orcamento_sem_pagamento_e_recusado(db):
    orcamento = service.create_venda(db, _venda(status="prospecto"))

    with pytest.raises(HTTPException) as erro:
        service.update_venda(db, orcamento, VendaUpdate(status="concluida"))

    assert "faltam R$ 4.200,00" in erro.value.detail


def test_venda_com_desconto_total_conclui_sem_pagamento(db):
    venda = service.create_venda(db, _venda(desconto_tipo="percentual", percentual_desconto=Decimal("100")))

    assert venda.valor_com_desconto == Decimal("0.00")
    assert venda.status == "concluida"


# ── Arredondamento único ─────────────────────────────────────────────────────

@pytest.mark.parametrize(("preco", "percentual", "desconto", "total"), [
    ("45.25", "10", "4.53", "40.72"),   # 4,525: meio centavo sobe (era 4,52)
    ("12.15", "30", "3.65", "8.50"),    # 3,645 -> 3,65 (era 3,64)
    ("0.25", "10", "0.03", "0.22"),     # 0,025 -> 0,03 (era 0,02)
    ("33.35", "15", "5.00", "28.35"),   # 5,0025 -> 5,00
])
def test_desconto_percentual_usa_arredondamento_comercial(db, preco, percentual, desconto, total):
    venda = service.create_venda(db, _venda(
        preco=preco, status="prospecto", desconto_tipo="percentual", percentual_desconto=Decimal(percentual),
    ))

    assert venda.valor_sem_desconto - venda.valor_com_desconto == Decimal(desconto)
    assert venda.valor_com_desconto == Decimal(total)


def test_item_fracionado_e_arredondado_no_centavo(db):
    """2,5 kg a R$ 3,33 = 8,325: o item vale R$ 8,33, e o total da venda também."""
    venda = service.create_venda(db, VendaCreate(
        itens=[{"produto_id": 2, "quantidade": Decimal("2.5"), "preco_unitario": Decimal("3.33")}],
        pagamentos=[_pix("8.33")],
        status="concluida",
    ))

    assert venda.valor_sem_desconto == Decimal("8.33")


def test_taxa_arredondada_por_pagamento_fecha_com_a_da_venda(db):
    """2,99% de R$ 33,33 = 0,9966 -> R$ 1,00 em cada; a venda soma as taxas gravadas."""
    credito = {"forma_pagamento_id": 2, "valor": Decimal("33.33")}
    venda = service.create_venda(db, _venda(preco="66.66", pagamentos=[credito, credito]))

    gravadas = [p.valor_taxa for p in db.query(VendaPagamento).filter_by(venda_id=venda.id)]
    assert gravadas == [Decimal("1.00"), Decimal("1.00")]
    assert venda.valor_taxa_pagamento == Decimal("2.00")
    assert venda.valor_liquido == Decimal("64.66")


# ── Venda concluída ──────────────────────────────────────────────────────────

@pytest.mark.parametrize("alteracao", [
    {"pagamentos": [{"forma_pagamento_id": 1, "valor": Decimal("10")}]},
    {"itens": [{"produto_id": 1, "quantidade": Decimal("2"), "preco_unitario": Decimal("4200")}]},
    {"percentual_desconto": Decimal("50")},
    {"cliente_id": 1},
])
def test_venda_concluida_nao_troca_o_que_gerou_estoque_e_financeiro(db, alteracao):
    venda = service.create_venda(db, _venda(pagamentos=[_pix("4200")]))

    with pytest.raises(HTTPException) as erro:
        service.update_venda(db, venda, VendaUpdate(**alteracao))

    assert erro.value.status_code == 409
    assert "Cancele a venda e registre uma nova" in erro.value.detail


def test_venda_concluida_ainda_aceita_observacao_e_cancelamento(db):
    venda = service.create_venda(db, _venda(pagamentos=[_pix("4200")]))

    service.update_venda(db, venda, VendaUpdate(observacoes="Entregue na loja"))
    service.update_venda(db, venda, VendaUpdate(status="cancelada"))

    assert venda.observacoes == "Entregue na loja"
    assert venda.status == "cancelada"
    assert db.get(Produto, 1).saldo_atual == 10  # estoque devolvido
