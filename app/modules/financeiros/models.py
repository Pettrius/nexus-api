from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import Boolean, Date, DateTime, Enum, ForeignKey, Integer, Numeric, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.tenant import TenantBase
from app.modules.pessoas.models import Pessoa


class FormaPagamento(TenantBase):
    __tablename__ = "formas_pagamento"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(50), nullable=False)
    taxa_percentual: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    taxa_fixa: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # Dias até o recebimento da 1ª parcela (0 = à vista).
    dias_recebimento: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # Parcelamento do repasse: 4 parcelas a cada 30 dias, por exemplo.
    numero_parcelas: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    intervalo_dias: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class CategoriaFinanceira(TenantBase):
    __tablename__ = "categorias_financeiras"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(100), nullable=False)
    tipo: Mapped[str] = mapped_column(Enum("receita", "despesa", name="tipo_categoria"), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    # Compra de mercadoria para revenda. Não é despesa do resultado: o custo do
    # que foi vendido já entra pelo CMV, e contar as duas coisas debitaria a
    # mesma mercadoria duas vezes do lucro.
    custo_mercadoria: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("0"),
    )


class FinanceiroTitulo(TenantBase):
    __tablename__ = "financeiro_titulos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    tipo: Mapped[str] = mapped_column(Enum("receita", "despesa", name="tipo_titulo"), nullable=False)
    descricao: Mapped[str | None] = mapped_column(String(200))
    categoria_id: Mapped[int | None] = mapped_column(ForeignKey("categorias_financeiras.id"), index=True)
    valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    data_vencimento: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    data_pagamento: Mapped[date | None] = mapped_column(Date)
    # "atrasado" não existe como estado gravado: um título vencido continua
    # "pendente" e o vencimento é calculado pela data. Ter o estado no banco
    # deixava esses títulos fora dos totais (nem pendentes, nem pagos).
    status: Mapped[str] = mapped_column(
        Enum("pendente", "pago", "cancelado", name="status_titulo"),
        nullable=False, default="pendente", index=True,
    )
    forma_pagamento_id: Mapped[int | None] = mapped_column(ForeignKey("formas_pagamento.id"), index=True)
    pessoa_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"), index=True)
    venda_id: Mapped[int | None] = mapped_column(ForeignKey("vendas.id"), index=True)
    observacoes: Mapped[str | None] = mapped_column(Text)
    data_criacao: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    # selectin: uma consulta extra por página, em vez de uma por linha. Só
    # leitura — os vínculos continuam sendo gravados pelo id.
    pessoa: Mapped[Pessoa | None] = relationship(lazy="selectin", viewonly=True)
    categoria: Mapped["CategoriaFinanceira | None"] = relationship(lazy="selectin", viewonly=True)

    @property
    def pessoa_nome(self) -> str | None:
        return self.pessoa.nome if self.pessoa else None

    @property
    def categoria_nome(self) -> str | None:
        return self.categoria.nome if self.categoria else None
