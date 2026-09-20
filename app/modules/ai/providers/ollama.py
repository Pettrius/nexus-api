"""Provedor para inferência de IA local via Ollama com suporte a Tool Calling."""
import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.modules.ai.providers.base import BaseLLMProvider, ProviderTurnResult, ToolCall

logger = logging.getLogger(__name__)


class OllamaProvider(BaseLLMProvider):
    """Provedor para inferência de IA local via Ollama (compatível com Granite 3.2, Granite 4.2 e outros modelos)."""

    def __init__(self, base_url: str | None = None, model_name: str | None = None, temperature: float = 0.2):
        self._base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self._model_name = model_name or settings.OLLAMA_MODEL
        self._temperature = temperature

    @property
    def provider_id(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _prepare_messages(self, messages: list[dict]) -> list[dict]:
        """Garante que as mensagens estejam formatadas adequadamente para a API de chat do Ollama."""
        formatted = []
        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            tool_calls = msg.get("tool_calls")

            item: dict[str, Any] = {"role": role}

            # Conteúdo em string para o Ollama
            if isinstance(content, (dict, list)):
                item["content"] = json.dumps(content, ensure_ascii=False)
            else:
                item["content"] = str(content or "")

            # Formatação de chamadas de ferramentas geradas pelo assistente
            if tool_calls:
                formatted_tcs = []
                for tc in tool_calls:
                    fn_name = tc.get("name") or tc.get("function", {}).get("name")
                    fn_args = tc.get("arguments") or tc.get("function", {}).get("arguments") or {}
                    if isinstance(fn_args, str):
                        try:
                            fn_args = json.loads(fn_args)
                        except Exception:
                            fn_args = {}
                    formatted_tcs.append({
                        "function": {
                            "name": fn_name,
                            "arguments": fn_args,
                        }
                    })
                item["tool_calls"] = formatted_tcs

            formatted.append(item)
        return formatted

    def generate_turn(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> ProviderTurnResult:
        url = f"{self._base_url}/api/chat"
        formatted_messages = self._prepare_messages(messages)

        payload: dict[str, Any] = {
            "model": self._model_name,
            "messages": formatted_messages,
            "stream": False,
            "keep_alive": "60m",
            "options": {
                "temperature": self._temperature,
            },
        }
        if tools:
            payload["tools"] = tools

        try:
            with httpx.Client(timeout=300.0) as client:
                response = client.post(url, json=payload)
                if response.status_code != 200:
                    err_msg = response.text
                    try:
                        err_json = response.json()
                        err_msg = err_json.get("error", response.text)
                    except (ValueError, AttributeError):
                        pass  # corpo não é o JSON de erro esperado: fica o texto cru
                    if response.status_code == 404:
                        raise HTTPException(
                            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                            detail=f"Modelo '{self._model_name}' não encontrado no Ollama local. Execute 'ollama pull {self._model_name}' no terminal ou selecione outro modelo instalado nas configurações.",
                        )
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail=f"Erro no Ollama ({self._model_name}): {err_msg}",
                    )

                data = response.json()
                msg = data.get("message", {})
                content = msg.get("content", "").strip() or None
                raw_tool_calls = msg.get("tool_calls", [])

                tool_calls: list[ToolCall] = []
                for tc in raw_tool_calls:
                    fn = tc.get("function", {})
                    fn_name = fn.get("name")
                    fn_args = fn.get("arguments", {})
                    if isinstance(fn_args, str):
                        try:
                            fn_args = json.loads(fn_args)
                        except Exception:
                            fn_args = {}
                    if fn_name:
                        tool_calls.append(ToolCall(name=fn_name, arguments=fn_args))

                return ProviderTurnResult(
                    content=content,
                    tool_calls=tool_calls,
                    raw_response=data,
                )
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Não foi possível conectar ao Ollama em {self._base_url}. Verifique se o serviço do Ollama está rodando no computador.",
            ) from exc

    def generate(self, messages: list[dict]) -> str:
        res = self.generate_turn(messages=messages, tools=None)
        return res.content or ""

    def stream(self, messages: list[dict]) -> Iterator[str]:
        url = f"{self._base_url}/api/chat"
        formatted_messages = self._prepare_messages(messages)

        payload = {
            "model": self._model_name,
            "messages": formatted_messages,
            "stream": True,
            "keep_alive": "60m",
            "options": {
                "temperature": self._temperature,
            },
        }
        try:
            with (
                httpx.Client(timeout=300.0) as client,
                client.stream("POST", url, json=payload) as response,
            ):
                    if response.status_code != 200:
                        yield f"\n[Erro no Ollama: {response.status_code}]"
                        return

                    for line in response.iter_lines():
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            chunk_data = json.loads(line)
                            chunk_text = chunk_data.get("message", {}).get("content", "")
                            if chunk_text:
                                yield chunk_text
                            if chunk_data.get("done", False):
                                break
                        except json.JSONDecodeError:
                            continue  # chunk partido no meio: o próximo vem inteiro
        except Exception as exc:
            logger.warning("Erro no streaming do Ollama: %s", exc, exc_info=True)
            yield f"\n[Erro de conexão com Ollama: {str(exc)}]"
