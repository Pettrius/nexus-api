"""Skills de análise: recorte de período, lucratividade, comparação e projeção de estoque."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.authz import AcessoUsuario
from app.modules.ai.skills import skill_registry
from app.modules.ai.skills.periodo import resolver_periodo, variacao
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda

ADMIN = AcessoUsuario(
    usuario_ativo=True, role_id=1, role_nome="Administrador", is_admin=True, permissoes=frozenset()
)


def executar(nome, db, **args):
    return skill_registry.execute(nome, db=db, arguments=args, acesso=ADMIN)


@pytest.fixture
def vendas(db):
    """Dois produtos e vendas em datas distintas, para exercitar o recorte.

    Caneta: custo 4, venda 10 (margem 60%)   | Caderno: custo 9, venda 10 (margem 10%)
    """
    db.add_all([
        Produto(id=1, nome="Caneta", sku="CAN", preco_custo=Decimal("4"), preco_venda=Decimal("10"),
                saldo_atual=Decimal("30"), estoque_minimo=Decimal("5"), unidade_medida="un", ativo=True),
        Produto(id=2, nome="Caderno", sku="CAD", preco_custo=Decimal("9"), preco_venda=Decimal("10"),
                saldo_atual=Decimal("100"), estoque_minimo=Decimal("5"), unidade_medida="un", ativo=True),
        Produto(id=3, nome="Encalhado", sku="ENC", preco_custo=Decimal("50"), preco_venda=Decimal("80"),
                saldo_atual=Decimal("10"), estoque_minimo=Decimal("2"), unidade_medida="un", ativo=True),
    ])
    db.flush()

    def vender(venda_id, produto_id, quantidade, dias_atras, desconto=Decimal("0")):
        bruto = Decimal(quantidade) * Decimal("10")
        liquido = bruto * (1 - desconto / 100)
        db.add(Venda(
            id=venda_id, numero_venda=venda_id, status="concluida",
            valor_sem_desconto=bruto, percentual_desconto=desconto,
            valor_com_desconto=liquido, valor_liquido=liquido,
            data_venda=datetime.now() - timedelta(days=dias_atras),
        ))
        db.add(ItemVenda(venda_id=venda_id, produto_id=produto_id, quantidade=Decimal(quantidade),
                         preco_unitario=Decimal("10"), subtotal=bruto))

    # Período recente (últimos 7 dias): 10 canetas + 20 cadernos
    vender(1, 1, 10, dias_atras=2)
    vender(2, 2, 20, dias_atras=3)
    # Período anterior (entre 8 e 14 dias atrás): 5 canetas
    vender(3, 1, 5, dias_atras=10)
    db.commit()


# ── Período ──────────────────────────────────────────────────────────────────

def test_atalhos_de_periodo():
    hoje = date.today()
    assert resolver_periodo("hoje").inicio == hoje
    assert resolver_periodo("ultimos_7_dias").dias == 7
    assert resolver_periodo("mes_atual").inicio == hoje.replace(day=1)
    assert resolver_periodo("tudo").inicio is None


def test_intervalo_explicito_tem_precedencia():
    p = resolver_periodo("mes_atual", "2026-08-01", "2026-08-31")
    assert (p.inicio, p.fim) == (date(2026, 8, 1), date(2026, 8, 31))
    assert p.dias == 31


def test_periodo_anterior_tem_o_mesmo_tamanho():
    anterior = resolver_periodo(None, "2026-08-10", "2026-08-19").anterior()
    assert (anterior.inicio, anterior.fim) == (date(2026, 7, 31), date(2026, 8, 9))
    assert anterior.dias == 10


@pytest.mark.parametrize("args", [
    {"periodo": "semana_retrasada"},
    {"data_inicio": "10/08/2026"},
    {"data_inicio": "2026-08-20", "data_fim": "2026-08-01"},
])
def test_periodo_invalido_explica_o_erro(args):
    with pytest.raises(ValueError):
        resolver_periodo(**args)


def test_skill_devolve_erro_legivel_em_vez_de_quebrar(db):
    r = executar("consultar_resumo_vendas", db, periodo="semana_retrasada")
    assert "erro" in r and "não reconhecido" in r["erro"]


# ── Recorte que antes não existia ────────────────────────────────────────────

def test_ranking_respeita_o_periodo(db, vendas):
    """Antes o ranking ignorava o período e devolvia o histórico inteiro."""
    recente = executar("ranking_produtos_mais_vendidos", db, periodo="ultimos_7_dias")
    por_nome = {p["produto_nome"]: p["quantidade_vendida"] for p in recente["ranking"]}
    assert por_nome == {"Caderno": 20.0, "Caneta": 10.0}

    tudo = executar("ranking_produtos_mais_vendidos", db, periodo="tudo")
    assert {p["produto_nome"]: p["quantidade_vendida"] for p in tudo["ranking"]}["Caneta"] == 15.0


def test_ranking_por_faturamento(db, vendas):
    r = executar("ranking_produtos_mais_vendidos", db, periodo="ultimos_7_dias", ordenar_por="faturamento")
    assert r["ranking"][0]["produto_nome"] == "Caderno"
    assert r["ordenado_por"] == "faturamento"


def test_resumo_de_vendas_traz_comparacao(db, vendas):
    r = executar("consultar_resumo_vendas", db, periodo="ultimos_7_dias")
    assert r["vendas_concluidas"] == 2
    assert r["faturamento_liquido"] == 300.0  # 100 + 200
    assert r["ticket_medio"] == 150.0
    assert "comparacao_com_periodo_anterior" in r


# ── Lucratividade ────────────────────────────────────────────────────────────

def test_lucratividade_separa_receita_custo_e_margem(db, vendas):
    r = executar("analisar_lucratividade", db, periodo="ultimos_7_dias")

    # Receita 300 (10x10 + 20x10) e custo 220 (10x4 + 20x9)
    assert r["receita_total"] == 300.0
    assert r["custo_total"] == 220.0
    assert r["lucro_bruto_total"] == 80.0
    assert r["margem_percentual_total"] == pytest.approx(26.67, abs=0.01)

    caneta = next(p for p in r["produtos_mais_lucrativos"] if p["produto_nome"] == "Caneta")
    assert caneta["lucro_bruto"] == 60.0 and caneta["margem_percentual"] == 60.0


def test_lucratividade_aponta_quem_vende_muito_com_margem_baixa(db, vendas):
    r = executar("analisar_lucratividade", db, periodo="ultimos_7_dias")
    baixa = [p["produto_nome"] for p in r["produtos_com_margem_baixa"]]
    # Caderno fatura o dobro da caneta, mas só 10% de margem
    assert baixa == ["Caderno"]


def test_lucratividade_desconta_o_desconto_da_venda(db):
    db.add(Produto(id=1, nome="Item", sku="I", preco_custo=Decimal("5"), preco_venda=Decimal("10"),
                   saldo_atual=Decimal("50"), estoque_minimo=Decimal("1"), unidade_medida="un", ativo=True))
    db.add(Venda(id=1, numero_venda=1, status="concluida", valor_sem_desconto=Decimal("100"),
                 percentual_desconto=Decimal("20"), valor_com_desconto=Decimal("80"),
                 valor_liquido=Decimal("80"), data_venda=datetime.now()))
    db.add(ItemVenda(venda_id=1, produto_id=1, quantidade=Decimal("10"),
                     preco_unitario=Decimal("10"), subtotal=Decimal("100")))
    db.commit()

    r = executar("analisar_lucratividade", db, periodo="ultimos_7_dias")
    assert r["receita_total"] == 80.0  # e não os 100 do subtotal
    assert r["lucro_bruto_total"] == 30.0


def test_lucratividade_sem_vendas_no_periodo(db, vendas):
    r = executar("analisar_lucratividade", db, data_inicio="2020-01-01", data_fim="2020-01-31")
    assert r["produtos"] == [] and "Nenhuma venda" in r["mensagem"]


# ── Comparação entre períodos ────────────────────────────────────────────────

def test_comparar_periodos_calcula_a_variacao(db, vendas):
    r = executar("comparar_periodos", db, periodo="ultimos_7_dias")

    assert r["periodo_atual"]["faturamento"] == 300.0
    assert r["periodo_comparado"]["faturamento"] == 50.0  # 5 canetas
    assert r["variacoes"]["faturamento"]["variacao_percentual"] == 500.0
    assert "alta" in r["variacoes"]["faturamento"]["resumo"]


def test_comparar_periodos_recusa_historico_completo(db, vendas):
    assert "erro" in executar("comparar_periodos", db, periodo="tudo")


def test_variacao_sem_base_de_comparacao():
    assert variacao(100, 0)["variacao_percentual"] is None


# ── Projeção de estoque ──────────────────────────────────────────────────────

def test_projecao_calcula_cobertura_e_ruptura(db, vendas):
    r = executar("projetar_estoque", db, periodo="ultimos_7_dias", dias_alerta=30)

    caneta = next(p for p in r["produtos_em_risco_de_ruptura"] if p["produto_nome"] == "Caneta")
    # 10 unidades em 7 dias ≈ 1,43/dia; saldo 30 → ~21 dias de cobertura
    assert caneta["media_saida_diaria"] == pytest.approx(1.43, abs=0.01)
    assert caneta["dias_de_cobertura"] == pytest.approx(21.0, abs=0.5)
    assert "data_prevista_ruptura" in caneta


def test_projecao_ordena_pelo_mais_urgente(db, vendas):
    r = executar("projetar_estoque", db, periodo="ultimos_7_dias", dias_alerta=40)
    nomes = [p["produto_nome"] for p in r["produtos_em_risco_de_ruptura"]]
    # Caneta: 30 de saldo / 1,43 por dia = 21 dias. Caderno: 100 / 2,86 = 35 dias.
    # O caderno vende mais, mas quem acaba primeiro é a caneta.
    assert nomes == ["Caneta", "Caderno"]


def test_projecao_identifica_encalhados(db, vendas):
    r = executar("projetar_estoque", db, periodo="ultimos_7_dias")
    encalhados = {p["produto_nome"]: p["capital_parado"] for p in r["produtos_encalhados"]}
    assert encalhados == {"Encalhado": 500.0}  # 10 unidades x R$ 50 de custo


def test_projecao_soma_capital_em_estoque(db, vendas):
    r = executar("projetar_estoque", db, periodo="ultimos_7_dias")
    # 30x4 + 100x9 + 10x50 = 120 + 900 + 500
    assert r["capital_total_em_estoque"] == 1520.0
