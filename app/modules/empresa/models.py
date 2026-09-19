from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.tenant import TenantBase


class Empresa(TenantBase):
    """Dados cadastrais da empresa (um único registro por tenant)."""
    __tablename__ = "empresa"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Identificação
    nome: Mapped[str] = mapped_column(String(150), nullable=False)       # nome fantasia (exibição)
    razao_social: Mapped[str | None] = mapped_column(String(150))
    cnpj: Mapped[str | None] = mapped_column(String(14))                 # apenas dígitos

    # Contato
    telefone: Mapped[str | None] = mapped_column(String(20))             # apenas dígitos
    email: Mapped[str | None] = mapped_column(String(100))

    # Endereço
    cep: Mapped[str | None] = mapped_column(String(10))                  # apenas dígitos
    logradouro: Mapped[str | None] = mapped_column(String(200))
    numero: Mapped[str | None] = mapped_column(String(20))
    complemento: Mapped[str | None] = mapped_column(String(100))
    bairro: Mapped[str | None] = mapped_column(String(100))
    cidade: Mapped[str | None] = mapped_column(String(100))
    estado: Mapped[str | None] = mapped_column(String(2))                # UF

    logo_url: Mapped[str | None] = mapped_column(String(255))
    data_cadastro: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
