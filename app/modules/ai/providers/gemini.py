"""Provedor para a API oficial do Google Gemini com suporte a Function Calling."""
import json
import logging
from collections.abc import Iterator
from typing import Any

import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.modules.ai.providers.base import BaseLLMProvider, ProviderTurnResult, ToolCall

logger = logging.getLogger(__name__)

FALLBACK_MODELS = ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.7-flash"]
API_BASE = "https://generativelanguage.googleapis.com/v1beta/models"


class GeminiProvider(BaseLLMProvider):
    """Provedor para a API oficial do Google Gemini."""

    def __init__(self, api_key: str, model_name: str | None = None, temperature: float = 0.2):
        if not api_key or len(api_key.strip()) < 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Chave de API do Google Gemini não configurada ou inválida.",
            )
        self._api_key = api_key.strip()
        cleaned_model = (model_name or settings.GEMINI_MODEL).replace("models/", "")
        self._model_name = cleaned_model
        self._temperature = temperature

    @property
    def _headers(self) -> dict[str, str]:
        # A chave vai no cabeçalho, não na URL: URLs acabam em logs (httpx, proxies,
        # monitoramento) e vazariam a chave da empresa.
        return {"x-goog-api-key": self._api_key}

    @property
    def provider_id(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _prepare_contents_and_system(self, messages: list[dict]) -> tuple[list[dict], str | None]:
        """Converte o formato genérico de mensagens para o schema do Gemini (v1beta)."""
        system_instruction_text = None
        contents = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")

            if role == "system":
                system_instruction_text = content
            elif role in ("assistant", "model"):
                tool_calls = msg.get("tool_calls")
                if tool_calls:
                    parts = []
                    for tc in tool_calls:
                        fn_name = tc.get("name") or tc.get("function", {}).get("name")
                        fn_args = tc.get("arguments") or tc.get("function", {}).get("arguments") or {}
                        if isinstance(fn_args, str):
                            try:
                                fn_args = json.loads(fn_args)
                            except json.JSONDecodeError:
                                logger.warning("Argumentos inválidos na tool %s: %r", fn_name, fn_args)
                                fn_args = {}
                        fc_dict: dict[str, Any] = {
                            "name": fn_name,
                            "args": fn_args,
                        }
                        if tc.get("id"):
                            fc_dict["id"] = tc["id"]

                        part_dict: dict[str, Any] = {"functionCall": fc_dict}
                        thought_sig = tc.get("thought_signature") or tc.get("thoughtSignature")
                        if thought_sig:
                            part_dict["thoughtSignature"] = thought_sig
                        parts.append(part_dict)
                    contents.append({"role": "model", "parts": parts})
                else:
                    contents.append({
                        "role": "model",
                        "parts": [{"text": str(content or "")}],
                    })
            elif role in ("tool", "function"):
                fn_name = msg.get("name") or "tool_result"
                tool_response = content if isinstance(content, dict) else {"resultado": content}
                # No Gemini v1beta, respostas de ferramentas utilizam role: 'user' com part functionResponse
                contents.append({
                    "role": "user",
                    "parts": [{
                        "functionResponse": {
                            "name": fn_name,
                            "response": tool_response,
                        }
                    }],
                })
            else:  # role == "user"
                contents.append({
                    "role": "user",
                    "parts": [{"text": str(content)}],
                })

        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Olá"}]}]

        return contents, system_instruction_text

    def _execute_api_call(self, payload: dict, models_to_try: list[str]) -> tuple[dict, str]:
        """Executa a chamada HTTP à API com fallback automático de modelos em caso de sobrecarga."""
        last_error = ""
        for model in models_to_try:
            url = f"{API_BASE}/{model}:generateContent"
            try:
                with httpx.Client(timeout=60.0) as client:
                    response = client.post(url, json=payload, headers=self._headers)
                    if response.status_code == 200:
                        return response.json(), model

                    error_msg = response.text
                    try:
                        error_json = response.json()
                        error_msg = error_json.get("error", {}).get("message", response.text)
                    except (ValueError, AttributeError):
                        pass  # corpo não é o JSON de erro esperado: fica o texto cru
                    last_error = f"{model} ({response.status_code}): {error_msg}"
                    logger.warning(f"Falha na API Gemini com modelo {model}: {error_msg}. Tentando fallback...")
            except httpx.HTTPError as exc:
                last_error = f"{model} (Timeout/Conexão): {str(exc)}"
                logger.warning(f"Timeout ao chamar {model}: {exc}. Tentando fallback...")

        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Erro na API do Google Gemini: {last_error}",
        )

    def generate_turn(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> ProviderTurnResult:
        contents, system_instruction = self._prepare_contents_and_system(messages)

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": self._temperature,
            },
        }
        if system_instruction:
            payload["system_instruction"] = {
                "parts": [{"text": system_instruction}]
            }
        if tools:
            payload["tools"] = tools

        models_to_try = [self._model_name] + [m for m in FALLBACK_MODELS if m != self._model_name]
        data, model_usado = self._execute_api_call(payload=payload, models_to_try=models_to_try)
        # Se o fallback entrou em ação, registra o modelo que de fato respondeu
        # (é o nome gravado na mensagem) e o prioriza nos próximos turnos.
        self._model_name = model_usado

        candidates = data.get("candidates", [])
        if not candidates:
            return ProviderTurnResult(content="Não foi possível obter resposta da IA.")

        parts = candidates[0].get("content", {}).get("parts", [])
        tool_calls: list[ToolCall] = []
        text_chunks: list[str] = []

        for part in parts:
            if "functionCall" in part:
                fc = part["functionCall"]
                fn_name = fc.get("name")
                fn_args = fc.get("args", {})
                thought_sig = part.get("thoughtSignature") or part.get("thought_signature")
                tool_calls.append(ToolCall(name=fn_name, arguments=fn_args, id=fc.get("id"), thought_signature=thought_sig))
            elif "text" in part:
                text_chunks.append(part["text"])

        final_text = "".join(text_chunks).strip() if text_chunks else None
        return ProviderTurnResult(
            content=final_text,
            tool_calls=tool_calls,
            raw_response=data,
        )

    def generate(self, messages: list[dict]) -> str:
        res = self.generate_turn(messages=messages, tools=None)
        return res.content or ""

    def stream(self, messages: list[dict]) -> Iterator[str]:
        contents, system_instruction = self._prepare_contents_and_system(messages)
        models_to_try = [self._model_name] + [m for m in FALLBACK_MODELS if m != self._model_name]

        payload: dict[str, Any] = {
            "contents": contents,
            "generationConfig": {
                "temperature": self._temperature,
            },
        }
        if system_instruction:
            payload["system_instruction"] = {
                "parts": [{"text": system_instruction}]
            }

        emitiu = False
        for model in models_to_try:
            url = f"{API_BASE}/{model}:streamGenerateContent?alt=sse"
            try:
                with (
                    httpx.Client(timeout=90.0) as client,
                    client.stream("POST", url, json=payload, headers=self._headers) as response,
                ):
                    if response.status_code != 200:
                        response.read()
                        logger.warning(
                            "Streaming do Gemini falhou com %s (%s): %s. Tentando o próximo modelo...",
                            model, response.status_code, response.text[:300],
                        )
                        continue

                    for line in response.iter_lines():
                        line = line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        json_str = line[5:].strip()
                        if not json_str:
                            continue
                        try:
                            chunk_data = json.loads(json_str)
                        except json.JSONDecodeError:
                            continue  # chunk partido no meio: o próximo vem inteiro
                        candidates = chunk_data.get("candidates", [])
                        if candidates:
                            for part in candidates[0].get("content", {}).get("parts", []):
                                text = part.get("text", "")
                                if text:
                                    emitiu = True
                                    yield text
                    if emitiu:
                        return
            except httpx.HTTPError as exc:
                if emitiu:
                    # Parte da resposta já foi para a tela: recomeçar em outro
                    # modelo repetiria o texto. A falha é da resposta inteira.
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail="A conexão com o Google Gemini caiu no meio da resposta. Tente novamente.",
                    ) from exc
                logger.warning("Erro de conexão no streaming com %s: %s. Tentando o próximo modelo...", model, exc)

        # Nenhum modelo transmitiu texto (ex.: o stream veio só com chamada de
        # ferramenta): pede a resposta sem streaming. Se isso também falhar,
        # generate_turn levanta HTTPException com o motivo real.
        texto = self.generate(messages)
        if texto:
            yield texto
