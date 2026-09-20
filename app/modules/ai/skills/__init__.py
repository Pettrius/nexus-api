"""Módulo de Skills (Ferramentas de Agente) da IA IntelliData.

Os imports abaixo existem pelo efeito colateral: cada módulo registra as
suas skills no `skill_registry` ao ser importado.
"""
import app.modules.ai.skills.analise  # noqa: F401
import app.modules.ai.skills.analise_clientes  # noqa: F401
import app.modules.ai.skills.analise_financeira  # noqa: F401
import app.modules.ai.skills.financeiro  # noqa: F401
import app.modules.ai.skills.knowledge  # noqa: F401
import app.modules.ai.skills.pessoas  # noqa: F401
import app.modules.ai.skills.produtos  # noqa: F401
import app.modules.ai.skills.vendas  # noqa: F401
from app.modules.ai.skills.base import SkillDefinition, skill
from app.modules.ai.skills.registry import SkillRegistry, skill_registry

__all__ = ["SkillDefinition", "skill", "SkillRegistry", "skill_registry"]
