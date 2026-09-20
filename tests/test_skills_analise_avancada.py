"""Skills de carteira, evolução, equipe, fluxo de caixa e formas de pagamento."""
from datetime import date, datetime, timedelta
from decimal import Decimal

import pytest

from app.core.authz import AcessoUsuario
from app.core.permissions import PERMISSOES_VENDEDOR, Permissao
from app.modules.ai.skills import skill_registry
from app.modules.financeiros.models import FinanceiroTitulo, FormaPagamento
from app.modules.pessoas.models import Pessoa
from app.modules.vendas.models import Venda, VendaPagamento

ADMIN = AcessoUsuario(
    usuario_ativo=True, role_id=1, role_nome="Administrador", is_admin=True, permissoes=frozenset()
)


def executar(nome, db, **args):
    return skill_registry.execute(nome, db=db, arguments=args, acesso=ADMIN)


@pytest.fixture
def carteira(db):
    """Dois clientes com volumes diferentes, um vendedor e um cliente que sumiu."""
    db.add_all([
        Pessoa(id=1, nome="Padaria Central", is_cliente=True, ativo=True),
        Pessoa(id=2, nome="Bar do Zé", is_cliente=True, ativo=True),
        Pessoa(id=3, nome="Cliente Sumido", is_cliente=True, ativo=True),
        Pessoa(id=9, nome="Maria Vendedora", is_funcionario=True, ativo=True),
    ])
    db.flush()

    def vender(venda_id, cliente_id, valor, dias_atras, vendedor_id=None, desconto=Decimal("0")):
        db.add(Venda(
            id=venda_id, numero_venda=venda_id, status="concluida",
            cliente_id=cliente_id, vendedor_id=vendedor_id,
            valor_sem_desconto=Decimal(valor), percentual_desconto=desconto,
            valor_com_desconto=Decimal(valor), valor_liquido=Decimal(valor),
            data_venda=datetime.now() - timedelta(days=dias_atras),
        ))

    vender(1, 1, 800, dias_atras=1, vendedor_id=9)
    vender(2, 1, 200, dias_atras=3, vendedor_id=9, desconto=Decimal("10"))
    vender(3, 2, 100, dias_atras=2)
    vender(4, None, 50, dias_atras=2)          # consumidor final
    vender(5, 3, 500, dias_atras=200)          # cliente que parou de comprar
    db.commit()


# ── Carteira de clientes ─────────────────────────────────────────────────────

def test_ranking_de_clientes_e_ticket_medio(db, carteira):
    r = executar("analisar_clientes", db, periodo="ultimos_7_dias")

    melhores = r["melhores_clientes"]
    assert melhores[0]["cliente_nome"] == "Padaria Central"
    assert melhores[0]["receita"] == 1000.0
    assert melhores[0]["compras"] == 2
    assert melhores[0]["ticket_medio"] == 500.0


def test_curva_abc_e_venda_sem_cliente(db, carteira):
    r = executar("analisar_clientes", db, periodo="ultimos_7_dias")

    classes = {c["cliente_nome"]: c["classe_abc"] for c in r["melhores_clientes"]}
    # Padaria sozinha responde por 90,9% da receita identificada: é o grupo A.
    # O Bar entra em B, já que o acumulado antes dele ainda não chegou a 95%.
    assert classes["Padaria Central"] == "A"
    assert classes["Bar do Zé"] == "B"
    # A venda ao consumidor final entra no total, mas não na carteira
    assert r["receita_sem_cliente_identificado"] == 50.0
    assert r["clientes_ativos_no_periodo"] == 2


def test_clientes_inativos(db, carteira):
    r = executar("analisar_clientes", db, periodo="ultimos_7_dias", dias_inatividade=60)
    inativos = {c["cliente_nome"]: c["dias_sem_comprar"] for c in r["clientes_inativos"]}
    assert "Cliente Sumido" in inativos
    assert inativos["Cliente Sumido"] >= 199
    assert "Padaria Central" not in inativos


# ── Evolução temporal ────────────────────────────────────────────────────────

def test_evolucao_agrupa_por_dia_e_indica_o_melhor(db, carteira):
    r = executar("analisar_evolucao_vendas", db, periodo="ultimos_7_dias", agrupar_por="dia")

    assert r["faturamento_total"] == 1150.0  # 800 + 200 + 100 + 50
    assert r["melhor_periodo"]["faturamento"] == 800.0
    assert len(r["serie"]) == 3  # três dias distintos com venda


def test_evolucao_agrupa_por_mes(db, carteira):
    r = executar("analisar_evolucao_vendas", db, periodo="ultimos_90_dias", agrupar_por="mes")
    assert r["agrupado_por"] == "mes"
    assert all("/" in b["periodo"] for b in r["serie"])


def test_evolucao_sem_vendas(db):
    r = executar("analisar_evolucao_vendas", db, periodo="ultimos_7_dias")
    assert r["serie"] == [] and "Nenhuma venda" in r["mensagem"]


# ── Equipe ───────────────────────────────────────────────────────────────────

def test_desempenho_de_vendedores(db, carteira):
    r = executar("analisar_desempenho_vendedores", db, periodo="ultimos_7_dias")

    maria = r["vendedores"][0]
    assert maria["vendedor_nome"] == "Maria Vendedora"
    assert maria["vendas"] == 2 and maria["faturamento"] == 1000.0
    assert maria["desconto_medio_percentual"] == 5.0  # média entre 0% e 10%
    # Vendas sem vendedor não se misturam ao ranking
    assert r["vendas_sem_vendedor_informado"]["vendas"] == 2


# ── Permissão cruzada ────────────────────────────────────────────────────────

