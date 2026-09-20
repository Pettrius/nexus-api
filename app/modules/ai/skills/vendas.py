"""Skills do Agente de IA para análise de Vendas, Pedidos e Faturamento."""
from datetime import datetime, timedelta
from decimal import Decimal
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto
from app.modules.vendas.models import ItemVenda, Venda


@skill(
    name="consultar_resumo_vendas",
    permissao=Permissao.VENDAS_LER,
    description="Calcula indicadores-chave de desempenho (KPIs) de vendas: faturamento bruto, faturamento líquido, descontos concedidos e volume de vendas.",
    parameters={
        "type": "object",
        "properties": {
            "periodo_dias": {
                "type": "integer",
                "description": "Número de dias passados para filtrar a análise (ex: 30 para o último mês, 7 para a última semana). Se não informado, analisa todo o histórico.",
            },
        },
    },
)
def consultar_resumo_vendas(db: Session, periodo_dias: int | None = None) -> dict:
    query = select(Venda)
    if periodo_dias and periodo_dias > 0:
        data_limite = datetime.now() - timedelta(days=periodo_dias)
        query = query.where(Venda.data_venda >= data_limite)

    todas_vendas = list(db.scalars(query).all())
    total_pedidos = len(todas_vendas)
    concluidas = [v for v in todas_vendas if v.status == "concluida"]
    canceladas = [v for v in todas_vendas if v.status == "cancelada"]
    prospectos = [v for v in todas_vendas if v.status == "prospecto"]

    faturamento_bruto = sum(v.valor_sem_desconto for v in concluidas) if concluidas else Decimal("0")
    faturamento_liquido = sum(v.valor_liquido for v in concluidas) if concluidas else Decimal("0")
    total_descontos_e_taxas = faturamento_bruto - faturamento_liquido

    ticket_medio = (faturamento_liquido / len(concluidas)) if concluidas else Decimal("0")

    return {
        "periodo_analisado": f"Últimos {periodo_dias} dias" if periodo_dias else "Histórico Completo",
        "total_pedidos": total_pedidos,
        "vendas_concluidas": len(concluidas),
        "vendas_canceladas": len(canceladas),
        "orcamentos_em_negociacao": len(prospectos),
        "faturamento_bruto": float(faturamento_bruto),
        "faturamento_liquido": float(faturamento_liquido),
        "total_descontos_taxas": float(total_descontos_e_taxas),
        "ticket_medio": float(ticket_medio),
    }


@skill(
    name="ranking_produtos_mais_vendidos",
    permissao=Permissao.VENDAS_LER,
    description="Gera o ranking dos produtos mais vendidos da empresa (campeões de venda) ordenados por quantidade vendida ou faturamento.",
    parameters={
        "type": "object",
        "properties": {
            "limite": {
                "type": "integer",
                "description": "Quantidade de produtos no ranking (padrão: 5, máximo: 20)",
            },
        },
    },
)
def ranking_produtos_mais_vendidos(db: Session, limite: int = 5) -> dict:
    limite_ajustado = min(max(limite or 5, 1), 20)

    rows = db.execute(
        select(
            Produto.id,
            Produto.nome,
            Produto.sku,
            Produto.saldo_atual,
            Produto.estoque_minimo,
            func.sum(ItemVenda.quantidade).label("qtd_total"),
            func.sum(ItemVenda.subtotal).label("valor_total"),
        )
        .join(ItemVenda, ItemVenda.produto_id == Produto.id)
        .join(Venda, Venda.id == ItemVenda.venda_id)
        .where(Venda.status == "concluida")
        .group_by(Produto.id, Produto.nome, Produto.sku, Produto.saldo_atual, Produto.estoque_minimo)
        .order_by(func.sum(ItemVenda.quantidade).desc())
        .limit(limite_ajustado)
    ).all()

    ranking = []
    for idx, row in enumerate(rows, start=1):
        saldo = float(row[3])
        minimo = float(row[4])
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
        },
    },
)
def consultar_ultimas_vendas(
    db: Session,
    limite: int = 5,
    status: str = "todos",
    cliente_id: int | None = None,
) -> dict:
    limite_ajustado = min(max(limite or 5, 1), 20)
    query = select(Venda).order_by(Venda.data_venda.desc())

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

    return {"vendas": resultado}
