"""Indicadores do dashboard, calculados no banco.

O dashboard somava no navegador as 50 vendas mais recentes (o limite padrão da
listagem), chutava o custo em 55% do preço quando o produto não estava entre
os 50 carregados, descontava a compra de mercadoria duas vezes do lucro e
escondia prejuízo com Math.max(0, …). Cada teste aqui fixa um desses pontos.
"""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException

from app.core.authz import AcessoUsuario
from app.modules.ai.skills import skill_registry
from app.modules.financeiros import service as financeiro_service
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo
from app.modules.financeiros.schemas import CategoriaCreate, CategoriaUpdate
from app.modules.indicadores import service as indicadores
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda
from tests.conftest import criar_funcionario

ADMIN = AcessoUsuario(
    usuario_ativo=True, role_id=1, role_nome="Administrador", is_admin=True, permissoes=frozenset()
)
SENHA = "senha-de-teste"
HOJE = date.today()


@pytest.fixture
def produtos(db):
    """Caneta: custo 4, venda 10 | Caderno: custo 30, venda 50."""
    db.add_all([
        Produto(id=1, nome="Caneta", sku="CAN", preco_custo=Decimal("4"), preco_venda=Decimal("10"),
                saldo_atual=Decimal("100"), estoque_minimo=Decimal("5"), unidade_medida="un", ativo=True),
        Produto(id=2, nome="Caderno", sku="CAD", preco_custo=Decimal("30"), preco_venda=Decimal("50"),
                saldo_atual=Decimal("100"), estoque_minimo=Decimal("5"), unidade_medida="un", ativo=True),
    ])
    db.commit()


def _vender(db, numero, itens, dias_atras=0, status="concluida", desconto=Decimal("0"), taxa=Decimal("0")):
    """Venda com os totais coerentes, como a API gravaria."""
    bruto = sum(Decimal(qtd) * preco for _, qtd, preco in itens)
    com_desconto = bruto - desconto
    venda = Venda(
        numero_venda=numero, status=status,
        valor_sem_desconto=bruto, percentual_desconto=Decimal("0"),
        valor_com_desconto=com_desconto, valor_taxa_pagamento=taxa,
        valor_liquido=com_desconto - taxa,
        data_venda=datetime.now() - timedelta(days=dias_atras),
    )
    db.add(venda)
    db.flush()
    for produto_id, qtd, preco in itens:
        db.add(ItemVenda(venda_id=venda.id, produto_id=produto_id, quantidade=Decimal(qtd),
                         preco_unitario=preco, subtotal=Decimal(qtd) * preco))
    db.commit()
    return venda


def _titulo(db, valor, status="pago", dias=0, categoria=None, tipo="despesa", descricao="Conta"):
    vencimento = HOJE + timedelta(days=dias)
    titulo = FinanceiroTitulo(
        tipo=tipo, descricao=descricao, valor=Decimal(valor), status=status,
        data_vencimento=vencimento,
        data_pagamento=vencimento if status == "pago" else None,
        categoria_id=categoria.id if categoria else None,
    )
    db.add(titulo)
    db.commit()
    return titulo


def _resumo(db, inicio=None, fim=None, acesso=ADMIN):
    return indicadores.montar_resumo(db, acesso, inicio, fim)


# ── Faturamento ──────────────────────────────────────────────────────────────

def test_faturamento_considera_todas_as_vendas_nao_so_as_50_da_listagem(db, produtos):
    for numero in range(1, 61):
        _vender(db, numero, [(1, 1, Decimal("10"))])

    vendas = _resumo(db)["vendas"]

    assert vendas["quantidade"] == 60
    assert vendas["faturamento_bruto"] == Decimal("600.00")


def test_so_venda_concluida_entra_no_faturamento(db, produtos):
    _vender(db, 1, [(1, 1, Decimal("10"))])
    _vender(db, 2, [(1, 5, Decimal("10"))], status="cancelada")
    _vender(db, 3, [(1, 5, Decimal("10"))], status="prospecto")

    vendas = _resumo(db)["vendas"]

    assert vendas["quantidade"] == 1
    assert vendas["faturamento_bruto"] == Decimal("10.00")


def test_desconto_taxa_e_liquido_fecham_a_conta(db, produtos):
    _vender(db, 1, [(2, 2, Decimal("50"))], desconto=Decimal("10"), taxa=Decimal("2.70"))

    vendas = _resumo(db)["vendas"]

    assert vendas["faturamento_bruto"] == Decimal("100.00")
    assert vendas["descontos"] == Decimal("10.00")
    assert vendas["taxas"] == Decimal("2.70")
    assert vendas["faturamento_liquido"] == Decimal("87.30")
    assert vendas["ticket_medio"] == Decimal("87.30")


