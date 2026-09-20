"""Skills do Agente de IA para consulta e diagnóstico de Produtos e Estoque."""
from datetime import date, timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.ai.skills.periodo import parametros_periodo, resolver_periodo
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.vendas.models import ItemVenda, Venda


@skill(
    name="consultar_estoque",
    permissao=Permissao.PRODUTOS_LER,
    description="Consulta o saldo de estoque, preços e status dos produtos do catálogo da empresa. Permite filtrar por termos ou listar produtos em nível crítico.",
    parameters={
        "type": "object",
        "properties": {
            "termo_busca": {
                "type": "string",
                "description": "Nome ou código SKU do produto a pesquisar (ex: 'filtro', 'óleo', 'parafuso')",
            },
            "apenas_criticos": {
                "type": "boolean",
                "description": "Se True, retorna apenas produtos cujo saldo atual está menor ou igual ao estoque mínimo.",
            },
            "limite": {
                "type": "integer",
                "description": "Número máximo de produtos a retornar (padrão: 10, máximo: 50)",
            },
        },
    },
)
def consultar_estoque(
    db: Session,
    termo_busca: str | None = None,
    apenas_criticos: bool = False,
    limite: int = 10,
) -> dict:
    limite_ajustado = min(max(limite or 10, 1), 50)
    query = select(Produto).where(Produto.ativo.is_(True))

    if apenas_criticos:
        query = query.where(Produto.saldo_atual <= Produto.estoque_minimo).order_by(Produto.saldo_atual.asc())
    elif termo_busca:
        termo = termo_busca.strip()
        query = query.where(
            or_(
                Produto.nome.ilike(f"%{termo}%"),
                Produto.sku.ilike(f"%{termo}%"),
                Produto.codigo_barras.ilike(f"%{termo}%"),
            )
        )
    else:
        query = query.order_by(Produto.nome.asc())

    produtos = list(db.scalars(query.limit(limite_ajustado)).all())

    itens = []
    for p in produtos:
        saldo = float(p.saldo_atual)
        minimo = float(p.estoque_minimo)
        itens.append({
            "id": p.id,
            "nome": p.nome,
            "sku": p.sku,
            "unidade": p.unidade_medida,
            "saldo_atual": saldo,
            "estoque_minimo": minimo,
            "preco_custo": float(p.preco_custo),
            "preco_venda": float(p.preco_venda),
            "status_critico": saldo <= minimo,
            "alerta_reposicao": saldo <= (minimo * 1.5),
        })

    return {
        "total_encontrados": len(itens),
        "produtos": itens,
    }


@skill(
    name="detalhar_produto",
    permissao=Permissao.PRODUTOS_LER,
    description="Obtém ficha cadastral detalhada de um produto específico, incluindo fornecedores vinculados, custo acordado e prazo de entrega.",
    parameters={
        "type": "object",
        "properties": {
            "produto_id": {
                "type": "integer",
                "description": "ID numérico do produto",
            },
        },
        "required": ["produto_id"],
    },
)
def detalhar_produto(db: Session, produto_id: int) -> dict:
    produto = db.get(Produto, produto_id)
    if not produto:
        return {"erro": f"Produto com ID {produto_id} não encontrado."}

    fornecedores_vinculados = []
    vincs = list(db.scalars(select(ProdutoFornecedor).where(ProdutoFornecedor.produto_id == produto.id)).all())
    for v in vincs:
        forn = db.get(Pessoa, v.fornecedor_id)
        fornecedores_vinculados.append({
            "fornecedor_id": v.fornecedor_id,
            "fornecedor_nome": forn.nome if forn else "Não identificado",
            "fornecedor_telefone": forn.telefone if forn else None,
            "preco_custo_acordado": float(v.preco_custo) if v.preco_custo is not None else None,
            "prazo_entrega_dias": v.prazo_entrega,
            "observacoes": v.observacoes,
        })

    return {
        "id": produto.id,
        "nome": produto.nome,
        "descricao": produto.descricao,
        "sku": produto.sku,
        "codigo_barras": produto.codigo_barras,
        "unidade_medida": produto.unidade_medida,
        "preco_custo": float(produto.preco_custo),
        "preco_venda": float(produto.preco_venda),
        "saldo_atual": float(produto.saldo_atual),
        "estoque_minimo": float(produto.estoque_minimo),
        "ativo": produto.ativo,
        "fornecedores_vinculados": fornecedores_vinculados,
    }


