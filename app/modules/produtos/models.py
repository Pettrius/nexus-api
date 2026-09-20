from datetime import datetime
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    DateTime,
    Enum,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.tenant import TenantBase


class Produto(TenantBase):
    __tablename__ = "produtos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)
    codigo_barras: Mapped[str | None] = mapped_column(String(50), unique=True)
    sku: Mapped[str | None] = mapped_column(String(50), unique=True)
    unidade_medida: Mapped[str] = mapped_column(String(10), nullable=False, default="un")
    preco_custo: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    preco_venda: Mapped[Decimal] = mapped_column(Numeric(10, 2), nullable=False, default=0)
    saldo_atual: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False, default=0)
    estoque_minimo: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False, default=0)
    fornecedor_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"), index=True)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    data_cadastro: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class ProdutoFornecedor(TenantBase):
    __tablename__ = "produto_fornecedores"
    __table_args__ = (UniqueConstraint("produto_id", "fornecedor_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False, index=True)
    fornecedor_id: Mapped[int] = mapped_column(ForeignKey("pessoas.id"), nullable=False, index=True)
    preco_custo: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    prazo_entrega: Mapped[int | None] = mapped_column(Integer)
    observacoes: Mapped[str | None] = mapped_column(Text)


class MovimentacaoEstoque(TenantBase):
    __tablename__ = "movimentacoes_estoque"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    produto_id: Mapped[int] = mapped_column(ForeignKey("produtos.id"), nullable=False, index=True)
    usuario_id: Mapped[int | None] = mapped_column(ForeignKey("pessoas.id"))  # quem fez o movimento
    tipo_movimentacao: Mapped[str] = mapped_column(Enum("entrada", "saida", name="tipo_mov"), nullable=False)
    quantidade: Mapped[Decimal] = mapped_column(Numeric(10, 3), nullable=False)
    preco_unitario: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    motivo: Mapped[str] = mapped_column(String(100), nullable=False)
    referencia_tipo: Mapped[str | None] = mapped_column(String(50))
    referencia_id: Mapped[int | None] = mapped_column(Integer)
    data_movimentacao: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
