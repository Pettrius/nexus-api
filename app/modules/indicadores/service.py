"""Indicadores de negócio calculados no banco.

Fonte única dos números do dashboard e das respostas da IA. Antes o dashboard
fazia as contas no navegador sobre as 50 vendas mais recentes (o limite padrão
da listagem) e chutava o custo das mercadorias em 55% do preço quando o produto
não estava entre os 50 carregados: o faturamento do ano aparecia com 14% do
valor real.
"""
from dataclasses import dataclass
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.permissions import Permissao
from app.modules.financeiros.models import CategoriaFinanceira, FinanceiroTitulo
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda
from app.modules.vendas.service import query_vendas

ZERO = Decimal("0")
CENTAVO = Decimal("0.01")


# ── Período ──────────────────────────────────────────────────────────────────

def filtro_data_hora(coluna, inicio: date | None, fim: date | None) -> list:
    """Condições de período sobre uma coluna de data/hora (dia inteiro nas pontas).

    Aceita intervalo aberto de um dos lados; sem nenhum dos dois, não filtra.
    """
    condicoes = []
    if inicio:
        condicoes.append(coluna >= datetime.combine(inicio, time.min))
    if fim:
        condicoes.append(coluna <= datetime.combine(fim, time.max))
    return condicoes


def filtro_data(coluna, inicio: date | None, fim: date | None) -> list:
    """Condições de período sobre uma coluna só de data."""
    condicoes = []
    if inicio:
        condicoes.append(coluna >= inicio)
    if fim:
        condicoes.append(coluna <= fim)
    return condicoes


def _decimal(valor) -> Decimal:
    """SUM volta Decimal no MySQL e float no SQLite: normaliza para centavos."""
    return Decimal(str(valor or 0)).quantize(CENTAVO)


# ── Vendas ───────────────────────────────────────────────────────────────────

@dataclass(frozen=True)
class TotaisVendas:
    quantidade: int = 0
    bruto: Decimal = ZERO          # soma dos itens, antes do desconto
    com_desconto: Decimal = ZERO   # o que o cliente pagou
    taxas: Decimal = ZERO          # retido pelas operadoras de pagamento
    liquido: Decimal = ZERO        # o que entra no caixa: com desconto - taxas

    @property
    def descontos(self) -> Decimal:
        return self.bruto - self.com_desconto

    @property
    def ticket_medio(self) -> Decimal:
        # Líquido por pedido: é o critério que a IA sempre usou.
        return (self.liquido / self.quantidade).quantize(CENTAVO) if self.quantidade else ZERO


def totais_vendas_por_status(db: Session, inicio: date | None, fim: date | None) -> dict[str, TotaisVendas]:
    linhas = db.execute(
        select(
            Venda.status,
            func.count(Venda.id),
            func.sum(Venda.valor_sem_desconto),
            func.sum(Venda.valor_com_desconto),
            func.sum(Venda.valor_taxa_pagamento),
            func.sum(Venda.valor_liquido),
        )
        .where(*filtro_data_hora(Venda.data_venda, inicio, fim))
        .group_by(Venda.status)
    ).all()

    return {
        status: TotaisVendas(
            quantidade=quantidade,
            bruto=_decimal(bruto),
            com_desconto=_decimal(com_desconto),
            taxas=_decimal(taxas),
            liquido=_decimal(liquido),
        )
        for status, quantidade, bruto, com_desconto, taxas, liquido in linhas
    }


def totais_vendas_concluidas(db: Session, inicio: date | None, fim: date | None) -> TotaisVendas:
    return totais_vendas_por_status(db, inicio, fim).get("concluida", TotaisVendas())


def custo_mercadorias_vendidas(db: Session, inicio: date | None, fim: date | None) -> Decimal:
    """CMV das vendas concluídas no período, item a item.

    Usa o custo atual do produto: o item da venda não guarda o custo da época,
    então remarcar o custo de um produto muda o CMV das vendas antigas dele.
    """
    total = db.scalar(
        select(func.sum(ItemVenda.quantidade * Produto.preco_custo))
        .select_from(ItemVenda)
        .join(Venda, Venda.id == ItemVenda.venda_id)
        .join(Produto, Produto.id == ItemVenda.produto_id)
        .where(Venda.status == "concluida", *filtro_data_hora(Venda.data_venda, inicio, fim))
    )
    return _decimal(total)


# ── Financeiro ───────────────────────────────────────────────────────────────

def despesas_operacionais_pagas(db: Session, inicio: date | None, fim: date | None) -> Decimal:
    """Despesas pagas no período, fora as compras de mercadoria para revenda.

    Compra de mercadoria não entra aqui porque o custo do que foi vendido já
    está no CMV — somar as duas coisas debitaria a mesma mercadoria duas vezes.
    """
    categorias_de_compra = select(CategoriaFinanceira.id).where(CategoriaFinanceira.custo_mercadoria.is_(True))
    total = db.scalar(
        select(func.sum(FinanceiroTitulo.valor)).where(
            FinanceiroTitulo.tipo == "despesa",
            FinanceiroTitulo.status == "pago",
            *filtro_data(FinanceiroTitulo.data_pagamento, inicio, fim),
            or_(
                FinanceiroTitulo.categoria_id.is_(None),
                FinanceiroTitulo.categoria_id.not_in(categorias_de_compra),
            ),
        )
    )
    return _decimal(total)


