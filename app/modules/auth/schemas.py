from pydantic import BaseModel, field_validator

from app.modules.pessoas.schemas import SENHA_MIN_CARACTERES


class LoginRequest(BaseModel):
    identificador: str          # código do tenant (ex.: "demo")
    email: str                  # email de login do usuário
    senha: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    # Senha definida por um administrador: o frontend deve exigir a troca agora.
    deve_trocar_senha: bool = False


class RefreshRequest(BaseModel):
    refresh_token: str


class AlterarSenhaRequest(BaseModel):
    senha_atual: str
    nova_senha: str

    @field_validator("nova_senha")
    @classmethod
    def validar_nova_senha(cls, v: str) -> str:
        if len(v) < SENHA_MIN_CARACTERES:
            raise ValueError(f"A nova senha deve ter no mínimo {SENHA_MIN_CARACTERES} caracteres.")
        if v.strip() != v:
            raise ValueError("A senha não pode começar ou terminar com espaços.")
        return v


class RoleResumo(BaseModel):
    id: int
    nome: str
    is_admin: bool


class MeResponse(BaseModel):
    """Identidade e permissões efetivas do usuário logado.

    O frontend usa `permissoes` apenas para esconder menus e botões — o bloqueio
    de verdade acontece no backend, em cada endpoint.
    """
    id: int
    email: str
    nome: str | None = None
    pessoa_id: int | None = None

    tenant_id: int
    tenant_identificador: str
    tenant_nome: str
    is_platform_admin: bool = False

    role: RoleResumo | None = None
    permissoes: list[str] = []
    deve_trocar_senha: bool = False
