"""Skills de análise: lucratividade e comparação entre períodos.

Diferente das skills de consulta, estas respondem "quanto sobra" e "melhorou ou
piorou". Toda conta é feita em SQL: entregar linhas para o modelo somar produz
respostas erradas com aparência de certeza.
"""
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo, variacao
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda

# Abaixo disso o produto é sinalizado como margem baixa para a IA comentar.
MARGEM_BAIXA_PCT = 15.0


def _margem(receita: float, custo: float) -> float:
    return round((receita - custo) / receita * 100, 2) if receita else 0.0


@skill(
    name="analisar_lucratividade",
    permissao=Permissao.VENDAS_LER,
    description=(
        "Analisa o LUCRO (e não apenas o faturamento) das vendas de um período: receita, custo, "
        "lucro bruto e margem %, no total e por produto. Identifica os produtos que mais geram lucro "
        "e os que vendem muito com margem baixa. Use quando perguntarem sobre lucro, margem, "
        "rentabilidade ou quais produtos compensam mais."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo(),
            "limite": {
                "type": "integer",
                "description": "Quantos produtos detalhar no ranking (padrão: 10, máximo: 30).",
            },
        },
    },
)
def analisar_lucratividade(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    limite: int = 10,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    limite_ajustado = min(max(limite or 10, 1), 30)

    # A receita do item é reduzida pelo desconto da venda, para a margem não
    # ficar inflada quando o desconto foi dado no total do pedido.
    fator_desconto = 1 - (Venda.percentual_desconto / 100)
    receita = func.sum(ItemVenda.subtotal * fator_desconto)
    custo = func.sum(ItemVenda.quantidade * Produto.preco_custo)

    linhas = db.execute(
        select(
            Produto.id, Produto.nome, Produto.sku,
            func.sum(ItemVenda.quantidade).label("qtd"),
            receita.label("receita"),
            custo.label("custo"),
        )
        .join(ItemVenda, ItemVenda.produto_id == Produto.id)
        .join(Venda, Venda.id == ItemVenda.venda_id)
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(Produto.id, Produto.nome, Produto.sku)
        .order_by((receita - custo).desc())
    ).all()

    if not linhas:
        return {
            "periodo_analisado": janela.rotulo,
            "mensagem": "Nenhuma venda concluída neste período.",
            "produtos": [],
        }

    produtos = []
    receita_total = custo_total = 0.0
    for produto_id, nome, sku, qtd, rec, cus in linhas:
        rec, cus = float(rec or 0), float(cus or 0)
        receita_total += rec
        custo_total += cus
        produtos.append({
            "produto_id": produto_id,
            "produto_nome": nome,
            "sku": sku,
            "quantidade_vendida": float(qtd or 0),
            "receita": round(rec, 2),
            "custo": round(cus, 2),
            "lucro_bruto": round(rec - cus, 2),
            "margem_percentual": _margem(rec, cus),
        })

    margem_baixa = [
        p for p in produtos
        if p["margem_percentual"] < MARGEM_BAIXA_PCT and p["receita"] > 0
    ]

    return {
        "periodo_analisado": janela.rotulo,
        "receita_total": round(receita_total, 2),
        "custo_total": round(custo_total, 2),
        "lucro_bruto_total": round(receita_total - custo_total, 2),
        "margem_percentual_total": _margem(receita_total, custo_total),
        "produtos_mais_lucrativos": produtos[:limite_ajustado],
        "produtos_com_margem_baixa": sorted(margem_baixa, key=lambda p: -p["receita"])[:limite_ajustado],
        "observacao": (
            "O custo usa o preço de custo atual do produto — o sistema não guarda o custo "
            "histórico de cada venda. Se o custo mudou no período, a margem é aproximada."
        ),
    }


@skill(
    name="comparar_periodos",
    permissao=Permissao.VENDAS_LER,
    description=(
        "Compara o desempenho de vendas entre dois períodos, mostrando a variação percentual de "
        "faturamento, lucro, número de vendas, ticket médio e itens vendidos. Use quando perguntarem "
        "se melhorou ou piorou, ou para comparar meses, semanas ou intervalos específicos."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo("Período principal da análise."),
            "comparar_com_periodo": {
                "type": "string",
                "enum": ["hoje", "ontem", "ultimos_7_dias", "ultimos_30_dias", "ultimos_90_dias",
                         "mes_atual", "mes_passado", "ano_atual"],
                "description": "Período de comparação. Se omitido, usa o intervalo imediatamente anterior de mesmo tamanho.",
            },
            "comparar_data_inicio": {
                "type": "string",
                "description": "Início do período de comparação (AAAA-MM-DD).",
            },
            "comparar_data_fim": {
                "type": "string",
                "description": "Fim do período de comparação (AAAA-MM-DD).",
            },
        },
    },
)
def comparar_periodos(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    comparar_com_periodo: str | None = None,
    comparar_data_inicio: str | None = None,
    comparar_data_fim: str | None = None,
) -> dict:
    try:
        atual = resolver_periodo(periodo, data_inicio, data_fim)
        if comparar_com_periodo or comparar_data_inicio or comparar_data_fim:
            base = resolver_periodo(comparar_com_periodo, comparar_data_inicio, comparar_data_fim)
        else:
            base = atual.anterior()
    except ValueError as erro:
        return {"erro": str(erro)}

    if base.inicio is None:
        return {"erro": "Não é possível comparar com 'tudo'. Informe dois períodos delimitados."}

    def _metricas(janela) -> dict:
        receita = func.sum(ItemVenda.subtotal * (1 - Venda.percentual_desconto / 100))
        custo = func.sum(ItemVenda.quantidade * Produto.preco_custo)
        linha = db.execute(
            select(
                func.count(func.distinct(Venda.id)),
                func.coalesce(func.sum(ItemVenda.quantidade), 0),
                func.coalesce(receita, 0),
                func.coalesce(custo, 0),
            )
            .select_from(Venda)
            .join(ItemVenda, ItemVenda.venda_id == Venda.id)
            .join(Produto, Produto.id == ItemVenda.produto_id)
            .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        ).first()

        vendas, itens, rec, cus = linha
        rec, cus = float(rec or 0), float(cus or 0)
        return {
            "periodo": janela.rotulo,
            "vendas_concluidas": vendas or 0,
            "itens_vendidos": float(itens or 0),
            "faturamento": round(rec, 2),
            "lucro_bruto": round(rec - cus, 2),
            "margem_percentual": _margem(rec, cus),
            "ticket_medio": round(rec / vendas, 2) if vendas else 0.0,
        }

    dados_atual = _metricas(atual)
    dados_base = _metricas(base)

    comparacao = {
        campo: variacao(dados_atual[campo], dados_base[campo])
        for campo in ("faturamento", "lucro_bruto", "vendas_concluidas", "ticket_medio", "itens_vendidos")
    }

    return {
        "periodo_atual": dados_atual,
        "periodo_comparado": dados_base,
        "variacoes": comparacao,
    }
