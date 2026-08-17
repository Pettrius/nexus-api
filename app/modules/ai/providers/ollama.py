import json
from typing import Iterator
import httpx
from fastapi import HTTPException, status

from app.config import settings
from app.modules.ai.providers.base import BaseLLMProvider


class OllamaProvider(BaseLLMProvider):
    """Provedor para inferência de IA local via Ollama."""

    def __init__(self, base_url: str | None = None, model_name: str | None = None, temperature: float = 0.2):
        self._base_url = (base_url or settings.OLLAMA_BASE_URL).rstrip("/")
        self._model_name = model_name or settings.OLLAMA_MODEL or "gemma4:e4b"
        self._temperature = temperature

    @property
    def provider_id(self) -> str:
        return "ollama"

    @property
    def model_name(self) -> str:
        return self._model_name

    def generate(self, messages: list[dict]) -> str:
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model_name,
            "messages": messages,
            "stream": False,
            "keep_alive": "60m",
            "options": {
                "temperature": self._temperature,
            },
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                response = client.post(url, json=payload)
                response.raise_for_status()
                data = response.json()
                return data.get("message", {}).get("content", "").strip()
        except httpx.HTTPError as exc:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=f"Erro ao comunicar com a IA local (Ollama em {self._base_url}): {str(exc)}",
            )

    def stream(self, messages: list[dict]) -> Iterator[str]:
        url = f"{self._base_url}/api/chat"
        payload = {
            "model": self._model_name,
            "messages": messages,
            "stream": True,
            "keep_alive": "60m",
            "options": {
                "temperature": self._temperature,
            },
        }
        try:
            with httpx.Client(timeout=300.0) as client:
                with client.stream("POST", url, json=payload) as response:
                    if response.status_code != 200:
                        yield f"[Erro no Ollama ({response.status_code})]"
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
                        except Exception:
                            continue
        except Exception as exc:
            yield f"\n[Erro de conexão com Ollama: {str(exc)}]"
