import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.validators import (
    limpar_numeros,
    validar_cep,
    validar_cpf_cnpj,
    validar_telefone,
)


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

    # Endereço
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = None

    is_cliente: bool = False
    is_fornecedor: bool = False
    is_funcionario: bool = False
    role_id: int | None = None

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str) -> str:
        v_limpo = v.strip()
        if not v_limpo:
            raise ValueError("O nome completo / razão social é obrigatório.")
        return v_limpo

    @field_validator("cpf_cnpj")
    @classmethod
    def validar_documento(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_cpf_cnpj(v_limpo):
            raise ValueError("CPF ou CNPJ inválido. Digite 11 dígitos para CPF ou 14 dígitos para CNPJ válidos.")
        # Retorna apenas dígitos normalizados para o banco
        return limpar_numeros(v_limpo)

    @field_validator("telefone")
    @classmethod
    def validar_campo_telefone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_telefone(v_limpo):
            raise ValueError("Telefone inválido. Informe um número com DDD válido (10 ou 11 dígitos).")
        return limpar_numeros(v_limpo)

    @field_validator("email")
    @classmethod
    def validar_campo_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v_limpo):
            raise ValueError("E-mail em formato inválido.")
        return v_limpo.lower()

    @field_validator("cep")
    @classmethod
    def validar_campo_cep(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_cep(v_limpo):
            raise ValueError("CEP inválido. Deve conter 8 dígitos numéricos.")
        return limpar_numeros(v_limpo)

    @field_validator("logradouro", "numero", "complemento", "bairro", "cidade")
    @classmethod
    def normalizar_texto_opcional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        return v_limpo if v_limpo else None

    @field_validator("uf")
    @classmethod
    def validar_campo_uf(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip().upper()
        if not v_limpo:
            return None
        if len(v_limpo) != 2:
            raise ValueError("UF deve conter exatamente 2 caracteres (ex: SP, MG, RJ).")
        return v_limpo


class PessoaCreate(PessoaBase):
    pass


class PessoaUpdate(BaseModel):
    nome: str | None = None
    cpf_cnpj: str | None = None
    email: str | None = None
    telefone: str | None = None

    # Endereço
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    uf: str | None = None

    is_cliente: bool | None = None
    is_fornecedor: bool | None = None
    is_funcionario: bool | None = None
    role_id: int | None = None
    ativo: bool | None = None

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            raise ValueError("O nome completo não pode ficar vazio.")
        return v_limpo

    @field_validator("cpf_cnpj")
    @classmethod
    def validar_documento(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_cpf_cnpj(v_limpo):
            raise ValueError("CPF ou CNPJ inválido. Digite 11 dígitos para CPF ou 14 dígitos para CNPJ válidos.")
        return limpar_numeros(v_limpo)

    @field_validator("telefone")
    @classmethod
    def validar_campo_telefone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_telefone(v_limpo):
            raise ValueError("Telefone inválido. Informe um número com DDD válido (10 ou 11 dígitos).")
        return limpar_numeros(v_limpo)

    @field_validator("email")
    @classmethod
    def validar_campo_email(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v_limpo):
            raise ValueError("E-mail em formato inválido.")
        return v_limpo.lower()

    @field_validator("cep")
    @classmethod
    def validar_campo_cep(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            return None
        if not validar_cep(v_limpo):
            raise ValueError("CEP inválido. Deve conter 8 dígitos numéricos.")
        return limpar_numeros(v_limpo)

    @field_validator("logradouro", "numero", "complemento", "bairro", "cidade")
    @classmethod
    def normalizar_texto_opcional(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        return v_limpo if v_limpo else None

    @field_validator("uf")
    @classmethod
    def validar_campo_uf(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip().upper()
        if not v_limpo:
            return None
        if len(v_limpo) != 2:
            raise ValueError("UF deve conter exatamente 2 caracteres (ex: SP, MG, RJ).")
        return v_limpo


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
