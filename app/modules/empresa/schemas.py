import re
from datetime import datetime

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.validators import limpar_numeros, validar_cep, validar_cnpj, validar_telefone


def _texto_opcional(v: str | None) -> str | None:
    """Normaliza texto opcional: string vazia vira None (permite limpar o campo)."""
    if v is None:
        return None
    v_limpo = v.strip()
    return v_limpo or None


class _EmpresaCamposOpcionais(BaseModel):
    """Campos opcionais com validação compartilhada entre criação e edição."""

    razao_social: str | None = None
    cnpj: str | None = None
    telefone: str | None = None
    email: str | None = None
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    estado: str | None = None
    logo_url: str | None = None

    @field_validator("razao_social", "logradouro", "numero", "complemento", "bairro", "cidade", "logo_url")
    @classmethod
    def normalizar_texto(cls, v: str | None) -> str | None:
        return _texto_opcional(v)

    @field_validator("cnpj")
    @classmethod
    def validar_campo_cnpj(cls, v: str | None) -> str | None:
        v = _texto_opcional(v)
        if v is None:
            return None
        if not validar_cnpj(v):
            raise ValueError("CNPJ inválido. Confira os 14 dígitos.")
        return limpar_numeros(v)

    @field_validator("telefone")
    @classmethod
    def validar_campo_telefone(cls, v: str | None) -> str | None:
        v = _texto_opcional(v)
        if v is None:
            return None
        if not validar_telefone(v):
            raise ValueError("Telefone inválido. Informe um número com DDD (10 ou 11 dígitos).")
        return limpar_numeros(v)

    @field_validator("email")
    @classmethod
    def validar_campo_email(cls, v: str | None) -> str | None:
        v = _texto_opcional(v)
        if v is None:
            return None
        if not re.match(r"^[^\s@]+@[^\s@]+\.[^\s@]+$", v):
            raise ValueError("E-mail em formato inválido.")
        return v.lower()

    @field_validator("cep")
    @classmethod
    def validar_campo_cep(cls, v: str | None) -> str | None:
        v = _texto_opcional(v)
        if v is None:
            return None
        if not validar_cep(v):
            raise ValueError("CEP inválido. Deve conter 8 dígitos.")
        return limpar_numeros(v)

    @field_validator("estado")
    @classmethod
    def validar_campo_uf(cls, v: str | None) -> str | None:
        v = _texto_opcional(v)
        if v is None:
            return None
        v = v.upper()
        if not re.fullmatch(r"[A-Z]{2}", v):
            raise ValueError("UF deve conter 2 letras (ex: SP, MG, RJ).")
        return v


class EmpresaCreate(_EmpresaCamposOpcionais):
    nome: str

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str) -> str:
        v_limpo = v.strip()
        if not v_limpo:
            raise ValueError("O nome da empresa é obrigatório.")
        return v_limpo


class EmpresaUpdate(_EmpresaCamposOpcionais):
    """Todos os campos opcionais para atualização parcial."""
    nome: str | None = None

    @field_validator("nome")
    @classmethod
    def validar_nome(cls, v: str | None) -> str | None:
        if v is None:
            return None
        v_limpo = v.strip()
        if not v_limpo:
            raise ValueError("O nome da empresa não pode ficar vazio.")
        return v_limpo


class EmpresaRead(BaseModel):
    # Sem validadores: registros antigos podem ter formatos fora do padrão atual
    # e ainda assim precisam ser exibidos para que o usuário os corrija.
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    razao_social: str | None = None
    cnpj: str | None = None
    telefone: str | None = None
    email: str | None = None
    cep: str | None = None
    logradouro: str | None = None
    numero: str | None = None
    complemento: str | None = None
    bairro: str | None = None
    cidade: str | None = None
    estado: str | None = None
    logo_url: str | None = None
    data_cadastro: datetime
