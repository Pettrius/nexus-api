from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import create_access_token, create_refresh_token, hash_password, verify_password
from app.modules.auth.schemas import TokenResponse
from app.modules.pessoas.models import Pessoa, Usuario


def authenticate_user(db: Session, email: str, senha: str) -> tuple[Usuario, Pessoa] | None:
    """Valida credenciais no banco do tenant.

    Retorna (usuario, pessoa) se o login for válido, ou None caso contrário.
    """
    usuario = db.scalar(
        select(Usuario).where(Usuario.email == email.strip().lower())
    )
    if usuario is None or not usuario.ativo:
        return None

    if not verify_password(senha, usuario.senha_hash):
        return None

    pessoa = db.get(Pessoa, usuario.pessoa_id)
    # Funcionário desligado (cadastro inativo) não entra, mesmo com login ativo.
    if pessoa is not None and not pessoa.ativo:
        return None

    usuario.ultimo_login = datetime.now()
    db.commit()

    return usuario, pessoa


def get_usuario_ativo(db: Session, usuario_id: int) -> Usuario | None:
    """Usado no refresh: confirma que o acesso continua válido antes de emitir tokens."""
    usuario = db.get(Usuario, usuario_id)
    if usuario is None or not usuario.ativo:
        return None
    pessoa = db.get(Pessoa, usuario.pessoa_id)
    if pessoa is not None and not pessoa.ativo:
        return None
    return usuario


def alterar_senha(db: Session, usuario: Usuario, senha_atual: str, nova_senha: str) -> bool:
    """Troca a senha do próprio usuário. Retorna False se a senha atual não confere."""
    if not verify_password(senha_atual, usuario.senha_hash):
        return False
    usuario.senha_hash = hash_password(nova_senha)
    usuario.deve_trocar_senha = False
    db.commit()
    return True


def build_tokens(
    user_id: int,
    tenant_id: int,
    role_id: int | None,
    deve_trocar_senha: bool = False,
) -> TokenResponse:
    """Gera par de tokens JWT (access + refresh) para o usuário autenticado."""
    payload = {
        "sub": str(user_id),
        "tenant_id": tenant_id,
        "role_id": role_id,
    }
    return TokenResponse(
        access_token=create_access_token(payload),
        refresh_token=create_refresh_token(payload),
        deve_trocar_senha=deve_trocar_senha,
    )
