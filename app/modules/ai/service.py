"""Serviço de Orquestração do Agente de IA com Loop ReAct e Execução de Skills."""
import json
import logging
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.modules.ai import conversations_service
from app.modules.ai.context_builder import (
    build_assistant_system_prompt,
    extract_quick_tenant_summary,
)
from app.modules.ai.providers import get_llm_provider
from app.modules.ai.skills.registry import skill_registry

logger = logging.getLogger(__name__)


def _montar_mensagens_iniciais(
    db: Session,
    acesso: AcessoUsuario,
    prompt: str,
    contexto_adicional: str | None = None,
    historico: list[dict] | None = None,
) -> list[dict]:
    """Compõe a sequência inicial de mensagens (System Prompt + Histórico + Pergunta Atual)."""
    tenant_snapshot = extract_quick_tenant_summary(db, acesso)
    system_prompt = build_assistant_system_prompt(acesso, tenant_snapshot)

    messages = [{"role": "system", "content": system_prompt}]

    if historico:
        for msg in historico:
            if isinstance(msg, dict) and msg.get("role") in ("user", "assistant") and "content" in msg:
                messages.append({"role": msg["role"], "content": msg["content"]})

    user_content = prompt
    if contexto_adicional:
        user_content = f"Contexto adicional da tela/aplicação:\n{contexto_adicional}\n\nPergunta do usuário:\n{prompt}"

    messages.append({"role": "user", "content": user_content})
    return messages


def chat_com_assistente(
    db: Session,
    acesso: AcessoUsuario,
    prompt: str,
    contexto_adicional: str | None = None,
    historico: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
    max_steps: int = 8,
) -> tuple[str, str, str]:
    """
    Executa o loop ReAct do Agente:
    1. Envia o histórico com as ferramentas disponíveis.
    2. Se o modelo solicitar chamadas de ferramentas, executa no banco de dados e itera.
    3. Retorna a resposta final quando o modelo concluir.
    """
    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)
    messages = _montar_mensagens_iniciais(
        db=db,
        acesso=acesso,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico,
    )

    tools = (
        skill_registry.get_gemini_tools_payload(acesso)
        if llm.provider_id == "gemini"
        else skill_registry.get_ollama_tools_payload(acesso)
    )

    for _ in range(max_steps):
        turn_result = llm.generate_turn(messages=messages, tools=tools)

        if not turn_result.has_tool_calls:
            resposta_final = turn_result.content or "Não foi possível obter resposta da IA."
            return resposta_final, llm.provider_id, llm.model_name

        # O modelo solicitou uma ou mais chamadas de ferramentas
        assistant_msg = {
            "role": "assistant",
            "content": turn_result.content or "",
            "tool_calls": [
                {
                    "name": tc.name,
                    "arguments": tc.arguments,
                    "id": tc.id,
                    "thought_signature": tc.thought_signature,
                    "function": {"name": tc.name, "arguments": tc.arguments},
                }
                for tc in turn_result.tool_calls
            ],
        }
        messages.append(assistant_msg)

        # Executa cada skill e anexa o resultado
        for tc in turn_result.tool_calls:
            logger.info(f"Agente ({llm.provider_id}) executando Skill '{tc.name}' com argumentos: {tc.arguments}")
            tool_output = skill_registry.execute(name=tc.name, db=db, arguments=tc.arguments, acesso=acesso)
            messages.append({
                "role": "tool",
                "name": tc.name,
                "content": tool_output,
            })

    # Caso exceda o limite de iterações, força geração da resposta textual com o contexto coletado
    resposta_final = llm.generate(messages)
    return resposta_final, llm.provider_id, llm.model_name


