"""Definição base de Skills / Ferramentas para o Agente de IA."""
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy.orm import Session

from app.core.permissions import Permissao


@dataclass
class SkillDefinition:
    name: str
    description: str
    parameters: dict[str, Any]
    func: Callable[..., Any]
    # Permissão exigida para usar a skill. A IA consulta o banco direto, então
    # sem isso ela contornaria o bloqueio que o usuário tem nas telas.
    # Aceita uma permissão ou várias (skills que cruzam módulos exigem todas).
    # None = liberada para qualquer usuário do assistente (ex.: manuais).
    permissao: Permissao | tuple[Permissao, ...] | None = None
    requires_db: bool = True

    def permissoes_exigidas(self) -> tuple[Permissao, ...]:
        if self.permissao is None:
            return ()
        if isinstance(self.permissao, tuple):
            return self.permissao
        return (self.permissao,)

    def to_gemini_declaration(self) -> dict[str, Any]:
        """Converte a skill para a declaração no formato Google Gemini."""
        return {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }

    def to_ollama_tool(self) -> dict[str, Any]:
        """Converte a skill para a ferramenta no formato OpenAI/Ollama."""
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }

    def execute(self, db: Session | None, **kwargs) -> Any:
        """Executa a função subjacente com tratamento de dependência de banco de dados."""
        if self.requires_db:
            if db is None:
                return {"erro": "Sessão de banco de dados do tenant é necessária para esta skill."}
            return self.func(db=db, **kwargs)
        return self.func(**kwargs)


def skill(
    name: str,
    description: str,
    parameters: dict[str, Any],
    permissao: Permissao | tuple[Permissao, ...] | None,
    requires_db: bool = True,
):
    """Decorador para registrar uma função Python como uma Skill do Agente de IA.

    `permissao` é obrigatório (sem default) de propósito: toda skill nova precisa
    decidir explicitamente quem pode usá-la — passe None só para conteúdo público.
    """
    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        skill_def = SkillDefinition(
            name=name,
            description=description.strip(),
            parameters=parameters,
            func=func,
            permissao=permissao,
            requires_db=requires_db,
        )
        # Import tardio para evitar dependência circular
        from app.modules.ai.skills.registry import skill_registry
        skill_registry.register(skill_def)
        return func
    return decorator
