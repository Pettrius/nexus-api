import json
from typing import Iterator
import httpx
from fastapi import HTTPException, status

from app.modules.ai.providers.base import BaseLLMProvider


class GeminiProvider(BaseLLMProvider):
    """Provedor para a API oficial do Google Gemini."""

    def __init__(self, api_key: str, model_name: str = "gemini-flash-latest", temperature: float = 0.2):
        if not api_key or len(api_key.strip()) < 5:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Chave de API do Google Gemini não configurada ou inválida.",
            )
        self._api_key = api_key.strip()
        cleaned_model = model_name.replace("models/", "") if model_name else "gemini-flash-latest"
        self._model_name = cleaned_model
        self._temperature = temperature

    @property
    def provider_id(self) -> str:
        return "gemini"

    @property
    def model_name(self) -> str:
        return self._model_name

    def _prepare_payload(self, messages: list[dict]) -> tuple[dict, str]:
        """Converte mensagens genéricas para o formato esperado pelo Google Gemini."""
        system_instruction_text = None
        contents = []

        for msg in messages:
            role = msg.get("role", "user")
            content = msg.get("content", "")
            if role == "system":
                system_instruction_text = content
            else:
                gemini_role = "model" if role == "assistant" else "user"
                contents.append({
                    "role": gemini_role,
                    "parts": [{"text": content}],
                })

        if not contents:
            contents = [{"role": "user", "parts": [{"text": "Olá"}]}]

        payload = {
            "contents": contents,
            "generationConfig": {
                "temperature": self._temperature,
            },
        }
        if system_instruction_text:
            payload["system_instruction"] = {
                "parts": [{"text": system_instruction_text}]
            }

        return payload, self._model_name

    def generate(self, messages: list[dict]) -> str:
        payload, model = self._prepare_payload(messages)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={self._api_key}"

        try:
            with httpx.Client(timeout=60.0) as client:
                response = client.post(url, json=payload)
                if response.status_code != 200:
                    error_msg = response.text
                    try:
                        error_json = response.json()
                        error_msg = error_json.get("error", {}).get("message", response.text)
                    except Exception:
                        pass
                    raise HTTPException(
                        status_code=status.HTTP_502_BAD_GATEWAY,
                        detail=f"Erro na API do Google Gemini ({model}): {error_msg}",
                    )
                data = response.json()
                candidates = data.get("candidates", [])
                if not candidates:
                    return "Não foi possível obter resposta da IA."
                parts = candidates[0].get("content", {}).get("parts", [])
                if not parts:
                    return ""
                return parts[0].get("text", "").strip()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Erro de comunicação com o Google Gemini: {str(exc)}",
            )

    def stream(self, messages: list[dict]) -> Iterator[str]:
        payload, model = self._prepare_payload(messages)
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:streamGenerateContent?alt=sse&key={self._api_key}"

        try:
            with httpx.Client(timeout=90.0) as client:
                with client.stream("POST", url, json=payload) as response:
                    if response.status_code != 200:
                        yield f"[Erro do Gemini ({response.status_code})]"
                        return

                    for line in response.iter_lines():
                        line = line.strip()
                        if not line or not line.startswith("data:"):
                            continue
                        json_str = line[5:].strip()
                        if not json_str:
                            continue
                        try:
                            chunk_data = json.loads(json_str)
                            candidates = chunk_data.get("candidates", [])
                            if candidates:
                                parts = candidates[0].get("content", {}).get("parts", [])
                                for part in parts:
                                    text = part.get("text", "")
                                    if text:
                                        yield text
                        except Exception:
                            continue
        except Exception as exc:
            yield f"\n[Erro de conexão durante streaming: {str(exc)}]"
