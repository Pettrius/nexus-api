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
    Factory de provedores de IA. Ordem de precedência:
    1. Provedor/modelo pedidos explicitamente na requisição.
    2. Configuração da empresa (tela de configuração da IA).
    3. Padrões do servidor (`settings`), a única fonte de valores padrão.
    """
    # Import tardio para evitar dependencia circular
    from app.modules.ai.config_service import get_effective_gemini_key, get_tenant_config

    gemini_key, _origem = get_effective_gemini_key(db)
    config = get_tenant_config(db) if db is not None else None

    escolha_padrao = (config.provedor_padrao if config else None) or ("gemini" if gemini_key else "ollama")
    escolha = (provedor or escolha_padrao).lower().strip()

    base_url_ollama = (config.ollama_base_url if config else None) or settings.OLLAMA_BASE_URL
    modelo_ollama_empresa = (config.ollama_modelo if config else None) or settings.OLLAMA_MODEL

    if escolha == "gemini" and gemini_key:
        modelo_gemini = modelo or (config.gemini_modelo if config else None) or settings.GEMINI_MODEL
        return GeminiProvider(api_key=gemini_key, model_name=modelo_gemini)

    # Ollama escolhido, ou Gemini pedido sem chave configurada. No segundo caso o
    # `modelo` recebido é um nome de modelo do Gemini e não serve para o Ollama.
    modelo_ollama = modelo if escolha == "ollama" and modelo else modelo_ollama_empresa
    return OllamaProvider(base_url=base_url_ollama, model_name=modelo_ollama)
