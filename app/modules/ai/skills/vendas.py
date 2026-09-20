"""Skills do Agente de IA para análise de Vendas, Pedidos e Faturamento."""
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo, variacao
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda


def _totais_vendas(db: Session, periodo) -> dict:
    """Totais por status, agregados no banco.

    A soma é feita em SQL de propósito: a versão anterior carregava todas as
    vendas do período na memória para somar em Python.
    """
    linhas = db.execute(
        select(
            Venda.status,
            func.count(Venda.id),
            func.coalesce(func.sum(Venda.valor_sem_desconto), 0),
            func.coalesce(func.sum(Venda.valor_liquido), 0),
        )
        .where(*periodo.filtros(Venda.data_venda))
        .group_by(Venda.status)
    ).all()

    por_status = {
        status: {"quantidade": qtd, "bruto": Decimal(str(bruto)), "liquido": Decimal(str(liquido))}
        for status, qtd, bruto, liquido in linhas
    }
    vazio = {"quantidade": 0, "bruto": Decimal("0"), "liquido": Decimal("0")}
    concluidas = por_status.get("concluida", vazio)

    return {
        "total_pedidos": sum(v["quantidade"] for v in por_status.values()),
        "vendas_concluidas": concluidas["quantidade"],
        "vendas_canceladas": por_status.get("cancelada", vazio)["quantidade"],
        "orcamentos_em_negociacao": por_status.get("prospecto", vazio)["quantidade"],
        "faturamento_bruto": float(concluidas["bruto"]),
        "faturamento_liquido": float(concluidas["liquido"]),
        "total_descontos_taxas": float(concluidas["bruto"] - concluidas["liquido"]),
        "ticket_medio": float(concluidas["liquido"] / concluidas["quantidade"]) if concluidas["quantidade"] else 0.0,
    }


@skill(
    name="consultar_resumo_vendas",
    permissao=Permissao.VENDAS_LER,
    description=(
        "Indicadores de vendas de um período: faturamento bruto e líquido, descontos e taxas, "
        "volume de pedidos e ticket médio. Já traz a comparação com o período anterior de mesmo tamanho."
    ),
    parameters={
        "type": "object",
        "properties": parametros_periodo("Use 'tudo' para o histórico completo."),
    },
)
def consultar_resumo_vendas(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    atual = _totais_vendas(db, janela)
    resultado = {"periodo_analisado": janela.rotulo, **atual}

    anterior = janela.anterior()
    if anterior.inicio is not None:
        base = _totais_vendas(db, anterior)
        resultado["comparacao_com_periodo_anterior"] = {
            "periodo_anterior": anterior.rotulo,
            "faturamento_liquido": variacao(atual["faturamento_liquido"], base["faturamento_liquido"]),
            "vendas_concluidas": variacao(atual["vendas_concluidas"], base["vendas_concluidas"]),
            "ticket_medio": variacao(atual["ticket_medio"], base["ticket_medio"]),
        }
    return resultado


@skill(
    name="ranking_produtos_mais_vendidos",
    permissao=Permissao.VENDAS_LER,
    description=(
        "Ranking dos produtos mais vendidos em um período, por quantidade ou por faturamento. "
        "Considera apenas vendas concluídas e mostra o saldo de estoque de cada campeão."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo("Use 'tudo' para o ranking histórico."),
            "ordenar_por": {
                "type": "string",
                "enum": ["quantidade", "faturamento"],
                "description": "Critério do ranking (padrão: quantidade).",
            },
            "limite": {
                "type": "integer",
                "description": "Quantidade de produtos no ranking (padrão: 5, máximo: 20)",
            },
        },
    },
)
def ranking_produtos_mais_vendidos(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    ordenar_por: str = "quantidade",
    limite: int = 5,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    limite_ajustado = min(max(limite or 5, 1), 20)
    qtd_total = func.sum(ItemVenda.quantidade).label("qtd_total")
    valor_total = func.sum(ItemVenda.subtotal).label("valor_total")
    ordem = valor_total if ordenar_por == "faturamento" else qtd_total

    rows = db.execute(
        select(
            Produto.id, Produto.nome, Produto.sku,
            Produto.saldo_atual, Produto.estoque_minimo,
            qtd_total, valor_total,
        )
        .join(ItemVenda, ItemVenda.produto_id == Produto.id)
        .join(Venda, Venda.id == ItemVenda.venda_id)
        .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
        .group_by(Produto.id, Produto.nome, Produto.sku, Produto.saldo_atual, Produto.estoque_minimo)
        .order_by(ordem.desc())
        .limit(limite_ajustado)
    ).all()

    ranking = []
    for idx, row in enumerate(rows, start=1):
        saldo, minimo = float(row[3]), float(row[4])
        ranking.append({
            "posicao": idx,
            "produto_id": row[0],
            "produto_nome": row[1],
            "sku": row[2],
            "quantidade_vendida": float(row[5]),
            "faturamento_gerado": float(row[6]),
            "saldo_atual_estoque": saldo,
            "estoque_minimo": minimo,
            "status_estoque_critico": saldo <= minimo,
        })

    return {
        "periodo_analisado": janela.rotulo,
        "ordenado_por": "faturamento" if ordenar_por == "faturamento" else "quantidade",
        "total_itens_no_ranking": len(ranking),
        "ranking": ranking,
    }


@skill(
    name="consultar_ultimas_vendas",
    permissao=Permissao.VENDAS_LER,
    description="Consulta as ordens de venda mais recentes emitidas no sistema, com dados do cliente e valores.",
    parameters={
        "type": "object",
        "properties": {
            "limite": {
                "type": "integer",
                "description": "Quantidade máxima de vendas a retornar (padrão: 5)",
            },
            "status": {
                "type": "string",
                "enum": ["concluida", "prospecto", "cancelada", "todos"],
                "description": "Filtrar por status da venda",
            },
            "cliente_id": {
                "type": "integer",
                "description": "Filtrar vendas de um cliente específico ",
            },
            **parametros_periodo("Padrão: histórico recente, sem recorte."),
        },
    },
)
def consultar_ultimas_vendas(
    db: Session,
    limite: int = 5,
    status: str = "todos",
    cliente_id: int | None = None,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim, padrao="tudo")
    except ValueError as erro:
        return {"erro": str(erro)}

    limite_ajustado = min(max(limite or 5, 1), 20)
    query = select(Venda).where(*janela.filtros(Venda.data_venda)).order_by(Venda.data_venda.desc())

    if status in ("concluida", "prospecto", "cancelada"):
        query = query.where(Venda.status == status)
    if cliente_id:
        query = query.where(Venda.cliente_id == cliente_id)

    vendas = list(db.scalars(query.limit(limite_ajustado)).all())

    resultado = []
    for v in vendas:
        cliente = db.get(Pessoa, v.cliente_id) if v.cliente_id else None
        vendedor = db.get(Pessoa, v.vendedor_id) if v.vendedor_id else None
        resultado.append({
            "id": v.id,
            "numero_venda": v.numero_venda or v.id,
            "data": v.data_venda.strftime("%d/%m/%Y %H:%M") if v.data_venda else None,
            "status": v.status,
            "cliente_nome": cliente.nome if cliente else "Consumidor não identificado",
            "vendedor_nome": vendedor.nome if vendedor else "Não informado",
            "valor_bruto": float(v.valor_sem_desconto),
            "desconto": float(v.valor_sem_desconto - v.valor_com_desconto),
            "valor_liquido": float(v.valor_liquido),
        })

    return {"periodo_analisado": janela.rotulo, "vendas": resultado}
