from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.deps import CurrentUser, get_current_access, get_tenant_session, require_permission
from app.core.paginacao import pagina
from app.core.permissions import Permissao
from app.modules.vendas import service
from app.modules.vendas.schemas import (
    ItemVendaRead,
    VendaCreate,
    VendaPagamentoRead,
    VendaRead,
    VendaUpdate,
)

router = APIRouter(prefix="/vendas", tags=["Vendas"])


@router.get("", response_model=list[VendaRead], include_in_schema=False)
@router.get("/", response_model=list[VendaRead])
def list_vendas(
    resposta: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    cliente_id: int | None = Query(None, description="Filtrar as vendas de um cliente específico"),
    status: str | None = Query(None, description="Filtrar por 'prospecto', 'concluida', 'cancelada' ou 'todos'"),
    busca: str | None = Query(None, description="Número da venda, nome do cliente, status ou observações"),
    data_inicio: date | None = Query(None, description="Data da venda inicial (YYYY-MM-DD)"),
    data_fim: date | None = Query(None, description="Data da venda final (YYYY-MM-DD)"),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_LER)),
):
    """O total de registros filtrados vai no cabeçalho X-Total-Count."""
    consulta = service.query_vendas(cliente_id, status, busca, data_inicio, data_fim)
    return pagina(db, consulta, resposta, skip, limit)


@router.get("/{venda_id}", response_model=VendaRead)
def get_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_LER)),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")
    return venda


@router.get("/{venda_id}/itens", response_model=list[ItemVendaRead])
def get_itens_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_LER)),
):
    return service.get_itens_venda(db, venda_id)


@router.get("/{venda_id}/pagamentos", response_model=list[VendaPagamentoRead])
def get_pagamentos_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_LER)),
):
    return service.get_pagamentos_venda(db, venda_id)


@router.post("", response_model=VendaRead, status_code=status.HTTP_201_CREATED, include_in_schema=False)
@router.post("/", response_model=VendaRead, status_code=status.HTTP_201_CREATED)
def create_venda(
    body: VendaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_CRIAR)),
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
    acesso: AcessoUsuario = Depends(get_current_access),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_EDITAR)),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")

    # Cancelar estorna estoque e financeiro: exige permissão própria, além de editar.
    cancelando = body.status == "cancelada" and venda.status != "cancelada"
    if cancelando and not acesso.pode(Permissao.VENDAS_CANCELAR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Seu perfil de acesso não permite cancelar vendas.",
        )

    return service.update_venda(db, venda, body, usuario_id=_user.id)


@router.delete("/{venda_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_venda(
    venda_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.VENDAS_EXCLUIR)),
):
    venda = service.get_venda(db, venda_id)
    if venda is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Venda nao encontrada")
    service.delete_venda(db, venda, usuario_id=_user.id)
