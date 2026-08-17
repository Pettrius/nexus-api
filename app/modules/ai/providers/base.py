from abc import ABC, abstractmethod
from typing import Iterator


class BaseLLMProvider(ABC):
    """Interface abstrata base para provedores de Modelos de Linguagem (LLM)."""

    @property
    @abstractmethod
    def provider_id(self) -> str:
        """Identificador único do provedor (ex: 'gemini', 'ollama')."""
        pass

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Nome do modelo utilizado pelo provedor."""
        pass

    @abstractmethod
    def generate(self, messages: list[dict]) -> str:
        """Gera a resposta completa para a sequência de mensagens fornecida."""
        pass

    @abstractmethod
    def stream(self, messages: list[dict]) -> Iterator[str]:
        """Gera a resposta em streaming gerando tokens / pedaços de texto em tempo real."""
        pass
