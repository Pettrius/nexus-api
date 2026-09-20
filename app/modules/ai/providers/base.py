"""Interface abstrata base para provedores de Modelos de Linguagem (LLM) com suporte a Function Calling."""
from abc import ABC, abstractmethod
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any] = field(default_factory=dict)
    id: str | None = None
    thought_signature: str | None = None


@dataclass
class ProviderTurnResult:
    content: str | None = None
    tool_calls: list[ToolCall] = field(default_factory=list)
    raw_response: Any = None

    @property
    def has_tool_calls(self) -> bool:
        return len(self.tool_calls) > 0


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
        """Gera a resposta de texto completa para a sequência de mensagens fornecida."""
        pass

    @abstractmethod
    def stream(self, messages: list[dict]) -> Iterator[str]:
        """Gera a resposta em streaming gerando tokens / pedaços de texto em tempo real."""
        pass

    @abstractmethod
    def generate_turn(
        self,
        messages: list[dict],
        tools: list[dict] | None = None,
    ) -> ProviderTurnResult:
        """
        Executa um turno de conversação permitindo que o LLM responda com texto ou solicite chamadas de ferramentas (tool_calls).
        """
        pass
