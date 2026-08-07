from pydantic import BaseModel, EmailStr


class LoginRequest(BaseModel):
    identificador: str          # código do tenant (ex.: "demo")
    email: str                  # email de login do usuário
    senha: str


class TokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"


class RefreshRequest(BaseModel):
    refresh_token: str
