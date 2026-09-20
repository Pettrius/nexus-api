from datetime import datetime

from sqlalchemy import DateTime, Enum, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import settings
from app.database.tenant import TenantBase


class AIConfiguracao(TenantBase):
    __tablename__ = "ai_configuracoes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    provedor_padrao: Mapped[str] = mapped_column(String(50), nullable=False, default="gemini")
    gemini_api_key_cifrada: Mapped[str | None] = mapped_column(Text, nullable=True)
    gemini_modelo: Mapped[str] = mapped_column(String(100), nullable=False, default=settings.GEMINI_MODEL)
    ollama_modelo: Mapped[str] = mapped_column(String(100), nullable=False, default=settings.OLLAMA_MODEL)
    ollama_base_url: Mapped[str | None] = mapped_column(String(255), nullable=True)
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())


class AIConversa(TenantBase):
    __tablename__ = "ai_conversas"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    usuario_id: Mapped[int] = mapped_column(ForeignKey("usuarios.id", ondelete="CASCADE"), nullable=False, index=True)
    titulo: Mapped[str] = mapped_column(String(200), nullable=False, default="Nova conversa")
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)
    atualizado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    mensagens: Mapped[list["AIMensagem"]] = relationship(
        "AIMensagem",
        back_populates="conversa",
        cascade="all, delete-orphan",
        order_by="AIMensagem.criado_em.asc()",
    )


class AIMensagem(TenantBase):
    __tablename__ = "ai_mensagens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversa_id: Mapped[int] = mapped_column(ForeignKey("ai_conversas.id", ondelete="CASCADE"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(
        Enum("user", "assistant", "system", name="role_mensagem_ai"),
        nullable=False,
    )
    conteudo: Mapped[str] = mapped_column(Text, nullable=False)
    modelo: Mapped[str | None] = mapped_column(String(100))
    criado_em: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), index=True)

    conversa: Mapped["AIConversa"] = relationship("AIConversa", back_populates="mensagens")
