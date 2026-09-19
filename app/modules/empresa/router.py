from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_tenant_session, require_permission
from app.core.permissions import Permissao
from app.modules.empresa import service
from app.modules.empresa.schemas import EmpresaCreate, EmpresaRead, EmpresaUpdate

router = APIRouter(prefix="/empresa", tags=["Empresa"])


@router.get("/", response_model=EmpresaRead)
def get_empresa(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.EMPRESA_LER)),
):
    """Retorna os dados da empresa do tenant logado."""
    empresa = service.get_empresa(db)
    if empresa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa nao cadastrada")
    return empresa


@router.post("/", response_model=EmpresaRead, status_code=status.HTTP_201_CREATED)
def create_empresa(
    body: EmpresaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.EMPRESA_EDITAR)),
):
    """Cadastra os dados da empresa (normalmente executado uma unica vez)."""
    if service.get_empresa(db) is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Empresa ja cadastrada")
    return service.create_empresa(db, body)


@router.put("/", response_model=EmpresaRead)
def update_empresa(
    body: EmpresaUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.EMPRESA_EDITAR)),
):
    """Atualiza os dados da empresa do tenant logado."""
    empresa = service.get_empresa(db)
    if empresa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa nao cadastrada")
    return service.update_empresa(db, empresa, body)


@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
def delete_empresa(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.EMPRESA_EDITAR)),
):
    """Remove o registro da empresa do tenant logado."""
    empresa = service.get_empresa(db)
    if empresa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Empresa nao cadastrada")
    service.delete_empresa(db, empresa)

