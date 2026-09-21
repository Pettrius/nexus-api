from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.deps import (
    CurrentUser,
    get_current_access,
    get_tenant_session,
    require_permission,
)
from app.core.paginacao import pagina
from app.core.permissions import CATALOGO, ORDEM_GRUPOS, Permissao
from app.modules.pessoas import service
from app.modules.pessoas.schemas import (
    PermissaoGrupo,
    PermissaoItem,
    PessoaCreate,
    PessoaRead,
    PessoaUpdate,
    RoleCreate,
    RolePermissoesUpdate,
    RoleRead,
    RoleUpdate,
    UsuarioCreate,
    UsuarioRead,
    UsuarioSenhaReset,
    UsuarioUpdate,
)

router = APIRouter(tags=["Pessoas"])


# ── Catálogo de permissões ───────────────────────────────────────────────────

@router.get("/permissoes", response_model=list[PermissaoGrupo], tags=["Acessos & Permissões"])
def listar_permissoes(
    _user: CurrentUser = Depends(require_permission(Permissao.PAPEIS_GERENCIAR)),
):
    """Lista as permissões que existem no sistema, agrupadas por módulo.

    É a fonte usada pela tela de papéis: o catálogo vive no código do backend,
    então o frontend nunca precisa repetir essa lista.
    """
    por_grupo: dict[str, list[PermissaoItem]] = {}
    for permissao, meta in CATALOGO.items():
        por_grupo.setdefault(meta.grupo, []).append(
            PermissaoItem(chave=permissao.value, rotulo=meta.rotulo, descricao=meta.descricao)
        )

    ordenados = sorted(por_grupo, key=lambda g: ORDEM_GRUPOS.index(g) if g in ORDEM_GRUPOS else 999)
    return [PermissaoGrupo(grupo=g, permissoes=por_grupo[g]) for g in ordenados]


# ── Roles ────────────────────────────────────────────────────────────────────

@router.get("/roles", response_model=list[RoleRead])
def list_roles(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_LER)),
):
    return service.list_roles(db)


@router.get("/roles/{role_id}", response_model=RoleRead)
def get_role(
    role_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_LER)),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Papel nao encontrado")
    return service.role_read(db, role)


@router.post("/roles", response_model=RoleRead, status_code=status.HTTP_201_CREATED)
def create_role(
    body: RoleCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PAPEIS_GERENCIAR)),
):
    return service.create_role(db, body)


@router.put("/roles/{role_id}", response_model=RoleRead)
def update_role(
    role_id: int,
    body: RoleUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PAPEIS_GERENCIAR)),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Papel nao encontrado")
    return service.update_role(db, role, body)


@router.put("/roles/{role_id}/permissoes", response_model=RoleRead)
def set_role_permissoes(
    role_id: int,
    body: RolePermissoesUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PAPEIS_GERENCIAR)),
):
    """Substitui o conjunto de permissões de um papel (envie a lista completa)."""
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Papel nao encontrado")
    return service.set_role_permissoes(db, role, body.permissoes)


@router.delete("/roles/{role_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_role(
    role_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PAPEIS_GERENCIAR)),
):
    role = service.get_role(db, role_id)
    if role is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Papel nao encontrado")
    service.delete_role(db, role)


# ── Pessoas ──────────────────────────────────────────────────────────────────

def _garantir_pode_atribuir_papel(acesso: AcessoUsuario) -> None:
    """Evita escalada de privilégio: definir o papel de alguém (inclusive o próprio)
    é exclusivo de quem gerencia papéis. Quem só edita pessoas mexe nos dados
    cadastrais, nunca no nível de acesso."""
    if not acesso.pode(Permissao.PAPEIS_GERENCIAR):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Somente quem gerencia papéis pode definir o papel de acesso de um colaborador.",
        )


