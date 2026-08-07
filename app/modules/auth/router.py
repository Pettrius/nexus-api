import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.catalog import service as catalog_service
from app.core.security import decode_token
from app.database.catalog import get_catalog_session
from app.database.tenant import get_tenant_sessionmaker
from app.modules.auth import service as auth_service
from app.modules.auth.schemas import LoginRequest, RefreshRequest, TokenResponse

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
    finally:
        tenant_session.close()

    # ── Gerar tokens ─────────────────────────────────────────────────────
    return auth_service.build_tokens(
        user_id=usuario.id,
        tenant_id=tenant.id,
        role_id=pessoa.role_id if pessoa else None,
    )


@router.post("/refresh", response_model=TokenResponse)
def refresh(body: RefreshRequest):
    """Emite um novo par de tokens a partir de um refresh_token válido."""
    try:
        payload = decode_token(body.refresh_token)
    except jwt.PyJWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Refresh token inválido ou expirado",
        )

    if payload.get("type") != "refresh":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token fornecido não é um refresh token",
        )

    return auth_service.build_tokens(
        user_id=int(payload["sub"]),
        tenant_id=payload["tenant_id"],
        role_id=payload.get("role_id"),
    )
