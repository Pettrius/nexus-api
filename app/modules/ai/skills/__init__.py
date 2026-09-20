"""Módulo de Skills (Ferramentas de Agente) da IA IntelliData."""
from app.modules.ai.skills.base import SkillDefinition, skill
from app.modules.ai.skills.registry import SkillRegistry, skill_registry

# Importa os módulos para auto-registro
import app.modules.ai.skills.produtos
import app.modules.ai.skills.vendas
import app.modules.ai.skills.financeiro
import app.modules.ai.skills.pessoas
import app.modules.ai.skills.knowledge
import app.modules.ai.skills.analise
import app.modules.ai.skills.analise_clientes
import app.modules.ai.skills.analise_financeira

__all__ = ["SkillDefinition", "skill", "SkillRegistry", "skill_registry"]