@router.get("/pessoas", response_model=list[PessoaRead])
def list_pessoas(
    resposta: Response,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    busca: str | None = Query(None, description="Nome, e-mail, cidade, bairro, CPF/CNPJ ou telefone"),
    tipo: str | None = Query(None, description="Filtrar por 'cliente', 'fornecedor' ou 'colaborador'"),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_LER)),
):
    """O total de registros filtrados vai no cabeçalho X-Total-Count."""
    return pagina(db, service.query_pessoas(busca, tipo), resposta, skip, limit)


@router.get("/pessoas/{pessoa_id}", response_model=PessoaRead)
def get_pessoa(
    pessoa_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_LER)),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    return pessoa


@router.post("/pessoas", response_model=PessoaRead, status_code=status.HTTP_201_CREATED)
def create_pessoa(
    body: PessoaCreate,
    db: Session = Depends(get_tenant_session),
    acesso: AcessoUsuario = Depends(get_current_access),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_CRIAR)),
):
    if body.role_id is not None:
        _garantir_pode_atribuir_papel(acesso)
    return service.create_pessoa(db, body)


@router.put("/pessoas/{pessoa_id}", response_model=PessoaRead)
def update_pessoa(
    pessoa_id: int,
    body: PessoaUpdate,
    db: Session = Depends(get_tenant_session),
    acesso: AcessoUsuario = Depends(get_current_access),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_EDITAR)),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    # O formulário reenvia o role_id atual junto com os demais campos: só barra
    # quando o valor realmente muda, senão quem edita um telefone levaria 403.
    campos = body.model_dump(exclude_unset=True)
    if "role_id" in campos and campos["role_id"] != pessoa.role_id:
        _garantir_pode_atribuir_papel(acesso)
    return service.update_pessoa(db, pessoa, body)


@router.delete("/pessoas/{pessoa_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pessoa(
    pessoa_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.PESSOAS_EXCLUIR)),
):
    pessoa = service.get_pessoa(db, pessoa_id)
    if pessoa is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pessoa nao encontrada")
    service.delete_pessoa(db, pessoa)


# ── Usuarios (acesso ao sistema) ─────────────────────────────────────────────

@router.get("/usuarios", response_model=list[UsuarioRead], tags=["Acessos & Permissões"])
def list_usuarios(
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_LER)),
):
    return service.list_usuarios(db, skip, limit)


@router.get("/usuarios/{usuario_id}", response_model=UsuarioRead, tags=["Acessos & Permissões"])
def get_usuario(
    usuario_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_LER)),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    return usuario


@router.post(
    "/usuarios",
    response_model=UsuarioRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Acessos & Permissões"],
)
def create_usuario(
    body: UsuarioCreate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_GERENCIAR)),
):
    """Cria o login de um funcionário com senha definida pelo administrador.

    O funcionário é obrigado a trocar a senha no primeiro acesso.
    """
    return service.create_usuario(db, body)


@router.put("/usuarios/{usuario_id}", response_model=UsuarioRead, tags=["Acessos & Permissões"])
def update_usuario(
    usuario_id: int,
    body: UsuarioUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_GERENCIAR)),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    return service.update_usuario(db, usuario, body)


@router.post(
    "/usuarios/{usuario_id}/redefinir-senha",
    response_model=UsuarioRead,
    tags=["Acessos & Permissões"],
)
def redefinir_senha_usuario(
    usuario_id: int,
    body: UsuarioSenhaReset,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_GERENCIAR)),
):
    """Define uma senha temporária para o funcionário, que deverá trocá-la no próximo acesso."""
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    return service.resetar_senha(db, usuario, body.nova_senha)


@router.delete(
    "/usuarios/{usuario_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Acessos & Permissões"],
)
def delete_usuario(
    usuario_id: int,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.USUARIOS_GERENCIAR)),
):
    usuario = service.get_usuario(db, usuario_id)
    if usuario is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuario nao encontrado")
    service.delete_usuario(db, usuario)
