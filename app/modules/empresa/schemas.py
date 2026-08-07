from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class EmpresaBase(BaseModel):
    nome: str
    telefone: str | None = None
    email: str | None = None
    logradouro: str | None = None
    cidade: str | None = None
    estado: str | None = Field(None, max_length=2, description="UF do estado (ex: SP, MG, RJ)")
    cep: str | None = Field(None, max_length=10)
    logo_url: str | None = None


class EmpresaCreate(EmpresaBase):
    pass


class EmpresaUpdate(BaseModel):
    """Todos os campos opcionais para atualização parcial."""
    nome: str | None = None
    telefone: str | None = None
    email: str | None = None
    logradouro: str | None = None
    cidade: str | None = None
    estado: str | None = Field(None, max_length=2, description="UF do estado (ex: SP, MG, RJ)")
    cep: str | None = Field(None, max_length=10)
    logo_url: str | None = None



class EmpresaRead(EmpresaBase):
    model_config = ConfigDict(from_attributes=True)

    id: int
    data_cadastro: datetime
