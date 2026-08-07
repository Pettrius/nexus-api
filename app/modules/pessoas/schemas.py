from datetime import datetime

from pydantic import BaseModel, ConfigDict


# ── Role ─────────────────────────────────────────────────────────────────────

class RoleBase(BaseModel):
    nome: str
    descricao: str | None = None


class RoleCreate(RoleBase):
    pass


class RoleUpdate(BaseModel):
    nome: str | None = None
    descricao: str | None = None


class RoleRead(RoleBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ── Pessoa ───────────────────────────────────────────────────────────────────

class PessoaBase(BaseModel):
    nome: str
    cpf_cnpj: str | None = None
    email: str | None = None
    telefone: str | None = None
    is_cliente: bool = False
    is_fornecedor: bool = False
    is_funcionario: bool = False
    role_id: int | None = None


class PessoaCreate(PessoaBase):
    pass


class PessoaUpdate(BaseModel):
    nome: str | None = None
    cpf_cnpj: str | None = None
    email: str | None = None
    telefone: str | None = None
    is_cliente: bool | None = None
    is_fornecedor: bool | None = None
    is_funcionario: bool | None = None
    role_id: int | None = None
    ativo: bool | None = None


class PessoaRead(PessoaBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ativo: bool
    data_cadastro: datetime


# ── Usuario ──────────────────────────────────────────────────────────────────

class UsuarioCreate(BaseModel):
    pessoa_id: int
    email: str
    senha: str  # em claro na entrada; hasheada antes de salvar


class UsuarioUpdate(BaseModel):
    email: str | None = None
    senha: str | None = None
    ativo: bool | None = None


class UsuarioRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    pessoa_id: int
    email: str
    ativo: bool
    ultimo_login: datetime | None
    data_cadastro: datetime
