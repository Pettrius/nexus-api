from fastapi import HTTPException, status
from sqlalchemy import Select, delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.vinculos import impedir_exclusao_se_vinculado
from app.modules.produtos.models import MovimentacaoEstoque, Produto, ProdutoFornecedor
from app.modules.produtos.schemas import (
    MovimentacaoCreate,
    ProdutoCreate,
    ProdutoFornecedorCreate,
    ProdutoUpdate,
)
from app.modules.vendas.models import ItemVenda

# ── Produto ──────────────────────────────────────────────────────────────────

def query_produtos(fornecedor_id: int | None = None, busca: str | None = None) -> Select:
    """Consulta dos produtos, já filtrada — quem pagina é o chamador."""
    consulta = select(Produto).order_by(Produto.id.asc())

    if fornecedor_id is not None:
        do_fornecedor = select(ProdutoFornecedor.produto_id).where(
            ProdutoFornecedor.fornecedor_id == fornecedor_id
        )
        consulta = consulta.where(
            or_(
                Produto.fornecedor_id == fornecedor_id,
                Produto.id.in_(do_fornecedor),
            )
        )

    if busca and busca.strip():
        termo = f"%{busca.strip()}%"
        consulta = consulta.where(
            or_(
                Produto.nome.ilike(termo),
                Produto.sku.ilike(termo),
                Produto.codigo_barras.ilike(termo),
            )
        )

    return consulta


def list_produtos(
    db: Session,
    skip: int = 0,
    limit: int = 50,
    fornecedor_id: int | None = None,
    busca: str | None = None,
) -> list[Produto]:
    return list(db.scalars(query_produtos(fornecedor_id, busca).offset(skip).limit(limit)).all())


def list_produtos_por_fornecedor(db: Session, fornecedor_id: int, skip: int = 0, limit: int = 50) -> list[Produto]:
    return list_produtos(db, skip=skip, limit=limit, fornecedor_id=fornecedor_id)



def get_produto(db: Session, produto_id: int) -> Produto | None:
    return db.get(Produto, produto_id)


def create_produto(db: Session, data: ProdutoCreate) -> Produto:
    produto = Produto(**data.model_dump())
    db.add(produto)
    db.commit()
    db.refresh(produto)
    return produto


def update_produto(db: Session, produto: Produto, data: ProdutoUpdate) -> Produto:
    for campo, valor in data.model_dump(exclude_unset=True).items():
        setattr(produto, campo, valor)
    db.commit()
    db.refresh(produto)
    return produto


def delete_produto(db: Session, produto: Produto) -> None:
    """Produto que já foi vendido não sai: a venda precisa continuar dizendo o que vendeu.

    Sem vendas, o histórico de estoque e as cotações de fornecedor pertencem só
    a este produto e saem junto com ele — era isso que o banco recusava antes,
    com uma mensagem de integridade que não dizia o motivo.
    """
    vendas = db.scalar(
        select(func.count(func.distinct(ItemVenda.venda_id))).where(ItemVenda.produto_id == produto.id)
    ) or 0
    impedir_exclusao_se_vinculado(
        produto.nome,
        [(vendas, "venda", "vendas")],
        "As vendas precisam continuar mostrando o que foi vendido.",
    )

    db.execute(delete(MovimentacaoEstoque).where(MovimentacaoEstoque.produto_id == produto.id))
    db.execute(delete(ProdutoFornecedor).where(ProdutoFornecedor.produto_id == produto.id))
    db.delete(produto)
    db.commit()


# ── ProdutoFornecedor ────────────────────────────────────────────────────────

def list_fornecedores_produto(db: Session, produto_id: int) -> list[ProdutoFornecedor]:
    return list(db.scalars(
        select(ProdutoFornecedor).where(ProdutoFornecedor.produto_id == produto_id)
    ).all())


def create_produto_fornecedor(db: Session, data: ProdutoFornecedorCreate) -> ProdutoFornecedor:
    pf = ProdutoFornecedor(**data.model_dump())
    db.add(pf)
    db.commit()
    db.refresh(pf)
    return pf


def delete_produto_fornecedor(db: Session, pf_id: int) -> bool:
    pf = db.get(ProdutoFornecedor, pf_id)
    if pf is None:
        return False
    db.delete(pf)
    db.commit()
    return True


# ── MovimentacaoEstoque ──────────────────────────────────────────────────────

def list_movimentacoes(db: Session, produto_id: int, skip: int = 0, limit: int = 50) -> list[MovimentacaoEstoque]:
    return list(db.scalars(
        select(MovimentacaoEstoque)
        .where(MovimentacaoEstoque.produto_id == produto_id)
        .order_by(MovimentacaoEstoque.data_movimentacao.desc())
        .offset(skip).limit(limit)
    ).all())


def _quantidade(valor) -> str:
    """Formata quantidade sem zeros à toa: 5.000 vira "5", 2.500 vira "2.5"."""
    texto = f"{valor:f}"
    if "." in texto:
        texto = texto.rstrip("0").rstrip(".")
    return texto or "0"


def create_movimentacao(db: Session, data: MovimentacaoCreate, usuario_id: int | None = None) -> MovimentacaoEstoque:
    """Registra movimentacao e atualiza saldo do produto."""
    # Trava a linha do produto: sem isso, duas saídas simultâneas leem o mesmo
    # saldo e as duas passam, deixando o estoque negativo.
    produto = db.scalar(
        select(Produto).where(Produto.id == data.produto_id).with_for_update()
    )
    if produto is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Produto #{data.produto_id} não encontrado.",
        )

    if data.tipo_movimentacao == "saida" and produto.saldo_atual < data.quantidade:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Saída maior que o saldo em estoque de '{produto.nome}' "
                f"(pedido: {_quantidade(data.quantidade)}, "
                f"disponível: {_quantidade(produto.saldo_atual)})."
            ),
        )

    mov = MovimentacaoEstoque(
        **data.model_dump(),
        usuario_id=usuario_id,
    )
    db.add(mov)

    # Atualizar saldo do produto
    if data.tipo_movimentacao == "entrada":
        produto.saldo_atual += data.quantidade
    elif data.tipo_movimentacao == "saida":
        produto.saldo_atual -= data.quantidade

    db.commit()
    db.refresh(mov)
    return mov
