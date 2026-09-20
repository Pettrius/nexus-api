from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TenantBase(BaseModel):
    identificador: str
    nome: str
    db_host: str = "localhost"
    db_port: int = 3306
    db_name: str


class TenantCreate(TenantBase):
    db_user: str | None = None
    db_senha: str | None = None  # senha em claro na entrada; é cifrada antes de salvar


class TenantRead(BaseModel):
    # Nunca expõe credenciais de conexão
    model_config = ConfigDict(from_attributes=True)

    id: int
    identificador: str
    nome: str
    db_host: str
    db_port: int
    db_name: str
    ativo: bool
    is_platform_admin: bool = False
    data_criacao: datetime


class TenantStatusUpdate(BaseModel):
    ativo: bool


class TenantProvisionRequest(BaseModel):
    nome_empresa: str
    identificador: str
    admin_nome: str
    admin_email: str
    admin_senha: str
    telefone: str | None = None


class TenantProvisionResponse(BaseModel):
    tenant: TenantRead
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
