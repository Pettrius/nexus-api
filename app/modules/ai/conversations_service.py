from datetime import datetime

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.ai.models import AIConversa, AIMensagem


def generate_conversation_title(prompt: str) -> str:
    """Gera um título limpo e resumido para uma nova conversa a partir do primeiro prompt."""
    primeira_linha = prompt.strip().split("\n")[0]
    titulo = " ".join(primeira_linha.split())
    if len(titulo) > 50:
        return titulo[:47].rstrip() + "..."
    return titulo or "Nova conversa"


def list_user_conversations(db: Session, usuario_id: int) -> list[dict]:
    """Lista todas as conversas do usuário autenticado ordenadas pelas mais recentes."""
    conversas = list(
        db.scalars(
            select(AIConversa)
            .where(AIConversa.usuario_id == usuario_id)
            .order_by(AIConversa.atualizado_em.desc())
        ).all()
    )
    resultado = []
    for c in conversas:
        mensagens = c.mensagens
        tot = len(mensagens)
        preview = None
        if mensagens:
            ultima_msg = mensagens[-1].conteudo
            preview = (ultima_msg[:80] + "...") if len(ultima_msg) > 80 else ultima_msg
        resultado.append({
            "id": c.id,
            "titulo": c.titulo,
            "criado_em": c.criado_em,
            "atualizado_em": c.atualizado_em,
            "total_mensagens": tot,
            "ultima_mensagem_preview": preview,
        })
    return resultado


def get_conversation_or_404(db: Session, conversa_id: int, usuario_id: int) -> AIConversa:
    """Busca uma conversa específica do usuário garantindo isolamento de permissão."""
    conversa = db.scalar(
        select(AIConversa).where(
            AIConversa.id == conversa_id,
            AIConversa.usuario_id == usuario_id,
        )
    )
    if not conversa:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Conversa {conversa_id} não encontrada para este usuário.",
        )
    return conversa


def create_conversation(db: Session, usuario_id: int, titulo: str) -> AIConversa:
    """Cria uma nova conversa no banco do tenant."""
    conversa = AIConversa(usuario_id=usuario_id, titulo=titulo)
    db.add(conversa)
    db.flush()
    return conversa


def rename_conversation(db: Session, conversa_id: int, usuario_id: int, novo_titulo: str) -> AIConversa:
    """Altera o título de uma conversa existente."""
    conversa = get_conversation_or_404(db, conversa_id, usuario_id)
    conversa.titulo = novo_titulo.strip()
    db.commit()
    db.refresh(conversa)
    return conversa


def delete_conversation(db: Session, conversa_id: int, usuario_id: int) -> None:
    """Exclui permanentemente uma conversa e todas as mensagens associadas (cascade)."""
    conversa = get_conversation_or_404(db, conversa_id, usuario_id)
    db.delete(conversa)
    db.commit()


def save_message(
    db: Session,
    conversa_id: int,
    role: str,
    content: str,
    model: str | None = None,
) -> AIMensagem:
    """Persiste uma mensagem individual vinculada à conversa."""
    msg = AIMensagem(
        conversa_id=conversa_id,
        role=role,
        conteudo=content,
        modelo=model,
    )
    db.add(msg)
    db.flush()
    return msg


def touch_conversation(db: Session, conversa_id: int) -> None:
    """Atualiza o timestamp `atualizado_em` da conversa."""
    conversa = db.get(AIConversa, conversa_id)
    if conversa:
        conversa.atualizado_em = datetime.now()
        db.commit()


def get_recent_history(db: Session, conversa_id: int, limit: int = 10) -> list[dict]:
    """Recupera as últimas mensagens de uma conversa para alimentar a janela de contexto do LLM."""
    msgs = list(
        db.scalars(
            select(AIMensagem)
            .where(AIMensagem.conversa_id == conversa_id)
            .order_by(AIMensagem.criado_em.desc())
            .limit(limit)
        ).all()
    )
    msgs.reverse()
    return [{"role": m.role, "content": m.conteudo} for m in msgs]
