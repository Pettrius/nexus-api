from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.deps import get_current_user, get_tenant_session, CurrentUser
from app.modules.pessoas import service
from app.modules.pessoas.schemas import (
    PessoaCreate, PessoaRead, PessoaUpdate,
    RoleCreate, RoleRead, RoleUpdate,
    UsuarioCreate, UsuarioRead, UsuarioUpdate,
)

router = APIRouter(tags=["Pessoas"])


# ── Roles ────────────────────────────────────────────────────────────────────

@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_roles(db)


@router.get("/roles/{role_id}", response_model=RoleRead)
def get_role(
    role_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role nao encontrado")
    return role


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
def create_role(
    body: RoleCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_role(db, body)


@router.put("/roles/{role_id}", response_model=RoleRead)
def update_role(
    role_id: int,
    body: RoleUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role nao encontrado")
    return service.update_role(db, role, body)


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(
    role_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Role nao encontrado")
    service.delete_role(db, role)


# ── Pessoas ──────────────────────────────────────────────────────────────────

@router.get("/pessoas", response_model=list[PessoaRead])
def list_pessoas(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_pessoas(db, skip, limit)


@router.get("/pessoas/{pessoa_id}", response_model=PessoaRead)
def get_pessoa(
    pessoa_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    return pessoa


@router.post("/pessoas", response_model=PessoaRead, status_code=status.HTTP_201_CREATED)
def create_pessoa(
    body: PessoaCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_pessoa(db, body)


@router.put("/pessoas/{pessoa_id}", response_model=PessoaRead)
def update_pessoa(
    pessoa_id: int,
    body: PessoaUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    return service.update_pessoa(db, pessoa, body)


@router.delete("/pessoas/{pessoa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pessoa(
    pessoa_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    service.delete_pessoa(db, pessoa)


# ── Usuarios ─────────────────────────────────────────────────────────────────

@router.get("/usuarios", response_model=list[UsuarioRead])
def list_usuarios(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.list_usuarios(db, skip, limit)


@router.get("/usuarios/{usuario_id}", response_model=UsuarioRead)
def get_usuario(
    usuario_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    return usuario


@router.post("/usuarios", response_model=UsuarioRead, status_code=status.HTTP_201_CREATED)
def create_usuario(
    body: UsuarioCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    return service.create_usuario(db, body)


@router.put("/usuarios/{usuario_id}", response_model=UsuarioRead)
def update_usuario(
    usuario_id: int,
    body: UsuarioUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    return service.update_usuario(db, usuario, body)


@router.delete("/usuarios/{usuario_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_usuario(
    usuario_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    service.delete_usuario(db, usuario)
