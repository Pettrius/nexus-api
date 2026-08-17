from sqlalchemy.orm import Session

from app.config import settings
from app.modules.ai.providers.base import BaseLLMProvider
from app.modules.ai.providers.gemini import GeminiProvider
from app.modules.ai.providers.ollama import OllamaProvider


def get_llm_provider(
    db: Session | None = None,
    provedor: str | None = None,
    modelo: str | None = None,
) -> BaseLLMProvider:
    """
    Factory de provedores de IA com resolução de hierarquia:
    1. Resolve se há chave configurada no Tenant ou no Servidor.
    2. Determina o provedor solicitado (ou default do tenant).
    3. Retorna a instância adequada de BaseLLMProvider.
    """
    # Import tardio para evitar dependência circular
    from app.modules.ai.config_service import get_effective_gemini_key, get_tenant_config

    gemini_key, _origem = get_effective_gemini_key(db)
    has_gemini = bool(gemini_key)

    # Provedor padrão
    escolha_padrao = "gemini" if has_gemini else "ollama"
    if db is not None:
        try:
            config = get_tenant_config(db)
            if config and config.provedor_padrao:
                escolha_padrao = config.provedor_padrao
        except Exception:
            pass

    escolha = (provedor or escolha_padrao).lower().strip()

    if escolha == "gemini":
        if not gemini_key:
            # Fallback para Ollama se Gemini não tiver chave configurada
            return OllamaProvider(model_name=modelo or settings.OLLAMA_MODEL)
        
        modelo_gemini = modelo or settings.GEMINI_MODEL or "gemini-flash-latest"
        return GeminiProvider(api_key=gemini_key, model_name=modelo_gemini)
    else:
        modelo_ollama = modelo or settings.OLLAMA_MODEL or "gemma4:e4b"
        return OllamaProvider(model_name=modelo_ollama)
