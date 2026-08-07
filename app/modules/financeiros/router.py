from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_tenant_session, CurrentUser
from app.modules.financeiros import service
from app.modules.financeiros.schemas import (
    CategoriaCreate, CategoriaRead, CategoriaUpdate,
    FormaPagamentoCreate, FormaPagamentoRead, FormaPagamentoUpdate,
    TituloCreate, TituloRead, TituloUpdate,
)

router = APIRouter(tags=["Financeiro"])


# ── Formas de Pagamento ─────────────────────────────────────────────────────

@router.get("/formas-pagamento", response_model=list[FormaPagamentoRead])
def list_formas_pagamento(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_formas_pagamento(db)


@router.get("/formas-pagamento/{fp_id}", response_model=FormaPagamentoRead)
def get_forma_pagamento(
    fp_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    return fp


@router.post("/formas-pagamento", response_model=FormaPagamentoRead, status_code=status.HTTP_201_CREATED)
def create_forma_pagamento(
    body: FormaPagamentoCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_forma_pagamento(db, body)


@router.put("/formas-pagamento/{fp_id}", response_model=FormaPagamentoRead)
def update_forma_pagamento(
    fp_id: int,
    body: FormaPagamentoUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    return service.update_forma_pagamento(db, fp, body)


@router.delete("/formas-pagamento/{fp_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_forma_pagamento(
    fp_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    fp = service.get_forma_pagamento(db, fp_id)
    if fp is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Forma de pagamento nao encontrada")
    service.delete_forma_pagamento(db, fp)


# ── Categorias Financeiras ──────────────────────────────────────────────────

@router.get("/categorias-financeiras", response_model=list[CategoriaRead])
def list_categorias(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_categorias(db)


@router.get("/categorias-financeiras/{cat_id}", response_model=CategoriaRead)
def get_categoria(
    cat_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    return cat


@router.post("/categorias-financeiras", response_model=CategoriaRead, status_code=status.HTTP_201_CREATED)
def create_categoria(
    body: CategoriaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_categoria(db, body)


@router.put("/categorias-financeiras/{cat_id}", response_model=CategoriaRead)
def update_categoria(
    cat_id: int,
    body: CategoriaUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    return service.update_categoria(db, cat, body)


@router.delete("/categorias-financeiras/{cat_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_categoria(
    cat_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    cat = service.get_categoria(db, cat_id)
    if cat is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Categoria nao encontrada")
    service.delete_categoria(db, cat)


# ── Titulos (Contas a Pagar/Receber) ────────────────────────────────────────

@router.get("/titulos", response_model=list[TituloRead])
def list_titulos(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_titulos(db, skip, limit)


@router.get("/titulos/{titulo_id}", response_model=TituloRead)
def get_titulo(
    titulo_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    return titulo


@router.post("/titulos", response_model=TituloRead, status_code=status.HTTP_201_CREATED)
def create_titulo(
    body: TituloCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_titulo(db, body)


@router.put("/titulos/{titulo_id}", response_model=TituloRead)
def update_titulo(
    titulo_id: int,
    body: TituloUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    return service.update_titulo(db, titulo, body)


@router.delete("/titulos/{titulo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_titulo(
    titulo_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    titulo = service.get_titulo(db, titulo_id)
    if titulo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Titulo nao encontrado")
    service.delete_titulo(db, titulo)
