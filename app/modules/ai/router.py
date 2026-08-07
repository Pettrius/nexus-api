from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.config import settings
from app.core.deps import get_current_user, get_tenant_session, CurrentUser
from app.modules.ai import service
from app.modules.ai.schemas import (
    AIChatRequest, AIChatResponse,
    AnaliseVendasResponse, SugestaoEstoqueResponse,
)

router = APIRouter(prefix="/ai", tags=["Inteligência Artificial (Ollama)"])


@router.post("/chat", response_model=AIChatResponse)
def chat_assistente(
    body: AIChatRequest,
    _user: CurrentUser = Depends(get_current_user),
):
    """Envia uma mensagem para o assistente virtual de gestão comercial (Ollama local)."""
    resposta = service.chat_com_assistente(body.prompt, body.contexto_adicional)
    return AIChatResponse(
        resposta=resposta,
        modelo=settings.OLLAMA_MODEL,
        status="sucesso",
    )


@router.post("/insights-vendas", response_model=AnaliseVendasResponse)
def gerar_insights_vendas(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    """Gera um parecer executivo e conselhos estratégicos com base nos dados reais de vendas e finanças."""
    resultado = service.gerar_insights_vendas(db)
    return AnaliseVendasResponse(**resultado)


@router.post("/sugestoes-estoque", response_model=SugestaoEstoqueResponse)
def gerar_sugestoes_estoque(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(get_current_user),
):
    """Analisa os níveis de estoque e gera recomendações preditivas de compra e reposição."""
    resultado = service.gerar_sugestoes_estoque(db)
    return SugestaoEstoqueResponse(**resultado)
