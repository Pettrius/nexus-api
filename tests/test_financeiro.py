"""Financeiro: parcelamento, geração de títulos da venda, status e KPIs."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.modules.financeiros import service as financeiro_service
from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.financeiros.schemas import TituloCreate
from app.modules.produtos.models import Produto
from app.modules.vendas import service as vendas_service
from app.modules.vendas.schemas import VendaCreate, VendaUpdate


@pytest.fixture
def catalogo(db):
    """Formas de pagamento e um produto de R$ 100."""
    formas = {
        "dinheiro": FormaPagamento(nome="Dinheiro", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
        "credito_1x": FormaPagamento(nome="Crédito 1x", taxa_percentual=0, taxa_fixa=0, dias_recebimento=30),
        "credito_4x": FormaPagamento(
            nome="Crédito 4x", taxa_percentual=0, taxa_fixa=0,
            dias_recebimento=30, numero_parcelas=4, intervalo_dias=30,
        ),
    }
    db.add_all(formas.values())
    db.add(Produto(id=1, nome="Item", sku="X1", preco_custo=10, preco_venda=100,
                   saldo_atual=100, estoque_minimo=1, unidade_medida="un", ativo=True))
    db.commit()
    return formas


def _vender(db, pagamentos, total=Decimal("100")):
    return vendas_service.create_venda(db, VendaCreate(
        itens=[{"produto_id": 1, "quantidade": 1, "preco_unitario": total}],
        pagamentos=pagamentos,
        status="concluida",
    ))


def _titulos(db, venda):
    return list(db.query(FinanceiroTitulo)
                .filter_by(venda_id=venda.id)
                .order_by(FinanceiroTitulo.data_vencimento).all())


# ── Parcelamento ─────────────────────────────────────────────────────────────

def test_venda_parcelada_gera_um_titulo_por_parcela(db, catalogo):
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_4x"].id, "valor": Decimal("100")}])
    titulos = _titulos(db, venda)

    assert len(titulos) == 4
    assert [float(t.valor) for t in titulos] == [25.0, 25.0, 25.0, 25.0]
    assert sum(t.valor for t in titulos) == Decimal("100")

    # A data base é a da venda (gravada pelo banco), não a data local do teste.
    base = venda.data_venda.date()
    assert [t.data_vencimento for t in titulos] == [
        base + timedelta(days=30), base + timedelta(days=60),
        base + timedelta(days=90), base + timedelta(days=120),
    ]
    assert [t.status for t in titulos] == ["pendente"] * 4
    assert titulos[0].descricao.endswith("(1/4)")


def test_centavos_da_divisao_vao_para_a_primeira_parcela(db, catalogo):
    """R$ 100,00 em 3x = 33,34 + 33,33 + 33,33 — a soma tem que fechar."""
    forma = FormaPagamento(nome="Crédito 3x", taxa_percentual=0, taxa_fixa=0,
                           dias_recebimento=30, numero_parcelas=3, intervalo_dias=30)
    db.add(forma)
    db.commit()

    venda = _vender(db, [{"forma_pagamento_id": forma.id, "valor": Decimal("100")}])
    valores = [t.valor for t in _titulos(db, venda)]

    assert valores == [Decimal("33.34"), Decimal("33.33"), Decimal("33.33")]
    assert sum(valores) == Decimal("100")


def test_forma_a_vista_continua_com_titulo_unico_ja_pago(db, catalogo):
    venda = _vender(db, [{"forma_pagamento_id": catalogo["dinheiro"].id, "valor": Decimal("100")}])
    titulos = _titulos(db, venda)

    assert len(titulos) == 1
    assert titulos[0].status == "pago"
    assert titulos[0].data_pagamento == venda.data_venda.date()
    assert "(1/" not in (titulos[0].descricao or "")


# ── Pagamentos iguais não colapsam mais ──────────────────────────────────────

def test_dois_pagamentos_de_mesmo_valor_e_forma_geram_dois_titulos(db, catalogo):
    """Antes os dois viravam um título só e metade do dinheiro sumia."""
    venda = _vender(db, [
        {"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("50")},
        {"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("50")},
    ])
    titulos = _titulos(db, venda)

    assert len(titulos) == 2
    assert sum(t.valor for t in titulos) == Decimal("100")


def test_reconcluir_venda_cancelada_nao_duplica_titulos(db, catalogo):
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_4x"].id, "valor": Decimal("100")}])
    vendas_service.update_venda(db, venda, VendaUpdate(status="cancelada"))
    assert {t.status for t in _titulos(db, venda)} == {"cancelado"}

    vendas_service.update_venda(db, venda, VendaUpdate(status="concluida"))
    titulos = _titulos(db, venda)
    assert len(titulos) == 4, "títulos cancelados deveriam ter sido substituídos"
    assert sum(t.valor for t in titulos) == Decimal("100")


# ── Lançamento manual já quitado ─────────────────────────────────────────────

def test_titulo_criado_como_pago_permanece_pago(db):
    """A tela oferece 'Status inicial: pago'; antes o backend ignorava e gravava pendente."""
    titulo = financeiro_service.create_titulo(db, TituloCreate(
        tipo="despesa", descricao="Conta de luz", valor=Decimal("400"),
        data_vencimento=date(2026, 9, 20), status="pago",
    ))
    assert titulo.status == "pago"
    assert titulo.data_pagamento == date(2026, 9, 20)


def test_titulo_pendente_nao_guarda_data_de_pagamento(db):
    titulo = financeiro_service.create_titulo(db, TituloCreate(
        tipo="despesa", descricao="Aluguel", valor=Decimal("1000"),
        data_vencimento=date(2026, 9, 20), status="pendente", data_pagamento=date(2026, 9, 20),
    ))
    assert titulo.status == "pendente" and titulo.data_pagamento is None


def test_status_atrasado_nao_e_mais_aceito():
    with pytest.raises(ValidationError):
        TituloCreate(tipo="despesa", valor=Decimal("1"), data_vencimento=date.today(), status="atrasado")


# ── Resumo (KPIs calculados no banco) ────────────────────────────────────────

def test_resumo_financeiro(db):
    ontem = date.today() - timedelta(days=1)
    amanha = date.today() + timedelta(days=1)
    db.add_all([
        FinanceiroTitulo(tipo="receita", valor=Decimal("300"), data_vencimento=amanha, status="pendente"),
        FinanceiroTitulo(tipo="receita", valor=Decimal("200"), data_vencimento=ontem, status="pendente"),
        FinanceiroTitulo(tipo="receita", valor=Decimal("500"), data_vencimento=ontem, status="pago"),
        FinanceiroTitulo(tipo="despesa", valor=Decimal("100"), data_vencimento=ontem, status="pendente"),
        FinanceiroTitulo(tipo="despesa", valor=Decimal("50"), data_vencimento=ontem, status="pago"),
        FinanceiroTitulo(tipo="despesa", valor=Decimal("999"), data_vencimento=ontem, status="cancelado"),
    ])
    db.commit()

    r = financeiro_service.resumo_financeiro(db)
    assert r["total_a_receber"] == Decimal("500")  # cancelado fica de fora
    assert r["quantidade_a_receber"] == 2
    assert r["total_a_pagar"] == Decimal("100")
    assert r["saldo_previsto"] == Decimal("400")
    assert r["saldo_realizado"] == Decimal("450")
    assert r["total_vencido_a_receber"] == Decimal("200")
    assert r["total_vencido_a_pagar"] == Decimal("100")
    assert r["quantidade_vencidos"] == 2


# ── Desconto: percentual ou em reais ─────────────────────────────────────────

def _venda_com_desconto(db, **desconto):
    return vendas_service.create_venda(db, VendaCreate(
        itens=[{"produto_id": 1, "quantidade": 3, "preco_unitario": Decimal("33.33")}],
        pagamentos=[], status="prospecto", **desconto,
    ))


def test_desconto_percentual(db, catalogo):
    venda = _venda_com_desconto(db, desconto_tipo="percentual", percentual_desconto=Decimal("10"))
    assert venda.valor_sem_desconto == Decimal("99.99")
    assert venda.valor_com_desconto == Decimal("89.99")  # 99,99 - 10,00 (9,999 arredondado ao centavo)
    assert venda.desconto_valor == Decimal("0")


def test_desconto_em_reais_respeita_o_centavo(db, catalogo):
    """Em reais o valor digitado vale exatamente, sem passar por percentual."""
    venda = _venda_com_desconto(db, desconto_tipo="valor", desconto_valor=Decimal("9.99"))
    assert venda.valor_com_desconto == Decimal("90.00")
    assert venda.desconto_valor == Decimal("9.99")
    # O percentual guardado passa a ser o derivado, para as telas que o exibem
    assert venda.percentual_desconto == Decimal("9.99")


def test_desconto_em_reais_maior_que_a_venda_e_recusado(db, catalogo):
    from fastapi import HTTPException
    with pytest.raises(HTTPException) as exc:
        _venda_com_desconto(db, desconto_tipo="valor", desconto_valor=Decimal("500"))
    assert exc.value.status_code == 400
    assert "maior que o total" in exc.value.detail


def test_trocar_desconto_de_percentual_para_reais_na_edicao(db, catalogo):
    venda = _venda_com_desconto(db, desconto_tipo="percentual", percentual_desconto=Decimal("10"))
    atualizada = vendas_service.update_venda(db, venda, VendaUpdate(
        desconto_tipo="valor", desconto_valor=Decimal("20"),
    ))
    assert atualizada.valor_com_desconto == Decimal("79.99")
    assert atualizada.desconto_valor == Decimal("20")


# ── Filtro de vendas por cliente (visão do cliente em Pessoas) ───────────────

def test_listar_vendas_filtrando_por_cliente(db, catalogo):
    from app.modules.pessoas.models import Pessoa
    db.add_all([Pessoa(id=10, nome="Cliente A", is_cliente=True),
                Pessoa(id=11, nome="Cliente B", is_cliente=True)])
    db.commit()

    item = [{"produto_id": 1, "quantidade": 1, "preco_unitario": Decimal("100")}]
    vendas_service.create_venda(db, VendaCreate(cliente_id=10, itens=item, pagamentos=[], status="prospecto"))
    vendas_service.create_venda(db, VendaCreate(cliente_id=10, itens=item, pagamentos=[], status="prospecto"))
    vendas_service.create_venda(db, VendaCreate(cliente_id=11, itens=item, pagamentos=[], status="prospecto"))

    do_cliente_a = vendas_service.list_vendas(db, cliente_id=10)
    assert len(do_cliente_a) == 2
    assert all(v.cliente_id == 10 for v in do_cliente_a)
    assert len(vendas_service.list_vendas(db)) == 3


def test_listar_vendas_filtrando_por_status(db, catalogo):
    item = [{"produto_id": 1, "quantidade": 1, "preco_unitario": Decimal("100")}]
    vendas_service.create_venda(db, VendaCreate(itens=item, pagamentos=[], status="prospecto"))
    vendas_service.create_venda(db, VendaCreate(
        itens=item, status="concluida",
        pagamentos=[{"forma_pagamento_id": catalogo["dinheiro"].id, "valor": Decimal("100")}],
    ))

    assert len(vendas_service.list_vendas(db, status="concluida")) == 1
    assert len(vendas_service.list_vendas(db, status="todos")) == 2
