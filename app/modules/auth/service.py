from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, create_refresh_token, verify_password
from app.modules.auth.schemas import TokenResponse
from app.modules.pessoas.models import Pessoa, Usuario


def authenticate_user(db: Session, email: str, senha: str) -> tuple[Usuario, Pessoa] | None:
    """Valida credenciais no banco do tenant.

    Retorna (usuario, pessoa) se o login for válido, ou None caso contrário.
    """
    usuario = db.scalar(
        select(Usuario).where(Usuario.email == email)
    )
    if usuario is None or not usuario.ativo:
        return None

    if not verify_password(senha, usuario.senha_hash):
        return None

    pessoa = db.get(Pessoa, usuario.pessoa_id)
    return usuario, pessoa


def build_tokens(user_id: int, tenant_id: int, role_id: int | None) -> TokenResponse:
    """Gera par de tokens JWT (access + refresh) para o usuário autenticado."""
    payload = {
        "sub": str(user_id),
        "tenant_id": tenant_id,
        "role_id": role_id,
    }
    return TokenResponse(
        access_token=create_access_token(payload),
        refresh_token=create_refresh_token(payload),
    )
