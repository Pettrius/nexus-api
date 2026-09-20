from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_tenant_session, require_permission
from app.core.paginacao import pagina
from app.core.permissions import Permissao
from app.modules.produtos import service
from app.modules.produtos.schemas import (
    MovimentacaoCreate,
    MovimentacaoRead,
    ProdutoCreate,
    ProdutoFornecedorCreate,
    ProdutoFornecedorRead,
    ProdutoRead,
    ProdutoUpdate,
)

router = APIRouter(tags=["Produtos"])


# ── Produtos ─────────────────────────────────────────────────────────────────

@router.get("/produtos", response_model=list[ProdutoRead])
def list_produtos(
    resposta: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    fornecedor_id: int | None = Query(None, description="Filtrar por ID do fornecedor"),
    busca: str | None = Query(None, description="Nome, SKU ou código de barras"),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_LER)),
):
    """O total de registros filtrados vai no cabeçalho X-Total-Count."""
    return pagina(db, service.query_produtos(fornecedor_id, busca), resposta, skip, limit)


@router.get("/produtos/fornecedor/{fornecedor_id}", response_model=list[ProdutoRead])
def list_produtos_por_fornecedor(
    fornecedor_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_LER)),
):
    return service.list_produtos_por_fornecedor(db, fornecedor_id=fornecedor_id, skip=skip, limit=limit)



@router.get("/produtos/{produto_id}", response_model=ProdutoRead)
def get_produto(
    produto_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_LER)),
):
    produto = service.get_produto(db, produto_id)
    if produto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto nao encontrado")
    return produto


@router.post("/produtos", response_model=ProdutoRead, status_code=status.HTTP_201_CREATED)
def create_produto(
    body: ProdutoCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_CRIAR)),
):
    return service.create_produto(db, body)


@router.put("/produtos/{produto_id}", response_model=ProdutoRead)
def update_produto(
    produto_id: int,
    body: ProdutoUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_EDITAR)),
):
    produto = service.get_produto(db, produto_id)
    if produto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto nao encontrado")
    return service.update_produto(db, produto, body)


@router.delete("/produtos/{produto_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_produto(
    produto_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_EXCLUIR)),
):
    produto = service.get_produto(db, produto_id)
    if produto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto nao encontrado")
    service.delete_produto(db, produto)


# ── Produto-Fornecedor ───────────────────────────────────────────────────────

@router.get("/produtos/{produto_id}/fornecedores", response_model=list[ProdutoFornecedorRead])
def list_fornecedores_produto(
    produto_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_LER)),
):
    return service.list_fornecedores_produto(db, produto_id)


@router.post("/produtos/fornecedores", response_model=ProdutoFornecedorRead, status_code=status.HTTP_201_CREATED)
def create_produto_fornecedor(
    body: ProdutoFornecedorCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_EDITAR)),
):
    return service.create_produto_fornecedor(db, body)


@router.delete("/produtos/fornecedores/{pf_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_produto_fornecedor(
    pf_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_EDITAR)),
):
    if not service.delete_produto_fornecedor(db, pf_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Vinculo nao encontrado")


# ── Movimentacoes de Estoque ─────────────────────────────────────────────────

@router.get("/produtos/{produto_id}/movimentacoes", response_model=list[MovimentacaoRead])
def list_movimentacoes(
    produto_id: int,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PRODUTOS_LER)),
):
    return service.list_movimentacoes(db, produto_id, skip, limit)


@router.post("/produtos/movimentacoes", response_model=MovimentacaoRead, status_code=status.HTTP_201_CREATED)
def create_movimentacao(
    body: MovimentacaoCreate,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.ESTOQUE_MOVIMENTAR)),
):
    """Registra entrada ou saida de estoque e atualiza saldo do produto."""
    produto = service.get_produto(db, body.produto_id)
    if produto is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Produto nao encontrado")
    return service.create_movimentacao(db, body, usuario_id=user.id)
