from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, get_tenant_session, require_permission
from app.core.permissions import Permissao
from app.modules.ai import config_service, conversations_service, service
from app.modules.ai.schemas import (
    AIChatRequest,
    AIChatResponse,
    AIConfiguracaoResponse,
    AIConfiguracaoUpdate,
    AIConversaDetalheResponse,
    AIConversaResumoResponse,
    AIConversaUpdate,
    AnaliseVendasResponse,
    ProvedoresResponse,
    SugestaoEstoqueResponse,
    TestarChaveRequest,
    TestarChaveResponse,
    TestarOllamaRequest,
    TestarOllamaResponse,
)

router = APIRouter(prefix="/ai", tags=["Inteligência Artificial (Gemini & Ollama)"])


# ── Configurações de IA do Tenant (BYOK - Bring Your Own Key) ──────────────────

@router.get("/configuracao", response_model=AIConfiguracaoResponse)
def obter_configuracao_ia(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Retorna as configurações atuais de IA da empresa (provedor padrão, modelo e chave mascarada)."""
    return config_service.get_tenant_config_schema(db=db)


@router.put("/configuracao", response_model=AIConfiguracaoResponse)
def atualizar_configuracao_ia(
    body: AIConfiguracaoUpdate,
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.IA_CONFIGURAR)),
):
    """Atualiza as preferências de IA da empresa (salva/remove chave do Gemini e altera provedor padrão)."""
    return config_service.update_tenant_config(db=db, dados=body)


@router.post("/configuracao/testar-chave", response_model=TestarChaveResponse)
def testar_chave_gemini(
    body: TestarChaveRequest,
    _user: CurrentUser = Depends(require_permission(Permissao.IA_CONFIGURAR)),
):
    """Valida em tempo real se uma chave do Google Gemini é válida e lista os modelos disponíveis."""
    resultado = config_service.test_gemini_key(api_key=body.gemini_api_key)
    return TestarChaveResponse(**resultado)

@router.post("/configuracao/testar-ollama", response_model=TestarOllamaResponse)
def testar_servidor_ollama(
    body: TestarOllamaRequest,
    _user: CurrentUser = Depends(require_permission(Permissao.IA_CONFIGURAR)),
):
    """Testa em tempo real a conectividade com o servidor Ollama informado e lista seus modelos."""
    resultado = config_service.test_ollama_connection(ollama_url=body.ollama_base_url)
    return TestarOllamaResponse(**resultado)



@router.get("/provedores", response_model=ProvedoresResponse)
def listar_provedores_disponiveis(
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Retorna os provedores de IA suportados considerando a configuração específica da empresa."""
    return config_service.get_available_providers(db=db)


# ── Gerenciamento de Conversas e Histórico ─────────────────────────────────────

@router.get("/conversas", response_model=list[AIConversaResumoResponse])
def listar_conversas(
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Lista todas as conversas do usuário autenticado ordenadas pelas mais recentes."""
    return conversations_service.list_user_conversations(db=db, usuario_id=user.id)


@router.get("/conversas/{conversa_id}", response_model=AIConversaDetalheResponse)
def obter_conversa(
    conversa_id: int,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Retorna os dados completos e todo o histórico de mensagens de uma conversa."""
    return conversations_service.get_conversation_or_404(db=db, conversa_id=conversa_id, usuario_id=user.id)


@router.patch("/conversas/{conversa_id}", response_model=AIConversaResumoResponse)
def renomear_conversa(
    conversa_id: int,
    body: AIConversaUpdate,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Renomeia o título de uma conversa."""
    conversa = conversations_service.rename_conversation(
        db=db,
        conversa_id=conversa_id,
        usuario_id=user.id,
        novo_titulo=body.titulo,
    )
    return AIConversaResumoResponse(
        id=conversa.id,
        titulo=conversa.titulo,
        criado_em=conversa.criado_em,
        atualizado_em=conversa.atualizado_em,
        total_mensagens=len(conversa.mensagens),
        ultima_mensagem_preview=(
            conversa.mensagens[-1].conteudo[:80] + "..."
            if conversa.mensagens and len(conversa.mensagens[-1].conteudo) > 80
            else (conversa.mensagens[-1].conteudo if conversa.mensagens else None)
        ),
    )


@router.delete("/conversas/{conversa_id}", status_code=status.HTTP_204_NO_CONTENT)
def excluir_conversa(
    conversa_id: int,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Exclui uma conversa e todas as mensagens associadas a ela."""
    conversations_service.delete_conversation(db=db, conversa_id=conversa_id, usuario_id=user.id)
    return None


# ── Execução de Chat, Streaming e Análises ────────────────────────────────────

@router.post("/chat", response_model=AIChatResponse)
def chat_assistente(
    body: AIChatRequest,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """
    Envia uma mensagem para o assistente virtual de gestão comercial (Google Gemini ou Ollama com dados em tempo real).
    Salva a conversa e a mensagem no banco de dados automaticamente.
    """
    historico_dicts = [msg.model_dump() for msg in body.historico] if body.historico else None
    resultado = service.processar_chat(
        db=db,
        usuario_id=user.id,
        prompt=body.prompt,
        conversa_id=body.conversa_id,
        contexto_adicional=body.contexto_adicional,
        historico_manual=historico_dicts,
        provedor=body.provedor,
        modelo=body.modelo,
    )
    return AIChatResponse(**resultado)


@router.post("/chat/stream")
def chat_assistente_stream(
    body: AIChatRequest,
    db: Session = Depends(get_tenant_session),
    user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """
    Transmite a resposta do assistente em tempo real via Server-Sent Events (SSE).
    Persiste automaticamente no banco ao concluir.
    """
    historico_dicts = [msg.model_dump() for msg in body.historico] if body.historico else None
    generator = service.processar_chat_stream(
        db=db,
        usuario_id=user.id,
        prompt=body.prompt,
        conversa_id=body.conversa_id,
        contexto_adicional=body.contexto_adicional,
        historico_manual=historico_dicts,
        provedor=body.provedor,
        modelo=body.modelo,
    )
    return StreamingResponse(
        generator,
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/insights-vendas", response_model=AnaliseVendasResponse)
def gerar_insights_vendas(
    provedor: str | None = Query(None, description="Provedor de IA ('gemini' ou 'ollama')"),
    modelo: str | None = Query(None, description="Modelo específico"),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Gera um parecer executivo e conselhos estratégicos com base nos dados reais de vendas e finanças."""
    resultado = service.gerar_insights_vendas(db, provedor=provedor, modelo=modelo)
    return AnaliseVendasResponse(**resultado)


@router.post("/sugestoes-estoque", response_model=SugestaoEstoqueResponse)
def gerar_sugestoes_estoque(
    provedor: str | None = Query(None, description="Provedor de IA ('gemini' ou 'ollama')"),
    modelo: str | None = Query(None, description="Modelo específico"),
    db: Session = Depends(get_tenant_session),
    _user: CurrentUser = Depends(require_permission(Permissao.IA_USAR)),
):
    """Analisa os níveis de estoque e gera recomendações preditivas de compra e reposição."""
    resultado = service.gerar_sugestoes_estoque(db, provedor=provedor, modelo=modelo)
    return SugestaoEstoqueResponse(**resultado)
