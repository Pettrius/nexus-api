from datetime import date
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.modules.financeiros.schemas import TituloRead
from app.modules.vendas.schemas import VendaRead


class Periodo(BaseModel):
    inicio: date | None
    fim: date | None


class IndicadoresVendas(BaseModel):
    """Vendas concluídas no período."""

    quantidade: int
    faturamento_bruto: Decimal
    descontos: Decimal
    taxas: Decimal
    faturamento_liquido: Decimal
    ticket_medio: Decimal


class Resultado(BaseModel):
    """Demonstrativo do período: receita líquida - CMV - despesas operacionais."""

    custo_mercadorias: Decimal
    lucro_bruto: Decimal
    despesas_operacionais: Decimal
    lucro_liquido: Decimal
    margem_percentual: Decimal


class ContasAPagar(BaseModel):
    """Despesas em aberto com vencimento até o fim do período, atrasadas inclusive."""

    total: Decimal
    quantidade: int
    vencidas: int
    proximas: list[TituloRead]


class ProdutoCritico(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    nome: str
    sku: str
    saldo_atual: Decimal
    estoque_minimo: Decimal
    unidade_medida: str


class EstoqueCritico(BaseModel):
    quantidade: int
    produtos: list[ProdutoCritico]


class ResumoDashboard(BaseModel):
    """Seções sem permissão de leitura vêm como null — a tela as esconde."""

    periodo: Periodo
    vendas: IndicadoresVendas
    ultimas_vendas: list[VendaRead]
    resultado: Resultado | None
    contas_a_pagar: ContasAPagar | None
    estoque_critico: EstoqueCritico | None
