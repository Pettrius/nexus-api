from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ── Venda ────────────────────────────────────────────────────────────────────

class ItemVendaInput(BaseModel):
    produto_id: int
    quantidade: Decimal = Field(..., gt=0, description="Quantidade vendida (maior que zero)")
    preco_unitario: Decimal = Field(..., ge=0, description="Preço unitário praticado")


class PagamentoVendaInput(BaseModel):
    forma_pagamento_id: int
    valor: Decimal = Field(..., gt=0, description="Valor do pagamento (maior que zero)")


class VendaCreate(BaseModel):
    cliente_id: int | None = None
    vendedor_id: int | None = None
    # Desconto: em % (padrão) ou em reais. O valor usado é o do tipo escolhido.
    desconto_tipo: Literal["percentual", "valor"] = "percentual"
    desconto_valor: Decimal = Field(Decimal("0"), ge=0)
    # Acima de 100% o valor da venda ficaria negativo.
    percentual_desconto: Decimal = Field(Decimal("0"), ge=0, le=100)
    status: Literal["prospecto", "concluida", "cancelada"] = "concluida"
    observacoes: str | None = None
    itens: list[ItemVendaInput]
    pagamentos: list[PagamentoVendaInput] = []


class VendaUpdate(BaseModel):
    cliente_id: int | None = None
    vendedor_id: int | None = None
    desconto_tipo: Literal["percentual", "valor"] | None = None
    desconto_valor: Decimal | None = Field(None, ge=0)
    percentual_desconto: Decimal | None = Field(None, ge=0, le=100)
    status: Literal["prospecto", "concluida", "cancelada"] | None = None
    observacoes: str | None = None
    itens: list[ItemVendaInput] | None = None
    pagamentos: list[PagamentoVendaInput] | None = None


class ItemVendaRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    venda_id: int
    # Resolvido no banco: a tela de detalhes não precisa carregar o catálogo
    # inteiro para escrever o nome do que foi vendido.
    produto_nome: str | None = None
    produto_sku: str | None = None
    produto_unidade: str | None = None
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
    desconto_tipo: str = "percentual"
    desconto_valor: Decimal = Decimal("0")
    percentual_desconto: Decimal
    valor_com_desconto: Decimal
    valor_taxa_pagamento: Decimal
    valor_liquido: Decimal
    status: str
    observacoes: str | None
    data_venda: datetime
    # Resolvidos no banco: a tela não precisa carregar todas as pessoas para
    # descobrir quem comprou.
    cliente_nome: str | None = None
    vendedor_nome: str | None = None
    itens: list[ItemVendaRead] = []