def test_periodo_recorta_pela_data_da_venda_com_as_pontas_inclusas(db, produtos):
    _vender(db, 1, [(1, 1, Decimal("10"))], dias_atras=0)
    _vender(db, 2, [(1, 1, Decimal("10"))], dias_atras=10)
    _vender(db, 3, [(1, 1, Decimal("10"))], dias_atras=40)

    ultimos_15 = _resumo(db, HOJE - timedelta(days=10), HOJE)["vendas"]

    assert ultimos_15["quantidade"] == 2  # a de 10 dias atrás entra: o dia inteiro conta


# ── Resultado ────────────────────────────────────────────────────────────────

def test_cmv_usa_o_custo_real_de_cada_produto(db, produtos):
    """Nada de 55% do preço: 3 canetas a R$ 4 + 1 caderno a R$ 30 = R$ 42."""
    _vender(db, 1, [(1, 3, Decimal("10")), (2, 1, Decimal("50"))])

    resultado = _resumo(db)["resultado"]

    assert resultado["custo_mercadorias"] == Decimal("42.00")
    assert resultado["lucro_bruto"] == Decimal("38.00")  # 80 - 42


def test_compra_de_mercadoria_nao_entra_como_despesa_operacional(db, produtos):
    """O custo da mercadoria já está no CMV: debitar a compra também contaria duas vezes."""
    compras = CategoriaFinanceira(nome="Compras de Mercadorias", tipo="despesa", custo_mercadoria=True)
    aluguel = CategoriaFinanceira(nome="Aluguel", tipo="despesa")
    db.add_all([compras, aluguel])
    db.commit()

    _vender(db, 1, [(2, 10, Decimal("50"))])        # receita 500, CMV 300
    _titulo(db, "1000", categoria=compras)           # reposição de estoque
    _titulo(db, "100", categoria=aluguel)
    _titulo(db, "50")                                # despesa sem categoria também conta

    resultado = _resumo(db)["resultado"]

    assert resultado["despesas_operacionais"] == Decimal("150.00")
    assert resultado["lucro_liquido"] == Decimal("50.00")  # 500 - 300 - 150


def test_prejuizo_aparece_negativo(db, produtos):
    """O dashboard escondia prejuízo com Math.max(0, …)."""
    _vender(db, 1, [(2, 1, Decimal("20"))])  # vendeu a 20 o que custa 30

    resultado = _resumo(db)["resultado"]

    assert resultado["lucro_bruto"] == Decimal("-10.00")
    assert resultado["margem_percentual"] == Decimal("-50.00")


def test_despesa_em_aberto_nao_entra_no_resultado(db, produtos):
    _vender(db, 1, [(1, 10, Decimal("10"))])
    _titulo(db, "999", status="pendente")

    assert _resumo(db)["resultado"]["despesas_operacionais"] == Decimal("0.00")


def test_periodo_sem_vendas_nao_divide_por_zero(db, produtos):
    resultado = _resumo(db)["resultado"]

    assert resultado["margem_percentual"] == Decimal("0")
    assert _resumo(db)["vendas"]["ticket_medio"] == Decimal("0")


# ── Contas a pagar ───────────────────────────────────────────────────────────

def test_conta_atrasada_de_antes_do_periodo_continua_aparecendo(db):
    """Conta vencida no mês passado e não paga não pode sumir quando o mês vira."""
    _titulo(db, "300", status="pendente", dias=-40, descricao="Atrasada")
    _titulo(db, "200", status="pendente", dias=5, descricao="Deste mês")
    _titulo(db, "900", status="pendente", dias=90, descricao="Depois do período")
    _titulo(db, "100", status="pago", dias=2, descricao="Já paga")

    contas = _resumo(db, HOJE - timedelta(days=10), HOJE + timedelta(days=20))["contas_a_pagar"]

    assert contas["total"] == Decimal("500.00")
    assert contas["quantidade"] == 2
    assert contas["vencidas"] == 1
    assert [t.descricao for t in contas["proximas"]] == ["Atrasada", "Deste mês"]


def test_contas_a_pagar_ignoram_receitas(db):
    _titulo(db, "300", status="pendente", tipo="receita")

    assert _resumo(db)["contas_a_pagar"]["quantidade"] == 0


# ── Estoque crítico ──────────────────────────────────────────────────────────

