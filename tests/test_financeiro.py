"""Financeiro: parcelamento, geração de títulos da venda, status e KPIs."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from pydantic import ValidationError

from app.modules.financeiros import service as financeiro_service
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo, FormaPagamento
from app.modules.financeiros.schemas import (
    CategoriaCreate,
    CategoriaUpdate,
    FormaPagamentoCreate,
    FormaPagamentoUpdate,
    TituloCreate,
    TituloUpdate,
)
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


# ── Criar e editar usam o mesmo cálculo ──────────────────────────────────────

def _totais(venda):
    return (venda.valor_sem_desconto, venda.percentual_desconto, venda.desconto_valor,
            venda.valor_com_desconto, venda.valor_taxa_pagamento, venda.valor_liquido)


def test_editar_para_os_mesmos_dados_reproduz_os_totais_da_criacao(db, catalogo):
    """O cálculo vivia duplicado entre create e update: um podia divergir do outro."""
    itens = [{"produto_id": 1, "quantidade": Decimal("3"), "preco_unitario": Decimal("33.33")}]
    pagamentos = [{"forma_pagamento_id": catalogo["credito_4x"].id, "valor": Decimal("89.99")}]

    criada = vendas_service.create_venda(db, VendaCreate(
        itens=itens, pagamentos=pagamentos, status="prospecto",
        desconto_tipo="percentual", percentual_desconto=Decimal("10"),
    ))
    esperado = _totais(criada)

    vazia = vendas_service.create_venda(db, VendaCreate(
        itens=[{"produto_id": 1, "quantidade": Decimal("1"), "preco_unitario": Decimal("1")}],
        pagamentos=[], status="prospecto",
    ))
    editada = vendas_service.update_venda(db, vazia, VendaUpdate(
        itens=itens, pagamentos=pagamentos,
        desconto_tipo="percentual", percentual_desconto=Decimal("10"),
    ))

    assert _totais(editada) == esperado


def test_taxa_do_pagamento_e_a_mesma_nos_dois_caminhos(db, catalogo):
    forma = FormaPagamento(nome="Com taxa", taxa_percentual=Decimal("3"), taxa_fixa=Decimal("0.50"),
                           dias_recebimento=30)
    db.add(forma)
    db.commit()

    itens = [{"produto_id": 1, "quantidade": Decimal("1"), "preco_unitario": Decimal("100")}]
    pagamentos = [{"forma_pagamento_id": forma.id, "valor": Decimal("100")}]

    criada = vendas_service.create_venda(db, VendaCreate(itens=itens, pagamentos=pagamentos, status="prospecto"))
    editada = vendas_service.update_venda(
        db,
        vendas_service.create_venda(db, VendaCreate(itens=itens, pagamentos=[], status="prospecto")),
        VendaUpdate(pagamentos=pagamentos),
    )

    # 100 x 3% + 0,50 = 3,50
    assert criada.valor_taxa_pagamento == Decimal("3.50") == editada.valor_taxa_pagamento
    assert criada.valor_liquido == editada.valor_liquido == Decimal("96.50")


# ── Títulos com origem em venda ──────────────────────────────────────────────

def test_titulo_de_venda_nao_aceita_mudanca_de_valor(db, catalogo):
    """Editar o valor pelo financeiro não fecharia com a venda — e sumiria na
    próxima edição dela, que recria os títulos em aberto."""
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("100")}])
    titulo = _titulos(db, venda)[0]

    with pytest.raises(HTTPException) as erro:
        financeiro_service.update_titulo(db, titulo, TituloUpdate(valor=Decimal("10")))

    assert erro.value.status_code == 409
    db.refresh(titulo)
    assert titulo.valor == Decimal("100")


def test_titulo_de_venda_aceita_baixa_de_pagamento(db, catalogo):
    """O que o caixa faz de fato — dar baixa — continua liberado."""
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("100")}])
    titulo = _titulos(db, venda)[0]

    atualizado = financeiro_service.update_titulo(
        db, titulo, TituloUpdate(status="pago", data_pagamento=date.today()),
    )

    assert atualizado.status == "pago"
    assert atualizado.data_pagamento == date.today()


def test_reenviar_o_mesmo_valor_nao_e_bloqueado(db, catalogo):
    """O formulário devolve o título inteiro: repetir o valor atual não é edição."""
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("100")}])
    titulo = _titulos(db, venda)[0]

    atualizado = financeiro_service.update_titulo(
        db, titulo, TituloUpdate(valor=titulo.valor, observacoes="conferido"),
    )

    assert atualizado.observacoes == "conferido"


def test_titulo_de_venda_nao_pode_ser_excluido(db, catalogo):
    venda = _vender(db, [{"forma_pagamento_id": catalogo["credito_1x"].id, "valor": Decimal("100")}])
    titulo = _titulos(db, venda)[0]

    with pytest.raises(HTTPException) as erro:
        financeiro_service.delete_titulo(db, titulo)

    assert erro.value.status_code == 409
    assert db.query(FinanceiroTitulo).filter_by(id=titulo.id).count() == 1


def test_titulo_avulso_continua_editavel_e_removivel(db):
    titulo = financeiro_service.create_titulo(db, TituloCreate(
        tipo="despesa", descricao="Aluguel", valor=Decimal("1500"),
        data_vencimento=date.today(),
    ))

    financeiro_service.update_titulo(db, titulo, TituloUpdate(valor=Decimal("1600")))
    assert titulo.valor == Decimal("1600")

    financeiro_service.delete_titulo(db, titulo)
    assert db.query(FinanceiroTitulo).count() == 0


# ── Categoria coerente com o tipo do título ──────────────────────────────────

def test_categoria_de_despesa_recusada_em_titulo_de_receita(db):
    categoria = CategoriaFinanceira(nome="Aluguel", tipo="despesa")
    db.add(categoria)
    db.commit()

    with pytest.raises(HTTPException) as erro:
        financeiro_service.create_titulo(db, TituloCreate(
            tipo="receita", descricao="Serviço", valor=Decimal("100"),
            data_vencimento=date.today(), categoria_id=categoria.id,
        ))

    assert erro.value.status_code == 400
    assert "despesa" in erro.value.detail


def test_categoria_inexistente_e_recusada(db):
    with pytest.raises(HTTPException) as erro:
        financeiro_service.create_titulo(db, TituloCreate(
            tipo="receita", descricao="Serviço", valor=Decimal("100"),
            data_vencimento=date.today(), categoria_id=999,
        ))

    assert erro.value.status_code == 404


def test_edicao_nao_deixa_trocar_por_categoria_do_outro_tipo(db):
    receita = CategoriaFinanceira(nome="Vendas", tipo="receita")
    despesa = CategoriaFinanceira(nome="Aluguel", tipo="despesa")
    db.add_all([receita, despesa])
    db.commit()

    titulo = financeiro_service.create_titulo(db, TituloCreate(
        tipo="receita", descricao="Serviço", valor=Decimal("100"),
        data_vencimento=date.today(), categoria_id=receita.id,
    ))

    with pytest.raises(HTTPException) as erro:
        financeiro_service.update_titulo(db, titulo, TituloUpdate(categoria_id=despesa.id))

    assert erro.value.status_code == 400


# ── Testes Unitários de Formas de Pagamento e Categorias (Service) ───────────

def test_crud_formas_de_pagamento_service(db):
    # Criar
    fp_dados = FormaPagamentoCreate(nome="Boleto Bancário 3x", dias_recebimento=2, numero_parcelas=3)
    fp = financeiro_service.create_forma_pagamento(db, fp_dados)
    assert fp.id is not None
    assert fp.nome == "Boleto Bancário 3x"

    # Listar e Buscar
    lista = financeiro_service.list_formas_pagamento(db)
    assert any(item.id == fp.id for item in lista)
    assert financeiro_service.get_forma_pagamento(db, fp.id) is not None
    assert financeiro_service.get_forma_pagamento(db, 99999) is None

    # Atualizar
    atualizada = financeiro_service.update_forma_pagamento(
        db, fp, FormaPagamentoUpdate(nome="Boleto Bancário D+2")
    )
    assert atualizada.nome == "Boleto Bancário D+2"

    # Excluir
    fp_id = fp.id
    financeiro_service.delete_forma_pagamento(db, fp)
    assert financeiro_service.get_forma_pagamento(db, fp_id) is None


def test_crud_categorias_financeiras_service(db):
    # Criar
    cat_dados = CategoriaCreate(nome="Hospedagem em Nuvem", tipo="despesa", descricao="Servidores AWS")
    cat = financeiro_service.create_categoria(db, cat_dados)
    assert cat.id is not None
    assert cat.tipo == "despesa"

    # Listar e Buscar
    lista = financeiro_service.list_categorias(db)
    assert any(c.id == cat.id for c in lista)
    assert financeiro_service.get_categoria(db, cat.id) is not None
    assert financeiro_service.get_categoria(db, 99999) is None

    # Atualizar
    atualizada = financeiro_service.update_categoria(
        db, cat, CategoriaUpdate(descricao="Infraestrutura GCP e AWS")
    )
    assert atualizada.descricao == "Infraestrutura GCP e AWS"

    # Excluir
    cat_id = cat.id
    financeiro_service.delete_categoria(db, cat)
    assert financeiro_service.get_categoria(db, cat_id) is None


def test_excluir_titulo_pendente_service(db):
    t = financeiro_service.create_titulo(
        db, TituloCreate(tipo="despesa", descricao="Conta de Luz", valor=Decimal("250.00"), data_vencimento=date.today())
    )
    t_id = t.id
    financeiro_service.delete_titulo(db, t)
    assert financeiro_service.get_titulo(db, t_id) is None


def test_excluir_titulo_gerado_por_venda_lanca_409(db):
    t = financeiro_service.create_titulo(
        db, TituloCreate(tipo="receita", descricao="Parcela Venda", valor=Decimal("100.00"), data_vencimento=date.today())
    )
    t.venda_id = 999
    db.commit()

    with pytest.raises(HTTPException) as exc:
        financeiro_service.delete_titulo(db, t)
    assert exc.value.status_code == 409
    assert "gerado por uma venda" in exc.value.detail


def test_obter_resumo_financeiro_service(db):
    # Cria receita paga e despesa pendente
    t_rec = financeiro_service.create_titulo(
        db, TituloCreate(tipo="receita", descricao="Consultoria", valor=Decimal("1000.00"), data_vencimento=date.today())
    )
    financeiro_service.update_titulo(
        db, t_rec, TituloUpdate(status="pago", data_pagamento=date.today(), valor_pago=Decimal("1000.00"))
    )

    financeiro_service.create_titulo(
        db, TituloCreate(tipo="despesa", descricao="Material", valor=Decimal("300.00"), data_vencimento=date.today())
    )

    resumo = financeiro_service.resumo_financeiro(db)
    assert resumo["total_recebido"] == Decimal("1000.00")
    assert resumo["total_a_pagar"] == Decimal("300.00")
    assert resumo["saldo_realizado"] == Decimal("1000.00")


def test_list_titulos_filtros_busca_e_ordenacao_service(db):
    cat = financeiro_service.create_categoria(
        db, CategoriaCreate(nome="Serviços", tipo="receita")
    )
    t1 = financeiro_service.create_titulo(
        db, TituloCreate(tipo="receita", descricao="Projeto Alpha", valor=Decimal("500.00"),
                         data_vencimento=date.today() - timedelta(days=2), categoria_id=cat.id)
    )
    t2 = financeiro_service.create_titulo(
        db, TituloCreate(tipo="receita", descricao="Projeto Beta", valor=Decimal("800.00"),
                         data_vencimento=date.today() + timedelta(days=5), categoria_id=cat.id)
    )

    # Filtro de vencido
    vencidos = financeiro_service.list_titulos(db, status="vencido")
    assert any(t.id == t1.id for t in vencidos)
    assert not any(t.id == t2.id for t in vencidos)

    # Busca por texto na descrição
    busca_alpha = financeiro_service.list_titulos(db, busca="Alpha")
    assert len(busca_alpha) == 1
    assert busca_alpha[0].id == t1.id

    # Busca por id numérico com hash
    busca_id = financeiro_service.list_titulos(db, busca=f"#{t1.id}")
    assert len(busca_id) == 1
    assert busca_id[0].id == t1.id

    # Ordenações diferentes
    ordem_asc = financeiro_service.list_titulos(db, ordem="vencimento_asc")
    assert ordem_asc[0].data_vencimento <= ordem_asc[-1].data_vencimento

    ordem_id_desc = financeiro_service.list_titulos(db, ordem="id_desc")
    assert ordem_id_desc[0].id >= ordem_id_desc[-1].id