def test_skill_que_cruza_modulos_exige_as_duas_permissoes():
    exigidas = skill_registry.skills["analisar_clientes"].permissoes_exigidas()
    assert set(exigidas) == {Permissao.VENDAS_LER, Permissao.PESSOAS_LER}


def test_vendedor_tem_acesso_as_analises_de_carteira(db):
    vendedor = AcessoUsuario(
        usuario_ativo=True, role_id=2, role_nome="Vendedor", is_admin=False,
        permissoes=frozenset(p.value for p in PERMISSOES_VENDEDOR),
    )
    nomes = {t["function"]["name"] for t in skill_registry.get_ollama_tools_payload(vendedor)}
    assert "analisar_clientes" in nomes          # tem vendas:ler e pessoas:ler
    assert "projetar_fluxo_de_caixa" not in nomes  # não tem financeiro:ler


def test_skill_financeira_bloqueada_para_vendedor(db):
    vendedor = AcessoUsuario(
        usuario_ativo=True, role_id=2, role_nome="Vendedor", is_admin=False,
        permissoes=frozenset(p.value for p in PERMISSOES_VENDEDOR),
    )
    r = skill_registry.execute("analisar_formas_de_pagamento", db=db, arguments={}, acesso=vendedor)
    assert "erro" in r and "não inclui" in r["erro"]


# ── Fluxo de caixa ───────────────────────────────────────────────────────────

@pytest.fixture
def titulos(db):
    hoje = date.today()
    db.add_all([
        # A receber nesta semana e na próxima
        FinanceiroTitulo(tipo="receita", valor=Decimal("1000"), data_vencimento=hoje + timedelta(days=2), status="pendente"),
        FinanceiroTitulo(tipo="receita", valor=Decimal("500"), data_vencimento=hoje + timedelta(days=9), status="pendente"),
        # A pagar na próxima semana (estoura o caixa)
        FinanceiroTitulo(tipo="despesa", valor=Decimal("2000"), data_vencimento=hoje + timedelta(days=8), status="pendente"),
        # Vencidos em faixas diferentes
        FinanceiroTitulo(tipo="receita", valor=Decimal("300"), data_vencimento=hoje - timedelta(days=10), status="pendente"),
        FinanceiroTitulo(tipo="despesa", valor=Decimal("150"), data_vencimento=hoje - timedelta(days=45), status="pendente"),
        FinanceiroTitulo(tipo="receita", valor=Decimal("900"), data_vencimento=hoje - timedelta(days=120), status="pendente"),
        # Pago e cancelado ficam de fora
        FinanceiroTitulo(tipo="receita", valor=Decimal("999"), data_vencimento=hoje + timedelta(days=3), status="pago"),
        FinanceiroTitulo(tipo="despesa", valor=Decimal("999"), data_vencimento=hoje + timedelta(days=3), status="cancelado"),
    ])
    db.commit()


def test_projecao_semanal_de_caixa(db, titulos):
    r = executar("projetar_fluxo_de_caixa", db, semanas=4)

    assert len(r["projecao_semanal"]) == 4
    primeira, segunda = r["projecao_semanal"][0], r["projecao_semanal"][1]
    assert primeira["a_receber"] == 1000.0   # o título pago não entra
    assert segunda["a_pagar"] == 2000.0
    assert segunda["saldo_acumulado"] == -500.0  # 1000 + 500 - 2000
    assert r["primeira_semana_com_saldo_negativo"] == segunda["semana"]


def test_aging_separa_faixas_de_atraso(db, titulos):
    r = executar("projetar_fluxo_de_caixa", db)
    faixas = {f["faixa"]: f for f in r["aging_de_vencidos"]}

    assert faixas["1 a 30 dias"]["a_receber"] == 300.0
    assert faixas["31 a 60 dias"]["a_pagar"] == 150.0
    assert faixas["mais de 90 dias"]["a_receber"] == 900.0
    assert faixas["61 a 90 dias"]["quantidade"] == 0


# ── Formas de pagamento ──────────────────────────────────────────────────────

def test_custo_das_formas_de_pagamento(db):
    db.add_all([
        FormaPagamento(id=1, nome="PIX", taxa_percentual=0, taxa_fixa=0, dias_recebimento=0),
        FormaPagamento(id=2, nome="Crédito 3x", taxa_percentual=Decimal("5"), taxa_fixa=0,
                       dias_recebimento=30, numero_parcelas=3, intervalo_dias=30),
    ])
    db.add(Venda(id=1, numero_venda=1, status="concluida", valor_sem_desconto=Decimal("1000"),
                 valor_com_desconto=Decimal("1000"), valor_liquido=Decimal("950"),
                 data_venda=datetime.now()))
    db.add_all([
        VendaPagamento(venda_id=1, forma_pagamento_id=1, valor=Decimal("200"),
                       valor_taxa=Decimal("0"), valor_liquido=Decimal("200")),
        VendaPagamento(venda_id=1, forma_pagamento_id=2, valor=Decimal("800"),
                       valor_taxa=Decimal("40"), valor_liquido=Decimal("760")),
    ])
    db.commit()

    r = executar("analisar_formas_de_pagamento", db, periodo="ultimos_7_dias")

    assert r["total_movimentado"] == 1000.0
    assert r["total_perdido_em_taxas"] == 40.0
    assert r["taxa_media_percentual"] == 4.0
    assert r["forma_com_maior_custo"] == "Crédito 3x"

    credito = next(f for f in r["formas"] if f["forma"] == "Crédito 3x")
    assert credito["participacao_percentual"] == 80.0
    assert credito["taxa_efetiva_percentual"] == 5.0
    assert credito["valor_liquido"] == 760.0
    assert credito["prazo_recebimento"] == "3x a partir de D+30"
