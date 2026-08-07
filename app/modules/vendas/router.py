from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_tenant_session, CurrentUser
from app.modules.vendas import service
from app.modules.vendas.schemas import (
    ItemVendaRead, VendaCreate, VendaRead, VendaUpdate, VendaPagamentoRead,
)

router = APIRouter(prefix="/vendas", tags=["Vendas"])


@router.get("", response_model=list[VendaRead], include_in_schema=False)
@router.get("/", response_model=list[VendaRead])
def list_vendas(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_vendas(db, skip, limit)


@router.get("/{venda_id}", response_model=VendaRead)
def get_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")
    return venda


@router.get("/{venda_id}/itens", response_model=list[ItemVendaRead])
def get_itens_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.get_itens_venda(db, venda_id)


@router.get("/{venda_id}/pagamentos", response_model=list[VendaPagamentoRead])
def get_pagamentos_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.get_pagamentos_venda(db, venda_id)


@router.post("", response_model=VendaRead, status_code=status.HTTP_201_CREATED, include_in_schema=False)
@router.post("/", response_model=VendaRead, status_code=status.HTTP_201_CREATED)
def create_venda(
    body: VendaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    """Cria venda completa com itens e pagamentos."""
    if not body.itens:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="A venda deve conter ao menos um item",
        )
    return service.create_venda(db, body, usuario_id=_user.id)


@router.put("/{venda_id}", response_model=VendaRead)
def update_venda(
    venda_id: int,
    body: VendaUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")
    return service.update_venda(db, venda, body, usuario_id=_user.id)


@router.delete("/{venda_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")
    service.delete_venda(db, venda, usuario_id=_user.id)