def test_estoque_critico_ignora_inativos_e_traz_o_mais_grave_primeiro(db):
    db.add_all([
        Produto(nome="No limite", sku="A", preco_custo=1, preco_venda=2, saldo_atual=5,
                estoque_minimo=5, unidade_medida="un", ativo=True),
        Produto(nome="Zerado", sku="B", preco_custo=1, preco_venda=2, saldo_atual=0,
                estoque_minimo=10, unidade_medida="un", ativo=True),
        Produto(nome="Folgado", sku="C", preco_custo=1, preco_venda=2, saldo_atual=50,
                estoque_minimo=5, unidade_medida="un", ativo=True),
        Produto(nome="Descontinuado", sku="D", preco_custo=1, preco_venda=2, saldo_atual=0,
                estoque_minimo=5, unidade_medida="un", ativo=False),
    ])
    db.commit()

    estoque = _resumo(db)["estoque_critico"]

    assert estoque["quantidade"] == 2
    assert [p.nome for p in estoque["produtos"]] == ["Zerado", "No limite"]


# ── Uma fonte só: dashboard e IA ─────────────────────────────────────────────

def test_ia_e_dashboard_respondem_o_mesmo_faturamento(db, produtos):
    _vender(db, 1, [(2, 2, Decimal("50"))], desconto=Decimal("10"), taxa=Decimal("2.70"), dias_atras=3)
    _vender(db, 2, [(1, 4, Decimal("10"))], dias_atras=1)

    inicio, fim = HOJE - timedelta(days=7), HOJE
    painel = _resumo(db, inicio, fim)["vendas"]
    ia = skill_registry.execute(
        "consultar_resumo_vendas", db=db, acesso=ADMIN,
        arguments={"data_inicio": inicio.isoformat(), "data_fim": fim.isoformat()},
    )

    assert ia["vendas_concluidas"] == painel["quantidade"]
    assert Decimal(str(ia["faturamento_liquido"])) == painel["faturamento_liquido"]
    assert Decimal(str(ia["ticket_medio"])) == painel["ticket_medio"]
    assert Decimal(str(ia["total_descontos"])) == painel["descontos"]


# ── Categoria de compra de mercadoria ────────────────────────────────────────

def test_categoria_de_receita_nao_pode_ser_compra_de_mercadoria(db):
    with pytest.raises(HTTPException) as erro:
        financeiro_service.create_categoria(db, CategoriaCreate(
            nome="Vendas", tipo="receita", custo_mercadoria=True,
        ))
    assert erro.value.status_code == 400


def test_categoria_que_vira_receita_perde_a_marcacao(db):
    cat = financeiro_service.create_categoria(db, CategoriaCreate(
        nome="Compras", tipo="despesa", custo_mercadoria=True,
    ))

    financeiro_service.update_categoria(db, cat, CategoriaUpdate(tipo="receita"))

    assert cat.custo_mercadoria is False


# ── Endpoint e permissões ────────────────────────────────────────────────────

def _token(cliente_api, db, papel):
    usuario = criar_funcionario(db, f"Usuária {papel.nome}", papel)
    resposta = cliente_api.post("/auth/login", json={
        "identificador": "demo", "email": usuario.email, "senha": SENHA,
    })
    return {"Authorization": f"Bearer {resposta.json()['access_token']}"}


def test_admin_recebe_todas_as_secoes(cliente_api, db, papeis, produtos):
    _vender(db, 1, [(1, 1, Decimal("10"))])

    corpo = cliente_api.get("/dashboard/resumo", headers=_token(cliente_api, db, papeis["Administrador"])).json()

    assert corpo["vendas"]["quantidade"] == 1
    assert corpo["resultado"] is not None
    assert corpo["contas_a_pagar"] is not None
    assert corpo["estoque_critico"] is not None
    assert corpo["ultimas_vendas"][0]["numero_venda"] == 1


def test_vendedor_nao_recebe_lucro_nem_contas_a_pagar(cliente_api, db, papeis, produtos):
    """Sem leitura do financeiro, a seção vem null — antes a tela mostrava R$ 0,00
    como se fosse verdade, porque a listagem respondia 403 em silêncio."""
    _vender(db, 1, [(1, 1, Decimal("10"))])

    resposta = cliente_api.get("/dashboard/resumo", headers=_token(cliente_api, db, papeis["Vendedor"]))
    corpo = resposta.json()

    assert resposta.status_code == 200
    assert corpo["vendas"]["quantidade"] == 1
    assert corpo["resultado"] is None
    assert corpo["contas_a_pagar"] is None


def test_periodo_invertido_e_recusado(cliente_api, db, papeis):
    resposta = cliente_api.get(
        "/dashboard/resumo?data_inicio=2026-05-10&data_fim=2026-05-01",
        headers=_token(cliente_api, db, papeis["Administrador"]),
    )

    assert resposta.status_code == 400
