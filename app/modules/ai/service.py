"""Serviço de Orquestração do Agente de IA com Loop ReAct e Execução de Skills."""
import json
import logging
from collections.abc import Iterator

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
    """
    Gera streaming em tempo real via Server-Sent Events (SSE).
    Notifica o acionamento de ferramentas e transmite a resposta final token por token.
    """
    if conversa_id is not None:
        conversa = conversations_service.get_conversation_or_404(db, conversa_id, usuario_id)
        historico_para_ia = conversations_service.get_recent_history(db, conversa.id, limit=10)
    else:
        titulo = conversations_service.generate_conversation_title(prompt)
        conversa = conversations_service.create_conversation(db, usuario_id, titulo)
        historico_para_ia = historico_manual or []

    # 1. Salva mensagem do usuário
    msg_user = conversations_service.save_message(
        db=db,
        conversa_id=conversa.id,
        role="user",
        content=prompt,
    )

    llm = get_llm_provider(db=db, provedor=provedor, modelo=modelo)
    messages = _montar_mensagens_iniciais(
        db=db,
        acesso=acesso,
        prompt=prompt,
        contexto_adicional=contexto_adicional,
        historico=historico_para_ia,
    )

    tools = (
        skill_registry.get_gemini_tools_payload(acesso)
        if llm.provider_id == "gemini"
        else skill_registry.get_ollama_tools_payload(acesso)
    )

    # 2. Notifica início com metadados
    init_event = {
        "type": "init",
        "conversa_id": conversa.id,
        "titulo": conversa.titulo,
        "provedor": llm.provider_id,
        "modelo": llm.model_name,
        "mensagem_usuario_id": msg_user.id,
    }
    yield f"data: {json.dumps(init_event, ensure_ascii=False)}\n\n"

    try:
        # 3. Resolução de Tools
        resposta_pre_gerada: str | None = None
        for _ in range(max_steps):
            turn_result = llm.generate_turn(messages=messages, tools=tools)

            if not turn_result.has_tool_calls:
                # O modelo já concluiu o raciocínio e gerou a resposta textual final
                resposta_pre_gerada = turn_result.content
                break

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

            for tc in turn_result.tool_calls:
                tool_event = {
                    "type": "tool_call",
                    "tool": tc.name,
                    "arguments": tc.arguments,
                }
                yield f"data: {json.dumps(tool_event, ensure_ascii=False)}\n\n"

                tool_output = skill_registry.execute(name=tc.name, db=db, arguments=tc.arguments, acesso=acesso)
                messages.append({
                    "role": "tool",
                    "name": tc.name,
                    "content": tool_output,
                })

        # 4. Transmite a resposta final em streaming
        chunks_acumulados = []
        if resposta_pre_gerada:
            chunks_acumulados.append(resposta_pre_gerada)
            chunk_event = {
                "type": "chunk",
                "delta": resposta_pre_gerada,
            }
            yield f"data: {json.dumps(chunk_event, ensure_ascii=False)}\n\n"
        else:
            for chunk in llm.stream(messages):
                chunks_acumulados.append(chunk)
                chunk_event = {
                    "type": "chunk",
                    "delta": chunk,
                }
                yield f"data: {json.dumps(chunk_event, ensure_ascii=False)}\n\n"

        resposta_completa = "".join(chunks_acumulados).strip()
        if not resposta_completa or resposta_completa.startswith("[Não foi possível"):
            # Fallback seguro caso o stream tenha retornado vazio ou mensagem de erro
            fallback_text = llm.generate(messages)
            if fallback_text:
                resposta_completa = fallback_text
                yield f"data: {json.dumps({'type': 'chunk', 'delta': fallback_text}, ensure_ascii=False)}\n\n"
            else:
                resposta_completa = "Não foi possível gerar uma resposta textual."

        # 5. Persiste a mensagem completa no banco
        msg_assistant = conversations_service.save_message(
            db=db,
            conversa_id=conversa.id,
            role="assistant",
            content=resposta_completa,
            model=f"{llm.provider_id}:{llm.model_name}",
        )
        conversations_service.touch_conversation(db, conversa.id)

        # 6. Evento finalizador
        done_event = {
            "type": "done",
            "conversa_id": conversa.id,
            "mensagem_assistente_id": msg_assistant.id,
        }
        yield f"data: {json.dumps(done_event, ensure_ascii=False)}\n\n"

    except Exception as exc:
        logger.error(f"Erro no processamento de streaming da IA ({llm.provider_id}:{llm.model_name}): {exc}", exc_info=True)
        # HTTPException dos provedores já traz mensagem pensada para o usuário
        # (ex.: modelo não instalado no Ollama). Qualquer outra exceção pode
        # conter detalhes internos (SQL, caminhos) e não é repassada.
        if hasattr(exc, "detail"):
            err_msg = str(exc.detail)
        else:
            err_msg = "Ocorreu um erro inesperado ao processar a resposta. Tente novamente."

        # Notifica o cliente via SSE com evento de erro e encerra o stream sem travar o front
        err_event = {
            "type": "error",
            "erro": err_msg,
        }
        # Montado fora da f-string: barra invertida dentro de expressão de
        # f-string só é aceita a partir do Python 3.12.
        aviso = f"\n\n⚠️ **Erro ao comunicar com a IA ({llm.provider_id}:{llm.model_name}):**\n{err_msg}"
        chunk_erro = {"type": "chunk", "delta": aviso}
        done_erro = {"type": "done", "conversa_id": conversa.id, "mensagem_assistente_id": None}
        yield f"data: {json.dumps(err_event, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps(chunk_erro, ensure_ascii=False)}\n\n"
        yield f"data: {json.dumps(done_erro, ensure_ascii=False)}\n\n"
