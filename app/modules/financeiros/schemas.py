from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


# ── FormaPagamento ───────────────────────────────────────────────────────────

class FormaPagamentoBase(BaseModel):
    nome: str
    taxa_percentual: Decimal = Decimal("0")
    taxa_fixa: Decimal = Decimal("0")
    dias_recebimento: int = 0


class FormaPagamentoCreate(FormaPagamentoBase):
    pass


class FormaPagamentoUpdate(BaseModel):
    nome: str | None = None
    taxa_percentual: Decimal | None = None
    taxa_fixa: Decimal | None = None
    dias_recebimento: int | None = None
    ativo: bool | None = None


class FormaPagamentoRead(FormaPagamentoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    ativo: bool


# ── CategoriaFinanceira ─────────────────────────────────────────────────────

class CategoriaBase(BaseModel):
    nome: str
    tipo: Literal["receita", "despesa"]
    descricao: str | None = None


class CategoriaCreate(CategoriaBase):
    pass


class CategoriaUpdate(BaseModel):
    nome: str | None = None
    tipo: Literal["receita", "despesa"] | None = None
    descricao: str | None = None


class CategoriaRead(CategoriaBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ── FinanceiroTitulo ─────────────────────────────────────────────────────────

class TituloBase(BaseModel):
    tipo: Literal["receita", "despesa"]
    descricao: str | None = None
    categoria_id: int | None = None
    valor: Decimal
    data_vencimento: date
    forma_pagamento_id: int | None = None
    pessoa_id: int | None = None
    venda_id: int | None = None
    observacoes: str | None = None


class TituloCreate(TituloBase):
    pass


class TituloUpdate(BaseModel):
    descricao: str | None = None
    categoria_id: int | None = None
    valor: Decimal | None = None
    data_vencimento: date | None = None
    data_pagamento: date | None = None
    status: Literal["pendente", "pago", "atrasado", "cancelado"] | None = None
    forma_pagamento_id: int | None = None
    observacoes: str | None = None


class TituloRead(TituloBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    data_pagamento: date | None
    status: str
    data_criacao: datetime
