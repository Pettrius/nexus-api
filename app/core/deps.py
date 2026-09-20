from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.catalog import service as catalog_service
from app.core import authz
from app.core.authz import AcessoUsuario
from app.core.permissions import CATALOGO, Permissao
from app.core.security import decode_token
from app.database.catalog import get_catalog_session
from app.database.tenant import get_tenant_sessionmaker

security_scheme = HTTPBearer()


@dataclass
class CurrentUser:
    id: int
    tenant_id: int
    role_id: int | None = None


def _decode(token: str, expected_type: str = "access") -> dict:
    try:
        payload = decode_token(token)
    except jwt.PyJWTError:
        # `from None`: o detalhe do JWT não interessa ao cliente nem ao log.
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        ) from None
    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tipo de token inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security_scheme)) -> CurrentUser:
    # Identidade vem das claims do token — sem consultar o banco.
    # Atenção: o role_id daqui é apenas informativo (pode estar desatualizado);
    # a autorização sempre usa o papel lido do banco em get_current_access.
    p = _decode(credentials.credentials)
    return CurrentUser(id=int(p["sub"]), tenant_id=p["tenant_id"], role_id=p.get("role_id"))


def get_tenant_session(
    credentials: HTTPAuthorizationCredentials = Depends(security_scheme),
    catalog: Session = Depends(get_catalog_session),
):
    # Resolve o tenant pelo token e entrega a sessão já no banco da empresa
    p = _decode(credentials.credentials)
    tenant = catalog_service.get_tenant_by_id(catalog, p["tenant_id"])
    if tenant is None or not tenant.ativo:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Empresa indisponível")

    db = get_tenant_sessionmaker(tenant)()
    # Permite que a camada de serviço invalide o cache de permissões sem receber
    # o tenant_id em todas as assinaturas (ver app.core.authz).
    db.info["tenant_id"] = tenant.id
    try:
        yield db
    finally:
        db.close()


# ── Autorização por papel ────────────────────────────────────────────────────

def get_current_access(
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_tenant_session),
) -> AcessoUsuario:
    """Permissões efetivas do usuário, lidas do banco (com cache curto)."""
    acesso = authz.resolver_acesso(db, user.tenant_id, user.id)
    if not acesso.usuario_ativo:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Acesso revogado. Procure o administrador da empresa.",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return acesso


def require_permission(*permissoes: Permissao):
    """Dependency que exige todas as permissões informadas.

        @router.post("/vendas")
        def criar(_=Depends(require_permission(Permissao.VENDAS_CRIAR))): ...
    """

    def checker(
        user: CurrentUser = Depends(get_current_user),
        acesso: AcessoUsuario = Depends(get_current_access),
    ) -> CurrentUser:
        faltantes = [p for p in permissoes if not acesso.pode(p)]
        if faltantes:
            rotulos = ", ".join(
                CATALOGO[p].rotulo if p in CATALOGO else p.value for p in faltantes
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Seu perfil de acesso não permite esta ação ({rotulos}).",
            )
        return user

    return checker


def require_super_tenant(
    user: CurrentUser = Depends(get_current_user),
    catalog: Session = Depends(get_catalog_session),
) -> CurrentUser:
    """Garante que a requisição partiu do tenant administrador da plataforma."""
    tenant = catalog_service.get_tenant_by_id(catalog, user.tenant_id)
    if tenant is None or not tenant.ativo or not tenant.is_platform_admin:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito ao administrador da plataforma.",
        )
    return user
