import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.catalog import service as catalog_service
from app.core.authz import AcessoUsuario
from app.core.deps import CurrentUser, get_current_access, get_current_user, get_tenant_session
from app.core.security import decode_token
from app.database.catalog import get_catalog_session
from app.database.tenant import get_tenant_sessionmaker
from app.modules.auth import service as auth_service
from app.modules.auth.schemas import (
    AlterarSenhaRequest,
    LoginRequest,
    MeResponse,
    RefreshRequest,
    RoleResumo,
    TokenResponse,
)
from app.modules.pessoas.models import Pessoa, Usuario

router = APIRouter(prefix="/auth", tags=["Autenticação"])


@router.post("/login", response_model=TokenResponse)
def login(body: LoginRequest, catalog: Session = Depends(get_catalog_session)):
    """Autentica o usuário no contexto do seu tenant.

    1. Resolve o tenant pelo identificador (banco catálogo).
    2. Abre sessão no banco do tenant.
    3. Valida email + senha.
    4. Retorna par de tokens JWT.
    """
    # ── Resolver tenant ──────────────────────────────────────────────────
    tenant = catalog_service.get_tenant_by_identificador(catalog, body.identificador)
    if tenant is None or not tenant.ativo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Identificador de empresa inválido ou inativo",
        )

    # ── Autenticar no banco do tenant ────────────────────────────────────
    tenant_session = get_tenant_sessionmaker(tenant)()
    try:
        result = auth_service.authenticate_user(tenant_session, body.email, body.senha)
        if result is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Email ou senha incorretos",
            )
        usuario, pessoa = result
        deve_trocar_senha = usuario.deve_trocar_senha
        usuario_id = usuario.id
        role_id = pessoa.role_id if pessoa else None
    finally:
        tenant_session.close()

    # ── Gerar tokens ─────────────────────────────────────────────────────
    return auth_service.build_tokens(
        user_id=usuario_id,
        tenant_id=tenant.id,
        role_id=role_id,
        deve_trocar_senha=deve_trocar_senha,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest, catalog: Session = Depends(get_catalog_session)):
    """Emite um novo par de tokens a partir de um refresh_token válido.

    Revalida empresa e usuário no banco: bloquear um acesso passa a valer na hora,
    e não só quando o refresh token expirar.
    """
    try:
        payload = decode_token(body.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido ou expirado",
        ) from None

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token fornecido não é um refresh token",
        )

    tenant = catalog_service.get_tenant_by_id(catalog, payload["tenant_id"])
    if tenant is None or not tenant.ativo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empresa indisponível ou suspensa",
        )

    tenant_session = get_tenant_sessionmaker(tenant)()
    try:
        usuario = auth_service.get_usuario_ativo(tenant_session, int(payload["sub"]))
        if usuario is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Acesso revogado. Procure o administrador da empresa.",
            )
        pessoa = tenant_session.get(Pessoa, usuario.pessoa_id)
        return auth_service.build_tokens(
            user_id=usuario.id,
            tenant_id=tenant.id,
            role_id=pessoa.role_id if pessoa else None,
            deve_trocar_senha=usuario.deve_trocar_senha,
        )
    finally:
        tenant_session.close()


@router.get("/me", response_model=MeResponse)
def me(
    user: CurrentUser = Depends(get_current_user),
    acesso: AcessoUsuario = Depends(get_current_access),
    db: Session = Depends(get_tenant_session),
    catalog: Session = Depends(get_catalog_session),
):
    """Identidade, papel e permissões efetivas do usuário logado."""
    usuario = db.get(Usuario, user.id)
    if usuario is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Usuário não encontrado",
        )
    pessoa = db.get(Pessoa, usuario.pessoa_id)
    tenant = catalog_service.get_tenant_by_id(catalog, user.tenant_id)

    role = None
    if acesso.role_id is not None and acesso.role_nome is not None:
        role = RoleResumo(id=acesso.role_id, nome=acesso.role_nome, is_admin=acesso.is_admin)

    return MeResponse(
        id=usuario.id,
        email=usuario.email,
        nome=pessoa.nome if pessoa else None,
        pessoa_id=usuario.pessoa_id,
        tenant_id=tenant.id,
        tenant_identificador=tenant.identificador,
        tenant_nome=tenant.nome,
        is_platform_admin=tenant.is_platform_admin,
        role=role,
        permissoes=acesso.permissoes_efetivas(),
        deve_trocar_senha=usuario.deve_trocar_senha,
    )


@router.post("/alterar-senha", status_code=status.HTTP_204_NO_CONTENT)
def alterar_senha(
    body: AlterarSenhaRequest,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_tenant_session),
):
    """Troca a senha do próprio usuário (também usada na troca obrigatória do primeiro acesso)."""
    usuario = db.get(Usuario, user.id)
    if usuario is None or not usuario.ativo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acesso revogado. Procure o administrador da empresa.",
        )
    if body.senha_atual == body.nova_senha:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A nova senha deve ser diferente da atual.",
        )
    if not auth_service.alterar_senha(db, usuario, body.senha_atual, body.nova_senha):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A senha atual informada está incorreta.",
        )