def processar_chat(
    db: Session,
    acesso: AcessoUsuario,
    usuario_id: int,
    prompt: str,
    conversa_id: int | None = None,
    contexto_adicional: str | None = None,
    historico_manual: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
) -> dict:
    """Orquestra a conversa no chat: recupera histórico, persiste pergunta, roda o agente e persiste a resposta."""
    if conversa_id is not None:
        conversa = conversations_service.get_conversation_or_404(db, conversa_id, usuario_id)
        historico_para_ia = conversations_service.get_recent_history(db, conversa.id, limit=10)
    else:
        titulo = conversations_service.generate_conversation_title(prompt)
        conversa = conversations_service.create_conversation(db, usuario_id, titulo)
        historico_para_ia = historico_manual or []

    # 1. Salva a mensagem do usuário
    msg_user = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="user",
        content=prompt,
    )

    # 2. Executa o Agente com Skills
    resposta_ia, prov_usado, mod_usado = chat_com_assistente(
        db=db,
        acesso=acesso,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico_para_ia,
        provedor=provedor,
        modelo=modelo,
    )

    # 3. Salva a resposta do assistente
    msg_assistant = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="assistant",
        content=resposta_ia,
        model=f"{prov_usado}:{mod_usado}",
    )
    conversations_service.touch_conversation(db, conversa.id)

    return {
        "resposta": resposta_ia,
        "modelo": mod_usado,
        "provedor": prov_usado,
        "status": "sucesso",
        "conversa_id": conversa.id,
        "titulo": conversa.titulo,
        "mensagem_usuario_id": msg_user.id,
        "mensagem_assistente_id": msg_assistant.id,
    }


MENSAGEM_ERRO_INESPERADO = "Ocorreu um erro inesperado ao processar a resposta. Tente novamente."


def _evento(dados: dict) -> str:
    """Um evento SSE. O protocolo inteiro são estes cinco tipos:

    init      -> conversa criada/retomada (chega antes de qualquer outro)
    tool_call -> o agente acionou uma skill
    chunk     -> pedaço do texto da resposta (campo `delta`)
    done      -> resposta completa e salva (último evento em caso de sucesso)
    error     -> falhou (campo `erro`); é o último evento, e não há `done` depois
    """
    return f"data: {json.dumps(dados, ensure_ascii=False)}\n\n"


@dataclass
class _ChatPreparado:
    conversa: object
    mensagem_usuario: object
    llm: object
    messages: list[dict]
    tools: list


def _preparar_chat(
    db: Session,
    acesso: AcessoUsuario,
    usuario_id: int,
    prompt: str,
    conversa_id: int | None,
    contexto_adicional: str | None,
    historico_manual: list[dict] | None,
    provedor: str | None,
    modelo: str | None,
) -> _ChatPreparado:
    """Tudo o que pode falhar antes da resposta começar a sair.

    Roda antes de o StreamingResponse enviar o status: uma conversa inexistente
    ou uma IA sem chave configurada viram 404/503 de verdade. Antes estes erros
    aconteciam depois do 200 já enviado, e o navegador recebia um corpo vazio
    como se fosse uma resposta sem texto.

    Só grava depois que o que pode falhar passou, e aí grava de verdade: o id
    anunciado no evento init tem de existir mesmo se a resposta falhar depois.
    Antes a pergunta só ia ao banco junto com a resposta; num erro, tudo era
    desfeito, o front ficava com o id de uma conversa inexistente e a próxima
    mensagem batia em 404.
    """
    conversa = None
    if conversa_id is not None:
        conversa = conversations_service.get_conversation_or_404(db, conversa_id, usuario_id)
        historico = conversations_service.get_recent_history(db, conversa.id, limit=10)
    else:
        historico = historico_manual or []

    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)
    messages = _montar_mensagens_iniciais(
        db=db,
        acesso=acesso,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico,
    )
    tools = (
        skill_registry.get_gemini_tools_payload(acesso)
        if llm.provider_id == "gemini"
        else skill_registry.get_ollama_tools_payload(acesso)
    )

    if conversa is None:
        titulo = conversations_service.generate_conversation_title(prompt)
        conversa = conversations_service.create_conversation(db, usuario_id, titulo)

    mensagem_usuario = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="user",
        content=prompt,
    )
    # A pergunta foi feita: fica registrada mesmo que a resposta falhe.
    db.commit()
    return _ChatPreparado(conversa, mensagem_usuario, llm, messages, tools)


