from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict


# ── Venda ────────────────────────────────────────────────────────────────────

class ItemVendaInput(BaseModel):
    produto_id: int
    quantidade: Decimal
    preco_unitario: Decimal


class PagamentoVendaInput(BaseModel):
    forma_pagamento_id: int
    valor: Decimal


class VendaCreate(BaseModel):
    cliente_id: int | None = None
    vendedor_id: int | None = None
    percentual_desconto: Decimal = Decimal("0")
    status: Literal["prospecto", "concluida", "cancelada"] = "concluida"
    observacoes: str | None = None
    itens: list[ItemVendaInput]
    pagamentos: list[PagamentoVendaInput] = []


class VendaUpdate(BaseModel):
    cliente_id: int | None = None
    vendedor_id: int | None = None
    percentual_desconto: Decimal | None = None
    status: Literal["prospecto", "concluida", "cancelada"] | None = None
    observacoes: str | None = None
    itens: list[ItemVendaInput] | None = None
    pagamentos: list[PagamentoVendaInput] | None = None


class ItemVendaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    venda_id: int
    produto_id: int
    quantidade: Decimal
    preco_unitario: Decimal
    subtotal: Decimal


class VendaPagamentoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    venda_id: int
    forma_pagamento_id: int
    valor: Decimal
    valor_taxa: Decimal
    valor_liquido: Decimal


class VendaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    numero_venda: int | None
    cliente_id: int | None
    vendedor_id: int | None
    valor_sem_desconto: Decimal
    percentual_desconto: Decimal
    valor_com_desconto: Decimal
    valor_taxa_pagamento: Decimal
    valor_liquido: Decimal
    status: str
    observacoes: str | None
    data_venda: datetime
