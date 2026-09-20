import logging

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.catalog import service
from app.catalog.schemas import (
    TenantCreate,
    TenantProvisionRequest,
    TenantProvisionResponse,
    TenantRead,
    TenantStatusUpdate,
)
from app.core.deps import CurrentUser, require_super_tenant
from app.database.catalog import get_catalog_session

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/tenants", tags=["Tenants & Empresas"])


@router.post("/provision", response_model=TenantProvisionResponse, status_code=status.HTTP_201_CREATED)
def provision_tenant(
    body: TenantProvisionRequest,
    catalog: Session = Depends(get_catalog_session),
):
    """Auto-cadastro público (Onboarding) de nova empresa:
    Cria tenant, inicializa banco de dados, sementes padrão e retorna tokens JWT.
    """
    try:
        return service.provision_tenant(catalog, body)
    except ValueError as err:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(err)) from err
    except Exception as err:
        # O detalhe vai para o log do servidor, não para a tela de cadastro:
        # mensagens de banco expostas ao público contam demais sobre a infra.
        logger.exception("Falha ao provisionar a empresa '%s'", body.identificador)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Não foi possível concluir o cadastro da empresa. Tente novamente em instantes.",
        ) from err


@router.get("/", response_model=list[TenantRead])
@router.get("", response_model=list[TenantRead], include_in_schema=False)
def list_tenants(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    catalog: Session = Depends(get_catalog_session),
    _user: CurrentUser = Depends(require_super_tenant),
):
    """Lista todas as empresas cadastradas no catálogo mestre (exige empresa marcada como administradora da plataforma)."""
    return service.list_tenants(catalog, skip=skip, limit=limit)


@router.get("/{tenant_id}", response_model=TenantRead)
def get_tenant(
    tenant_id: int,
    catalog: Session = Depends(get_catalog_session),
    _user: CurrentUser = Depends(require_super_tenant),
):
    """Obtém detalhes do tenant por ID (exige empresa marcada como administradora da plataforma)."""
    tenant = service.get_tenant_by_id(catalog, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant não localizado")
    return tenant


@router.post("/", response_model=TenantRead, status_code=status.HTTP_201_CREATED)
@router.post("", response_model=TenantRead, status_code=status.HTTP_201_CREATED, include_in_schema=False)
def create_tenant_manual(
    body: TenantCreate,
    catalog: Session = Depends(get_catalog_session),
    _user: CurrentUser = Depends(require_super_tenant),
):
    """Cadastro manual de tenant pelo administrador da plataforma."""
    if service.get_tenant_by_identificador(catalog, body.identificador) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Identificador de empresa já existente.",
        )
    return service.create_tenant(catalog, body)


@router.patch("/{tenant_id}/status", response_model=TenantRead)
def update_tenant_status(
    tenant_id: int,
    body: TenantStatusUpdate,
    catalog: Session = Depends(get_catalog_session),
    _user: CurrentUser = Depends(require_super_tenant),
):
    """Ativa ou suspende o acesso de um tenant à plataforma."""
    tenant = service.get_tenant_by_id(catalog, tenant_id)
    if tenant is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Tenant não localizado")
    return service.update_tenant_status(catalog, tenant, body.ativo)