@skill(
    name="consultar_movimentacoes_estoque",
    permissao=Permissao.PRODUTOS_LER,
    description="Consulta o histórico recente de entradas e saídas de estoque de produtos.",
    parameters={
        "type": "object",
        "properties": {
            "produto_id": {
                "type": "integer",
                "description": "ID numérico do produto ",
            },
            "tipo": {
                "type": "string",
                "enum": ["entrada", "saida", "todos"],
                "description": "Filtrar por tipo de movimentação",
            },
            "limite": {
                "type": "integer",
                "description": "Quantidade máxima de registros (padrão: 10)",
            },
        },
    },
)
def consultar_movimentacoes_estoque(
    db: Session,
    produto_id: int | None = None,
    tipo: str = "todos",
    limite: int = 10,
) -> dict:
    limite_ajustado = min(max(limite or 10, 1), 30)
    query = select(MovimentacaoEstoque).order_by(MovimentacaoEstoque.data_movimentacao.desc())

    if produto_id:
        query = query.where(MovimentacaoEstoque.produto_id == produto_id)
    if tipo in ("entrada", "saida"):
        query = query.where(MovimentacaoEstoque.tipo_movimentacao == tipo)

    movs = list(db.scalars(query.limit(limite_ajustado)).all())
    resultado = []
    for m in movs:
        prod = db.get(Produto, m.produto_id)
        resultado.append({
            "id": m.id,
            "produto_id": m.produto_id,
            "produto_nome": prod.nome if prod else "Desconhecido",
            "tipo": m.tipo_movimentacao,
            "quantidade": float(m.quantidade),
            "motivo": m.motivo,
            "data": m.data_movimentacao.strftime("%d/%m/%Y %H:%M") if m.data_movimentacao else None,
        })

    return {"movimentacoes": resultado}


@skill(
    name="projetar_estoque",
    permissao=Permissao.PRODUTOS_LER,
    description=(
        "Projeta a situação futura do estoque com base no ritmo real de vendas: quantos dias de "
        "cobertura cada produto tem, a data prevista de ruptura, o capital parado e os produtos "
        "encalhados (sem venda no período). Use para perguntas sobre o que vai acabar, o que "
        "comprar, prioridade de reposição ou produtos parados."
    ),
    parameters={
        "type": "object",
        "properties": {
            **parametros_periodo("Período usado para calcular a média de saída diária."),
            "dias_alerta": {
                "type": "integer",
                "description": "Considerar em risco os produtos com cobertura menor que este número de dias (padrão: 15).",
            },
            "limite": {
                "type": "integer",
                "description": "Máximo de produtos por lista (padrão: 10, máximo: 30).",
            },
        },
    },
)
def projetar_estoque(
    db: Session,
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    dias_alerta: int = 15,
    limite: int = 10,
) -> dict:
    try:
        janela = resolver_periodo(periodo, data_inicio, data_fim)
    except ValueError as erro:
        return {"erro": str(erro)}

    limite_ajustado = min(max(limite or 10, 1), 30)
    dias_periodo = janela.dias or 30

    # Quanto cada produto vendeu no período (só vendas concluídas)
    vendidos = dict(
        db.execute(
            select(ItemVenda.produto_id, func.sum(ItemVenda.quantidade))
            .join(Venda, Venda.id == ItemVenda.venda_id)
            .where(Venda.status == "concluida", *janela.filtros(Venda.data_venda))
            .group_by(ItemVenda.produto_id)
        ).all()
    )

    produtos = list(db.scalars(select(Produto).where(Produto.ativo.is_(True))).all())
    hoje = date.today()

    em_risco, encalhados = [], []
    capital_parado = 0.0

    for p in produtos:
        saldo = float(p.saldo_atual)
        quantidade_vendida = float(vendidos.get(p.id, 0) or 0)
        media_diaria = quantidade_vendida / dias_periodo if dias_periodo else 0.0
        capital_parado += saldo * float(p.preco_custo)

        item = {
            "produto_id": p.id,
            "produto_nome": p.nome,
            "sku": p.sku,
            "saldo_atual": saldo,
            "estoque_minimo": float(p.estoque_minimo),
            "vendido_no_periodo": quantidade_vendida,
            "media_saida_diaria": round(media_diaria, 2),
        }

        if media_diaria > 0:
            dias_cobertura = saldo / media_diaria
            item["dias_de_cobertura"] = round(dias_cobertura, 1)
            item["data_prevista_ruptura"] = (
                hoje + timedelta(days=int(dias_cobertura))
            ).strftime("%d/%m/%Y")
            # Quanto comprar para voltar ao nível de um período de vendas
            item["sugestao_compra"] = round(max(0.0, quantidade_vendida - saldo), 2)
            if dias_cobertura < dias_alerta:
                em_risco.append(item)
        elif saldo > 0:
            # Vendeu zero no período e ainda tem saldo: dinheiro parado na prateleira
            item["capital_parado"] = round(saldo * float(p.preco_custo), 2)
            encalhados.append(item)

    em_risco.sort(key=lambda i: i["dias_de_cobertura"])
    encalhados.sort(key=lambda i: -i["capital_parado"])

    return {
        "periodo_analisado": janela.rotulo,
        "dias_considerados": dias_periodo,
        "criterio_risco": f"cobertura menor que {dias_alerta} dias",
        "total_produtos_ativos": len(produtos),
        "capital_total_em_estoque": round(capital_parado, 2),
        "produtos_em_risco_de_ruptura": em_risco[:limite_ajustado],
        "produtos_encalhados": encalhados[:limite_ajustado],
        "observacao": (
            "A média diária vem das vendas concluídas no período. Produtos sem venda no período "
            "não têm previsão de ruptura — aparecem como encalhados quando ainda há saldo."
        ),
    }
