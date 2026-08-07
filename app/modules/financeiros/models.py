from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (Boolean, Date, DateTime, Enum, ForeignKey, Integer,
                        Numeric, String, Text, func)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.tenant import TenantBase


class FormaPagamento(TenantBase):
    __tablename__ = "formas_pagamento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(50), nullable=False)
    taxa_percentual: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    taxa_fixa: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    dias_recebimento: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CategoriaFinanceira(TenantBase):
    __tablename__ = "categorias_financeiras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo: Mapped[str] = mapped_column(Enum("receita", "despesa", name="tipo_categoria"), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)


class FinanceiroTitulo(TenantBase):
    __tablename__ = "financeiro_titulos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(Enum("receita", "despesa", name="tipo_titulo"), nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(200))
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categorias_financeiras.id"), index=True)
    valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    data_vencimento: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_pagamento: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(
        Enum("pendente", "pago", "atrasado", "cancelado", name="status_titulo"),
        nullable=False, default="pendente", index=True,
    )
    forma_pagamento_id: Mapped[int | None] = mapped_column(ForeignKey("formas_pagamento.id"), index=True)
    pessoa_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"), index=True)
    venda_id: Mapped[int | None] = mapped_column(ForeignKey("vendas.id"), index=True)
    observacoes: Mapped[str | None] = mapped_column(Text)
    data_criacao: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())