from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_tenant_session, require_permission
from app.core.paginacao import pagina
from app.core.permissions import Permissao
from app.modules.financeiros import service
from app.modules.financeiros.schemas import (
    CategoriaCreate,
    CategoriaRead,
    CategoriaUpdate,
    FormaPagamentoCreate,
    FormaPagamentoRead,
    FormaPagamentoUpdate,
    ResumoFinanceiro,
    TituloCreate,
    TituloRead,
    TituloUpdate,
)

router = APIRouter(tags=["Financeiro"])


# ── Formas de Pagamento ─────────────────────────────────────────────────────

@router.get("/formas-pagamento", response_model=list[FormaPagamentoRead])
def list_formas_pagamento(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    return service.list_formas_pagamento(db)


@router.get("/formas-pagamento/{fp_id}", response_model=FormaPagamentoRead)
def get_forma_pagamento(
    fp_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    return fp


@router.post("/formas-pagamento", response_model=FormaPagamentoRead, status_code=status.HTTP_201_CREATED)
def create_forma_pagamento(
    body: FormaPagamentoCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    return service.create_forma_pagamento(db, body)


@router.put("/formas-pagamento/{fp_id}", response_model=FormaPagamentoRead)
def update_forma_pagamento(
    fp_id: int,
    body: FormaPagamentoUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    return service.update_forma_pagamento(db, fp, body)


@router.delete("/formas-pagamento/{fp_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_forma_pagamento(
    fp_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    service.delete_forma_pagamento(db, fp)


# ── Categorias Financeiras ──────────────────────────────────────────────────

@router.get("/categorias-financeiras", response_model=list[CategoriaRead])
def list_categorias(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    return service.list_categorias(db)


@router.get("/categorias-financeiras/{cat_id}", response_model=CategoriaRead)
def get_categoria(
    cat_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    return cat


@router.post("/categorias-financeiras", response_model=CategoriaRead, status_code=status.HTTP_201_CREATED)
def create_categoria(
    body: CategoriaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    return service.create_categoria(db, body)


@router.put("/categorias-financeiras/{cat_id}", response_model=CategoriaRead)
def update_categoria(
    cat_id: int,
    body: CategoriaUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    return service.update_categoria(db, cat, body)


@router.delete("/categorias-financeiras/{cat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_categoria(
    cat_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CONFIGURAR)),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    service.delete_categoria(db, cat)


# ── Titulos (Contas a Pagar/Receber) ────────────────────────────────────────

@router.get("/titulos", response_model=list[TituloRead])
def list_titulos(
    resposta: Response,
    tipo: str | None = Query(None, description="Filtrar por 'receita', 'despesa' ou 'todos'"),
    status: str | None = Query(None, description="Filtrar por 'pendente', 'pago', 'cancelado', 'vencido' ou 'todos'"),
    pessoa_id: int | None = Query(None, description="Filtrar por pessoa/cliente/fornecedor específico"),
    categoria_id: int | None = Query(None, description="Filtrar por categoria financeira"),
    data_inicio: date | None = Query(None, description="Data de vencimento inicial (YYYY-MM-DD)"),
    data_fim: date | None = Query(None, description="Data de vencimento final (YYYY-MM-DD)"),
    data_tipo: str = Query("vencimento", description="Qual data o período filtra: 'vencimento', 'pagamento' ou 'qualquer'"),
    busca: str | None = Query(None, description="Descrição, observações, pessoa, categoria ou #id"),
    ordem: str = Query("vencimento_desc", description="Ordenação: 'vencimento_desc', 'vencimento_asc', 'id_desc'"),
    skip: int = Query(0, ge=0),
    limit: int = Query(200, ge=1, le=500),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    """O total de registros filtrados vai no cabeçalho X-Total-Count."""
    consulta = service.query_titulos(
        tipo=tipo,
        status=status,
        pessoa_id=pessoa_id,
        categoria_id=categoria_id,
        data_inicio=data_inicio,
        data_fim=data_fim,
        data_tipo=data_tipo,
        busca=busca,
        ordem=ordem,
    )
    return pagina(db, consulta, resposta, skip, limit)


@router.get("/titulos/resumo", response_model=ResumoFinanceiro)
def resumo_financeiro(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    """Totais de contas a pagar e a receber, calculados sobre todos os títulos."""
    return service.resumo_financeiro(db)


@router.get("/titulos/{titulo_id}", response_model=TituloRead)
def get_titulo(
    titulo_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_LER)),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    return titulo


@router.post("/titulos", response_model=TituloRead, status_code=status.HTTP_201_CREATED)
def create_titulo(
    body: TituloCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_CRIAR)),
):
    return service.create_titulo(db, body)


@router.put("/titulos/{titulo_id}", response_model=TituloRead)
def update_titulo(
    titulo_id: int,
    body: TituloUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_EDITAR)),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    return service.update_titulo(db, titulo, body)


@router.delete("/titulos/{titulo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_titulo(
    titulo_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.FINANCEIRO_EXCLUIR)),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    service.delete_titulo(db, titulo)
