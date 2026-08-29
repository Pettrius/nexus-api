"""Registro e Orquestrador Central de Skills para o Agente de IA."""
import json
import logging
from typing import Any
from sqlalchemy.orm import Session

from app.modules.ai.skills.base import SkillDefinition

logger = logging.getLogger(__name__)


class SkillRegistry:
    def __init__(self):
        self._skills: dict[str, SkillDefinition] = {}

    def register(self, skill_def: SkillDefinition) -> None:
        """Registra uma nova skill no catálogo global."""
        self._skills[skill_def.name] = skill_def

    @property
    def skills(self) -> dict[str, SkillDefinition]:
        return self._skills

    def get_gemini_declarations(self) -> list[dict[str, Any]]:
        """Retorna todas as skills no formato `function_declarations` do Google Gemini."""
        self.ensure_skills_loaded()
        return [s.to_gemini_declaration() for s in self._skills.values()]

    def get_gemini_tools_payload(self) -> list[dict[str, Any]]:
        """Retorna o bloco `tools` completo para chamadas da API Gemini."""
        declarations = self.get_gemini_declarations()
        if not declarations:
            return []
        return [{"function_declarations": declarations}]

    def get_ollama_tools_payload(self) -> list[dict[str, Any]]:
        """Retorna o bloco `tools` no formato padrão Ollama / OpenAI."""
        self.ensure_skills_loaded()
        return [s.to_ollama_tool() for s in self._skills.values()]

    def execute(self, name: str, db: Session | None, arguments: dict[str, Any] | str | None) -> Any:
        """Executa a skill especificada com os argumentos fornecidos de forma segura."""
        self.ensure_skills_loaded()
        skill_def = self._skills.get(name)
        if not skill_def:
            return {"erro": f"Skill '{name}' não encontrada no catálogo de habilidades disponíveis."}

        # Trata argumentos passados como string JSON (caso do Ollama/Gemini em alguns formatos)
        parsed_args = {}
        if isinstance(arguments, str):
            try:
                parsed_args = json.loads(arguments) if arguments.strip() else {}
            except Exception as exc:
                return {"erro": f"Erro ao decodificar argumentos da skill '{name}': {str(exc)}"}
        elif isinstance(arguments, dict):
            parsed_args = arguments or {}

        try:
            return skill_def.execute(db=db, **parsed_args)
        except TypeError as type_err:
            logger.warning(f"Argumentos inválidos para skill {name}: {parsed_args} - {str(type_err)}")
            return {"erro": f"Parâmetros incompatíveis para a habilidade '{name}': {str(type_err)}"}
        except Exception as exc:
            logger.exception(f"Erro ao executar a skill '{name}': {str(exc)}")
            return {"erro": f"Falha na execução da habilidade '{name}': {str(exc)}"}

    def ensure_skills_loaded(self) -> None:
        """Garante que todos os módulos de skills foram importados e registrados."""
        if len(self._skills) < 5:
            try:
                import app.modules.ai.skills.produtos
                import app.modules.ai.skills.vendas
                import app.modules.ai.skills.financeiro
                import app.modules.ai.skills.pessoas
                import app.modules.ai.skills.knowledge
            except Exception as exc:
                logger.error(f"Erro ao carregar módulos de skills: {exc}")


skill_registry = SkillRegistry()
