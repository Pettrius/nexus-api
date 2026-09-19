from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.tenant import TenantBase


class Role(TenantBase):
    __tablename__ = "roles"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(50), nullable=False)
    descricao: Mapped[str | None] = mapped_column(Text)

    # Papel administrador: passa em qualquer checagem, inclusive em permissões
    # criadas no futuro. Não é editável nem removível pela API.
    is_admin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    permissoes: Mapped[list["RolePermissao"]] = relationship(
        back_populates="role",
        cascade="all, delete-orphan",
        lazy="selectin",
    )


class RolePermissao(TenantBase):
    """Vínculo papel → permissão. A permissão em si é declarada em app.core.permissions."""
    __tablename__ = "role_permissoes"

    role_id: Mapped[int] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permissao: Mapped[str] = mapped_column(String(60), primary_key=True)

    role: Mapped["Role"] = relationship(back_populates="permissoes")


class Pessoa(TenantBase):
    __tablename__ = "pessoas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    cpf_cnpj: Mapped[str | None] = mapped_column(String(18), unique=True)
    email: Mapped[str | None] = mapped_column(String(100))   # contato (diferente do login)
    telefone: Mapped[str | None] = mapped_column(String(20))

    # Endereço
    cep: Mapped[str | None] = mapped_column(String(9))
    logradouro: Mapped[str | None] = mapped_column(String(200))
    numero: Mapped[str | None] = mapped_column(String(20))
    complemento: Mapped[str | None] = mapped_column(String(100))
    bairro: Mapped[str | None] = mapped_column(String(100))
    cidade: Mapped[str | None] = mapped_column(String(100))
    uf: Mapped[str | None] = mapped_column(String(2))

    is_cliente: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_fornecedor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    is_funcionario: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    role_id: Mapped[int | None] = mapped_column(ForeignKey("roles.id"), index=True)  # só funcionário

    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    data_cadastro: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class Usuario(TenantBase):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    pessoa_id: Mapped[int] = mapped_column(ForeignKey("pessoas.id"), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(150), unique=True, nullable=False)  # login
    senha_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)

    # Senha definida por um administrador: o usuário é obrigado a trocá-la no
    # primeiro acesso.
    deve_trocar_senha: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    ultimo_login: Mapped[datetime | None] = mapped_column(DateTime)
    data_cadastro: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
