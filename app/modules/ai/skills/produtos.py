"""Skills do Agente de IA para consulta e diagnóstico de Produtos e Estoque."""
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.permissions import Permissao
from app.modules.ai.skills.base import skill
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor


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
