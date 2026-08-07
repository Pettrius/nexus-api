from datetime import datetime

from pydantic import BaseModel, ConfigDict


class TenantBase(BaseModel):
    identificador: str
    nome: str
    db_host: str
    db_port: int = 3306
    db_name: str


class TenantCreate(TenantBase):
    db_user: str | None = None
    db_senha: str | None = None  # senha em claro na entrada; é cifrada antes de salvar


class TenantRead(TenantBase):
    # Nunca expõe credenciais de conexão
    model_config = ConfigDict(from_attributes=True)

    id: int
    ativo: bool
    data_criacao: datetime