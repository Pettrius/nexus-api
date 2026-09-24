from datetime import datetime
from decimal import Decimal

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, Numeric, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.tenant import TenantBase
from app.modules.pessoas.models import Pessoa
from app.modules.produtos.models import Produto


class Venda(TenantBase):
    __tablename__ = "vendas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    numero_venda: Mapped[int | None] = mapped_column(Integer, unique=True)
    cliente_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"), index=True)
    vendedor_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"), index=True)
    valor_sem_desconto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # Como o desconto foi informado pelo operador: em % ou em reais.
    desconto_tipo: Mapped[str] = mapped_column(
        Enum("percentual", "valor", name="tipo_desconto_venda"),
        nullable=False, default="percentual",
    )
    # Valor digitado quando o desconto é em reais (0 quando é percentual).
    desconto_valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    # Percentual efetivo — derivado quando o desconto é em reais, para relatórios
    # e telas continuarem tendo uma única referência.
    percentual_desconto: Mapped[Decimal] = mapped_column(Numeric(5, 2), nullable=False, default=0)
    valor_com_desconto: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    valor_taxa_pagamento: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    valor_liquido: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    status: Mapped[str] = mapped_column(
        Enum("prospecto", "concluida", "cancelada", name="status_venda"),
        nullable=False, default="prospecto", index=True,
    )
    observacoes: Mapped[str | None] = mapped_column(Text)
    data_venda: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)

    # selectin: uma consulta extra por página, em vez de uma por linha. Só
    # leitura — cliente e vendedor continuam sendo gravados pelo id.
    cliente: Mapped[Pessoa | None] = relationship(
        foreign_keys=[cliente_id], lazy="selectin", viewonly=True,
    )
    vendedor: Mapped[Pessoa | None] = relationship(
        foreign_keys=[vendedor_id], lazy="selectin", viewonly=True,
    )
    itens: Mapped[list["ItemVenda"]] = relationship(
        "ItemVenda", lazy="selectin", viewonly=True,
    )

    @property
    def cliente_nome(self) -> str | None:
        return self.cliente.nome if self.cliente else None

    @property
    def vendedor_nome(self) -> str | None:
        return self.vendedor.nome if self.vendedor else None


class VendaPagamento(TenantBase):
    __tablename__ = "vendas_pagamentos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    venda_id: Mapped[int] = mapped_column(ForeignKey("vendas.id"), nullable=False, index=True)
    forma_pagamento_id: Mapped[int] = mapped_column(ForeignKey("formas_pagamento.id"), nullable=False, index=True)
    valor: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    valor_taxa: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    valor_liquido: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)


class ItemVenda(TenantBase):
    __tablename__ = "itens_venda"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    venda_id: Mapped[int] = mapped_column(ForeignKey("vendas.id"), nullable=False, index=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False, index=True)
    quantidade: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    preco_unitario: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)
    subtotal: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False)

    produto: Mapped["Produto | None"] = relationship(lazy="selectin", viewonly=True)

    @property
    def produto_nome(self) -> str | None:
        return self.produto.nome if self.produto else None

    @property
    def produto_sku(self) -> str | None:
        return self.produto.sku if self.produto else None

    @property
    def produto_unidade(self) -> str | None:
        return self.produto.unidade_medida if self.produto else None
