"""Registro e Orquestrador Central de Skills para o Agente de IA."""
import json
import logging
from typing import Any

from sqlalchemy.orm import Session

from app.core.authz import AcessoUsuario
from app.core.permissions import CATALOGO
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

    def permitidas(self, acesso: AcessoUsuario) -> list[SkillDefinition]:
        """Skills que o usuário pode usar, conforme o papel dele."""
        return [
            s for s in self._skills.values()
            if all(acesso.pode(p) for p in s.permissoes_exigidas())
        ]

    def get_gemini_tools_payload(self, acesso: AcessoUsuario) -> list[dict[str, Any]]:
        """Bloco `tools` da API Gemini, só com as skills permitidas ao usuário.

        O modelo nem fica sabendo das ferramentas que o usuário não pode usar —
        assim ele não tenta chamá-las nem as oferece na resposta.
        """
        declarations = [s.to_gemini_declaration() for s in self.permitidas(acesso)]
        if not declarations:
            return []
        return [{"function_declarations": declarations}]

    def get_ollama_tools_payload(self, acesso: AcessoUsuario) -> list[dict[str, Any]]:
        """Bloco `tools` no formato Ollama / OpenAI, só com as skills permitidas."""
        return [s.to_ollama_tool() for s in self.permitidas(acesso)]

    def execute(
        self,
        name: str,
        db: Session | None,
        arguments: dict[str, Any] | str | None,
        acesso: AcessoUsuario,
    ) -> Any:
        """Executa a skill especificada com os argumentos fornecidos de forma segura."""
        skill_def = self._skills.get(name)
        if not skill_def:
            return {"erro": f"Skill '{name}' não encontrada no catálogo de habilidades disponíveis."}

        # Segunda barreira: o modelo pode alucinar o nome de uma skill que não
        # recebeu. A permissão é checada de novo na execução.
        faltantes = [p for p in skill_def.permissoes_exigidas() if not acesso.pode(p)]
        if faltantes:
            rotulo = ", ".join(CATALOGO[p].rotulo for p in faltantes)
            logger.warning(
                f"Skill '{name}' bloqueada: usuário sem {[p.value for p in faltantes]}."
            )
            return {
                "erro": (
                    f"O perfil de acesso deste usuário não inclui '{rotulo}'. "
                    "Informe que ele não tem permissão para esses dados e que deve procurar o administrador."
                )
            }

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
            return {"erro": f"Falha na execução da habilidade '{name}'."}


skill_registry = SkillRegistry()
