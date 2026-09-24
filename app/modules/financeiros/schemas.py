from datetime import date, datetime
from decimal import Decimal
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

# ── FormaPagamento ───────────────────────────────────────────────────────────

class FormaPagamentoBase(BaseModel):
    nome: str
    taxa_percentual: Decimal = Decimal("0")
    taxa_fixa: Decimal = Decimal("0")
    # Dias até o recebimento da 1ª parcela (0 = à vista, como dinheiro e PIX).
    dias_recebimento: int = Field(0, ge=0, le=365)
    # Parcelamento: em quantas vezes a operadora repassa o valor.
    numero_parcelas: int = Field(1, ge=1, le=36)
    # Dias entre uma parcela e a seguinte (ignorado quando há 1 parcela).
    intervalo_dias: int = Field(30, ge=1, le=365)


class FormaPagamentoCreate(FormaPagamentoBase):
    pass


class FormaPagamentoUpdate(BaseModel):
    nome: str | None = None
    taxa_percentual: Decimal | None = None
    taxa_fixa: Decimal | None = None
    dias_recebimento: int | None = Field(None, ge=0, le=365)
    numero_parcelas: int | None = Field(None, ge=1, le=36)
    intervalo_dias: int | None = Field(None, ge=1, le=365)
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
    # Só vale para despesa: compra de mercadoria para revenda (entra no CMV).
    custo_mercadoria: bool = False


class CategoriaCreate(CategoriaBase):
    pass


class CategoriaUpdate(BaseModel):
    nome: str | None = None
    tipo: Literal["receita", "despesa"] | None = None
    descricao: str | None = None
    custo_mercadoria: bool | None = None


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
    # Permite lançar um título já liquidado (a tela oferece "Status inicial: pago").
    status: Literal["pendente", "pago"] = "pendente"
    data_pagamento: date | None = None

    @model_validator(mode="after")
    def coerente_com_o_status(self):
        if self.status == "pago" and self.data_pagamento is None:
            # Sem data informada, considera liquidado no vencimento.
            self.data_pagamento = self.data_vencimento
        elif self.status == "pendente":
            self.data_pagamento = None
        return self


class TituloUpdate(BaseModel):
    descricao: str | None = None
    categoria_id: int | None = None
    valor: Decimal | None = None
    data_vencimento: date | None = None
    data_pagamento: date | None = None
    status: Literal["pendente", "pago", "cancelado"] | None = None
    forma_pagamento_id: int | None = None
    observacoes: str | None = None


class TituloRead(TituloBase):
    model_config = ConfigDict(from_attributes=True)
    id: int
    data_pagamento: date | None
    status: str
    data_criacao: datetime
    # Resolvidos no banco: a tela não precisa carregar todas as pessoas e
    # categorias para montar a listagem.
    pessoa_nome: str | None = None
    categoria_nome: str | None = None


# ── Resumo financeiro (KPIs) ─────────────────────────────────────────────────

class ResumoFinanceiro(BaseModel):
    """Totais calculados no banco, sobre TODOS os títulos.

    Antes a tela somava apenas os 200 títulos que conseguia carregar, então os
    valores ficavam errados assim que a empresa passava desse volume.
    """
    total_a_receber: Decimal
    quantidade_a_receber: int
    total_a_pagar: Decimal
    quantidade_a_pagar: int
    saldo_previsto: Decimal

    total_recebido: Decimal
    total_pago: Decimal
    saldo_realizado: Decimal

    total_vencido_a_receber: Decimal
    total_vencido_a_pagar: Decimal
    quantidade_vencidos: int