@dataclass(frozen=True)
class ContasAPagar:
    total: Decimal
    quantidade: int
    vencidas: int


def _filtros_contas_a_pagar(ate: date | None) -> list:
    """Despesa em aberto com vencimento até o fim do período — inclusive a que
    venceu antes dele: conta atrasada não pode sumir do painel quando o mês vira."""
    filtros = [FinanceiroTitulo.tipo == "despesa", FinanceiroTitulo.status == "pendente"]
    if ate:
        filtros.append(FinanceiroTitulo.data_vencimento <= ate)
    return filtros


def contas_a_pagar(db: Session, ate: date | None) -> ContasAPagar:
    filtros = _filtros_contas_a_pagar(ate)
    total, quantidade = db.execute(
        select(func.sum(FinanceiroTitulo.valor), func.count(FinanceiroTitulo.id)).where(*filtros)
    ).one()
    vencidas = db.scalar(
        select(func.count(FinanceiroTitulo.id)).where(*filtros, FinanceiroTitulo.data_vencimento < date.today())
    )
    return ContasAPagar(total=_decimal(total), quantidade=quantidade or 0, vencidas=vencidas or 0)


def proximas_contas_a_pagar(db: Session, ate: date | None, limite: int = 5) -> list[FinanceiroTitulo]:
    """As mais urgentes primeiro: a atrasada há mais tempo abre a lista."""
    return list(db.scalars(
        select(FinanceiroTitulo)
        .where(*_filtros_contas_a_pagar(ate))
        .order_by(FinanceiroTitulo.data_vencimento.asc(), FinanceiroTitulo.id.asc())
        .limit(limite)
    ).all())


# ── Estoque ──────────────────────────────────────────────────────────────────

def estoque_critico(db: Session, limite: int = 10) -> tuple[int, list[Produto]]:
    """Produtos ativos no mínimo ou abaixo, do mais distante do mínimo ao mais próximo."""
    filtros = [Produto.ativo.is_(True), Produto.saldo_atual <= Produto.estoque_minimo]
    quantidade = db.scalar(select(func.count(Produto.id)).where(*filtros)) or 0
    produtos = list(db.scalars(
        select(Produto)
        .where(*filtros)
        .order_by((Produto.saldo_atual - Produto.estoque_minimo).asc(), Produto.nome.asc())
        .limit(limite)
    ).all())
    return quantidade, produtos


# ── Resumo do dashboard ──────────────────────────────────────────────────────

def montar_resumo(
    db: Session,
    acesso: AcessoUsuario,
    inicio: date | None,
    fim: date | None,
    status_venda: str | None = None,
) -> dict:
    """Tudo o que o dashboard mostra, em uma chamada.

    Cada seção só é calculada para quem tem permissão de ver aquele assunto; as
    outras vêm como None. Antes a tela chamava as listagens de cada módulo e,
    sem permissão, recebia 403 em silêncio — e mostrava R$ 0,00 como se fosse
    verdade.
    """
    vendas = totais_vendas_concluidas(db, inicio, fim)
    ultimas = list(db.scalars(
        query_vendas(status=status_venda, data_inicio=inicio, data_fim=fim).limit(5)
    ).all())

    resumo: dict = {
        "periodo": {"inicio": inicio, "fim": fim},
        "vendas": {
            "quantidade": vendas.quantidade,
            "faturamento_bruto": vendas.bruto,
            "descontos": vendas.descontos,
            "taxas": vendas.taxas,
            "faturamento_liquido": vendas.liquido,
            "ticket_medio": vendas.ticket_medio,
        },
        "ultimas_vendas": ultimas,
        "resultado": None,
        "contas_a_pagar": None,
        "estoque_critico": None,
    }

    if acesso.pode(Permissao.FINANCEIRO_LER):
        cmv = custo_mercadorias_vendidas(db, inicio, fim)
        despesas = despesas_operacionais_pagas(db, inicio, fim)
        lucro_bruto = vendas.liquido - cmv
        lucro_liquido = lucro_bruto - despesas
        margem = (lucro_liquido / vendas.liquido * 100).quantize(CENTAVO) if vendas.liquido else ZERO

        resumo["resultado"] = {
            "custo_mercadorias": cmv,
            # Sem Math.max(0, …): prejuízo aparece como prejuízo.
            "lucro_bruto": lucro_bruto,
            "despesas_operacionais": despesas,
            "lucro_liquido": lucro_liquido,
            "margem_percentual": margem,
        }

        contas = contas_a_pagar(db, fim)
        resumo["contas_a_pagar"] = {
            "total": contas.total,
            "quantidade": contas.quantidade,
            "vencidas": contas.vencidas,
            "proximas": proximas_contas_a_pagar(db, fim),
        }

    if acesso.pode(Permissao.PRODUTOS_LER):
        quantidade, produtos = estoque_critico(db)
        resumo["estoque_critico"] = {"quantidade": quantidade, "produtos": produtos}

    return resumo
