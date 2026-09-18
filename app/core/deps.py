from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy.orm import Session

from app.catalog import service as catalog_service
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
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Token inválido ou expirado",
            headers={"WWW-Authenticate": "Bearer"},
        )
    if payload.get("type") != expected_type:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Tipo de token inválido",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return payload


def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security_scheme)) -> CurrentUser:
    # Identidade vem das claims do token — sem consultar o banco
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
    try:
        yield db
    finally:
        db.close()


def require_super_tenant(
    user: CurrentUser = Depends(get_current_user),
    catalog: Session = Depends(get_catalog_session),
) -> CurrentUser:
    """Garante que a requisição partiu do super tenant ('demo')."""
    tenant = catalog_service.get_tenant_by_id(catalog, user.tenant_id)
    if tenant is None or tenant.identificador.lower() != "demo":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Acesso restrito ao super administrador da plataforma (tenant demo).",
        )
    return user
