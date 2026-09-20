from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, LargeBinary, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.catalog import CatalogBase


class Tenant(CatalogBase):
    __tablename__ = "tenants"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    identificador: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)  # código do login (ex.: "1001")
    nome: Mapped[str] = mapped_column(String(150), nullable=False)

    # Como conectar no banco da empresa
    db_host: Mapped[str] = mapped_column(String(255), nullable=False)
    db_port: Mapped[int] = mapped_column(Integer, nullable=False, default=3306)
    db_name: Mapped[str] = mapped_column(String(100), nullable=False)
    db_user: Mapped[str | None] = mapped_column(String(100))                  # null = credencial compartilhada
    db_senha_cifrada: Mapped[bytes | None] = mapped_column(LargeBinary(512))  # sempre cifrada

    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Super tenant: administra a plataforma inteira (gestão de tenants).
    # Nunca é concedido pelo auto-cadastro público — só por marcação manual/seed.
    is_platform_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    data_criacao: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    data_atualizacao: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())