def _transmitir(db: Session, acesso: AcessoUsuario, chat: _ChatPreparado, max_steps: int) -> Iterator[str]:
    conversa, llm, messages = chat.conversa, chat.llm, chat.messages

    yield _evento({
        "type": "init",
        "conversa_id": conversa.id,
        "titulo": conversa.titulo,
        "provedor": llm.provider_id,
        "modelo": llm.model_name,
        "mensagem_usuario_id": chat.mensagem_usuario.id,
    })

    try:
        # 1. Resolução das skills (loop ReAct)
        resposta_pre_gerada: str | None = None
        for _ in range(max_steps):
            turn_result = llm.generate_turn(messages=messages, tools=chat.tools)

            if not turn_result.has_tool_calls:
                # O modelo concluiu o raciocínio e já devolveu o texto final
                resposta_pre_gerada = turn_result.content
                break

            messages.append({
                "role": "assistant",
                "content": turn_result.content or "",
                "tool_calls": [
                    {
                        "name": tc.name,
                        "arguments": tc.arguments,
                        "id": tc.id,
                        "thought_signature": tc.thought_signature,
                        "function": {"name": tc.name, "arguments": tc.arguments},
                    }
                    for tc in turn_result.tool_calls
                ],
            })

            for tc in turn_result.tool_calls:
                yield _evento({"type": "tool_call", "tool": tc.name, "arguments": tc.arguments})
                tool_output = skill_registry.execute(name=tc.name, db=db, arguments=tc.arguments, acesso=acesso)
                messages.append({"role": "tool", "name": tc.name, "content": tool_output})

        # 2. Texto da resposta
        pedacos: list[str] = []
        if resposta_pre_gerada:
            pedacos.append(resposta_pre_gerada)
            yield _evento({"type": "chunk", "delta": resposta_pre_gerada})
        else:
            # Erro do provedor sobe como exceção — nunca vem disfarçado de texto.
            for pedaco in llm.stream(messages):
                pedacos.append(pedaco)
                yield _evento({"type": "chunk", "delta": pedaco})

        resposta = "".join(pedacos).strip()
        if not resposta:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="O modelo não devolveu nenhuma resposta. Tente reformular a pergunta.",
            )

        # 3. Persiste e encerra
        msg_assistente = conversations_service.save_message(
            db=db,
            conversa_id=conversa.id,
            role="assistant",
            content=resposta,
            model=f"{llm.provider_id}:{llm.model_name}",
        )
        conversations_service.touch_conversation(db, conversa.id)

        yield _evento({
            "type": "done",
            "conversa_id": conversa.id,
            "mensagem_assistente_id": msg_assistente.id,
        })

    except Exception as exc:
        logger.error(
            "Erro no streaming da IA (%s:%s): %s", llm.provider_id, llm.model_name, exc, exc_info=True,
        )
        # HTTPException dos provedores já traz mensagem pensada para o usuário
        # (ex.: modelo não instalado no Ollama). Outra exceção pode conter
        # detalhes internos (SQL, caminhos) e não é repassada.
        mensagem = str(exc.detail) if isinstance(exc, HTTPException) else MENSAGEM_ERRO_INESPERADO

        # Só o evento de erro. Antes o backend mandava também o erro como texto
        # da resposta e um `done` falso, porque o front engolia o evento de erro;
        # o resultado era o aviso aparecendo como se fosse resposta da IA.
        yield _evento({"type": "error", "erro": mensagem, "conversa_id": conversa.id})


def processar_chat_stream(
    db: Session,
    acesso: AcessoUsuario,
    usuario_id: int,
    prompt: str,
    conversa_id: int | None = None,
    contexto_adicional: str | None = None,
    historico_manual: list[dict] | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
    max_steps: int = 8,
) -> Iterator[str]:
    """Prepara a conversa agora e devolve o gerador de eventos SSE.

    Não é um gerador de propósito: a preparação roda na chamada, então quem
    chama (o router) recebe os erros dela antes de a resposta começar.
    """
    chat = _preparar_chat(
        db, acesso, usuario_id, prompt, conversa_id,
        contexto_adicional, historico_manual, provedor, modelo,
    )
    return _transmitir(db, acesso, chat, max_steps)
