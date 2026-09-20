from datetime import datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

# ── Produto ──────────────────────────────────────────────────────────────────

class ProdutoBase(BaseModel):
    nome: str
    descricao: str | None = None
    codigo_barras: str | None = None
    sku: str | None = None
    unidade_medida: str = "un"
    preco_custo: Decimal = Decimal("0")
    preco_venda: Decimal = Decimal("0")
    estoque_minimo: Decimal = Decimal("0")
    fornecedor_id: int | None = None


class ProdutoCreate(ProdutoBase):
    pass


class ProdutoUpdate(BaseModel):
    nome: str | None = None
    descricao: str | None = None
    codigo_barras: str | None = None
    sku: str | None = None
    unidade_medida: str | None = None
    preco_custo: Decimal | None = None
    preco_venda: Decimal | None = None
    estoque_minimo: Decimal | None = None
    fornecedor_id: int | None = None
    ativo: bool | None = None


class ProdutoRead(ProdutoBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    saldo_atual: Decimal
    ativo: bool
    data_cadastro: datetime


# ── ProdutoFornecedor ────────────────────────────────────────────────────────

class ProdutoFornecedorBase(BaseModel):
    produto_id: int
    fornecedor_id: int
    preco_custo: Decimal | None = None
    prazo_entrega: int | None = None
    observacoes: str | None = None


class ProdutoFornecedorCreate(ProdutoFornecedorBase):
    pass


class ProdutoFornecedorRead(ProdutoFornecedorBase):
    model_config = ConfigDict(from_attributes=True)
    id: int


# ── MovimentacaoEstoque ──────────────────────────────────────────────────────

class MovimentacaoCreate(BaseModel):
    produto_id: int
    tipo_movimentacao: Literal["entrada", "saida"]
    # Sempre positiva: o sentido vem do tipo. Uma "saída" negativa aumentaria o
    # saldo e passaria por cima da validação de estoque.
    quantidade: Decimal = Field(..., gt=0)
    preco_unitario: Decimal | None = Field(None, ge=0)
    motivo: str
    referencia_tipo: str | None = None
    referencia_id: int | None = None


class MovimentacaoRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    produto_id: int
    usuario_id: int | None
    tipo_movimentacao: str
    quantidade: Decimal
    preco_unitario: Decimal | None
    motivo: str
    referencia_tipo: str | None
    referencia_id: int | None
    data_movimentacao: datetime
