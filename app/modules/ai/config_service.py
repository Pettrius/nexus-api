import contextlib
import logging
from datetime import datetime

import httpx
from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.config import settings
from app.core.security import decrypt_secret_text, encrypt_secret_text
from app.modules.ai.models import AIConfiguracao
from app.modules.ai.schemas import AIConfiguracaoUpdate

logger = logging.getLogger(__name__)


def mask_api_key(key: str) -> str:
    """Mascara uma chave de API para visualização segura no frontend."""
    if not key or len(key) < 10:
        return "********"
    return f"{key[:8]}...****...{key[-4:]}"


def get_or_create_tenant_config(db: Session) -> AIConfiguracao:
    """Obtém ou inicializa a configuração de IA do tenant."""
    config = db.scalar(select(AIConfiguracao).limit(1))
    if not config:
        config = AIConfiguracao(
            provedor_padrao="gemini" if settings.GEMINI_API_KEY else "ollama",
            gemini_modelo=settings.GEMINI_MODEL,
            ollama_modelo=settings.OLLAMA_MODEL,
        )
        db.add(config)
        db.commit()
        db.refresh(config)
    return config


def get_tenant_config(db: Session) -> AIConfiguracao:
    """Alias direto para get_or_create_tenant_config."""
    return get_or_create_tenant_config(db)


def _config_do_tenant(db: Session | None) -> AIConfiguracao | None:
    """Lê a configuração de IA da empresa sem derrubar quem só queria os padrões."""
    if db is None:
        return None
    try:
        return db.scalar(select(AIConfiguracao).limit(1))
    except SQLAlchemyError:
        logger.exception("Falha ao ler a configuração de IA da empresa")
        return None


def get_effective_gemini_key(db: Session | None = None) -> tuple[str | None, str]:
    """
    Retorna (chave_descriptografada, origem).
    Origem pode ser: 'tenant' (configurada pela empresa), 'servidor' (.env global) ou 'nenhuma'.
    """
    config = _config_do_tenant(db)
    if config and config.gemini_api_key_cifrada:
        try:
            key = decrypt_secret_text(config.gemini_api_key_cifrada).strip()
            if key:
                return key, "tenant"
        except Exception:
            # Recair na chave do servidor é aceitável; o silêncio não era: uma
            # chave cifrada com outra FERNET_KEY virava "IA sem configuração".
            logger.exception("Não foi possível decifrar a chave do Gemini da empresa")

    if settings.GEMINI_API_KEY and len(settings.GEMINI_API_KEY.strip()) > 5:
        return settings.GEMINI_API_KEY.strip(), "servidor"

    return None, "nenhuma"


def test_gemini_key(api_key: str) -> dict:
    """Testa a conectividade com a API do Google Gemini usando uma chave específica."""
    key_limpa = api_key.strip()
    url = "https://generativelanguage.googleapis.com/v1beta/models"
    try:
        with httpx.Client(timeout=15.0) as client:
            # Chave no cabeçalho, nunca na URL (URLs vão parar em logs).
            resp = client.get(url, headers={"x-goog-api-key": key_limpa})
            if resp.status_code == 200:
                models_data = resp.json().get("models", [])
                modelos = [
                    m["name"].replace("models/", "")
                    for m in models_data
                    if "generateContent" in m.get("supportedGenerationMethods", [])
                ]
                return {
                    "valida": True,
                    "mensagem": "Chave do Google Gemini validada com sucesso!",
                    "modelos_disponiveis": modelos[:10],
                }
            else:
                err_msg = resp.text
                with contextlib.suppress(ValueError, AttributeError):
                    err_msg = resp.json().get("error", {}).get("message", resp.text)
                return {
                    "valida": False,
                    "mensagem": f"Erro de validação: {err_msg}",
                    "modelos_disponiveis": [],
                }
    except Exception as exc:
        logger.warning("Falha ao validar a chave do Gemini: %s", exc, exc_info=True)
        return {
            "valida": False,
            "mensagem": f"Erro ao conectar com a API do Gemini: {str(exc)}",
            "modelos_disponiveis": [],
        }


def get_tenant_config_schema(db: Session) -> dict:
    """Retorna os dados de configuração de IA do tenant com a chave mascarada."""
    config = get_or_create_tenant_config(db)
    key_efetiva, origem = get_effective_gemini_key(db)
    return {
        "provedor_padrao": config.provedor_padrao,
        "gemini_api_key_configurada": bool(key_efetiva),
        "gemini_api_key_mascarada": mask_api_key(key_efetiva) if key_efetiva else None,
        "gemini_modelo": config.gemini_modelo,
        "ollama_modelo": config.ollama_modelo,
        "ollama_base_url": getattr(config, "ollama_base_url", None) or settings.OLLAMA_BASE_URL,
        "origem_chave_gemini": origem,
        "atualizado_em": config.atualizado_em,
    }


def update_tenant_config(db: Session, dados: AIConfiguracaoUpdate) -> dict:
    """Atualiza as preferências de IA do tenant (provedor padrão, modelos e chave do Gemini)."""
    config = get_or_create_tenant_config(db)

    if dados.provedor_padrao is not None:
        config.provedor_padrao = dados.provedor_padrao
    if dados.gemini_modelo is not None:
        config.gemini_modelo = dados.gemini_modelo.strip()
    if dados.ollama_modelo is not None:
        config.ollama_modelo = dados.ollama_modelo.strip()
    if dados.ollama_base_url is not None:
        config.ollama_base_url = dados.ollama_base_url.strip() or None

    if dados.remover_gemini_api_key:
        config.gemini_api_key_cifrada = None
    elif dados.gemini_api_key is not None:
        chave_limpa = dados.gemini_api_key.strip()
        if chave_limpa:
            resultado_teste = test_gemini_key(chave_limpa)
            if not resultado_teste["valida"]:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=f"A chave do Google Gemini fornecida é inválida: {resultado_teste['mensagem']}",
                )
            config.gemini_api_key_cifrada = encrypt_secret_text(chave_limpa)

    config.atualizado_em = datetime.now()
    db.commit()
    db.refresh(config)
    return get_tenant_config_schema(db)


def get_installed_ollama_models(ollama_url: str | None = None) -> list[str]:
    """Consulta os modelos realmente baixados e instalados no Ollama local."""
    url = (ollama_url or settings.OLLAMA_BASE_URL).rstrip("/") + "/api/tags"
    try:
        with httpx.Client(timeout=2.0) as client:
            resp = client.get(url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                return models
    except httpx.HTTPError:
        # Ollama desligado é o caso comum: a tela mostra a lista padrão.
        logger.debug("Ollama não respondeu em %s", url)
    except ValueError:
        logger.warning("Resposta inválida de %s ao listar modelos do Ollama", url)
    return []


def get_available_providers(db: Session | None = None) -> dict:
    """Retorna os provedores de IA e modelos disponíveis considerando a configuração do tenant."""
    gemini_key, _origem = get_effective_gemini_key(db)
    gemini_disponivel = bool(gemini_key)

    # Consulta modelos locais instalados no Ollama do tenant
    config = _config_do_tenant(db)
    tenant_ollama_url = settings.OLLAMA_BASE_URL
    if config and config.ollama_base_url:
        tenant_ollama_url = config.ollama_base_url

    ollama_modelos_instalados = get_installed_ollama_models(tenant_ollama_url)
    ollama_disponivel = len(ollama_modelos_instalados) > 0
    if not ollama_modelos_instalados:
        ollama_modelos_instalados = ["granite4.2:8b", "granite3.2", "granite3.2:8b", "gemma4:e4b"]

    provedor_padrao = "gemini" if gemini_disponivel else "ollama"
    modelo_gemini_padrao = settings.GEMINI_MODEL

    # Se o modelo padrão configurado não estiver instalado, seleciona o primeiro instalado
    modelo_ollama_padrao = settings.OLLAMA_MODEL
    if ollama_modelos_instalados and modelo_ollama_padrao not in ollama_modelos_instalados:
        modelo_ollama_padrao = ollama_modelos_instalados[0]

    if config:
        if config.provedor_padrao:
            provedor_padrao = config.provedor_padrao
        if config.gemini_modelo:
            modelo_gemini_padrao = config.gemini_modelo
        if config.ollama_modelo:
            modelo_ollama_padrao = config.ollama_modelo

    provedores = [
        {
            "id": "gemini",
            "nome": "Google Gemini (Nuvem)",
            "descricao": "Alta performance, raciocínio avançado em nuvem e respostas quase instantâneas.",
            "disponivel": gemini_disponivel,
            "icone": "sparkles",
            "modelos": ["gemini-3.5-flash", "gemini-3.6-flash", "gemini-3.7-flash"],
            "modelo_padrao": modelo_gemini_padrao,
        },
        {
            "id": "ollama",
            "nome": "Ollama (IA Local Privada)",
            "descricao": "Execução 100% offline e privada no servidor local da empresa com suporte nativo a Tool Calling.",
            "disponivel": ollama_disponivel,
            "icone": "cpu",
            "modelos": ollama_modelos_instalados,
            "modelo_padrao": modelo_ollama_padrao,
        },
    ]

    return {
        "provedor_padrao": provedor_padrao,
        "provedores": provedores,
    }


def test_ollama_connection(ollama_url: str | None = None) -> dict:
    """Testa a conectividade com o servidor Ollama (local ou rede) e lista os modelos disponíveis."""
    target_url = (ollama_url or settings.OLLAMA_BASE_URL).strip().rstrip("/")
    tags_url = f"{target_url}/api/tags"
    try:
        with httpx.Client(timeout=4.0) as client:
            resp = client.get(tags_url)
            if resp.status_code == 200:
                data = resp.json()
                models = [m.get("name") for m in data.get("models", []) if m.get("name")]
                return {
                    "online": True,
                    "mensagem": f"Servidor Ollama conectado com sucesso em {target_url}!",
                    "modelos_disponiveis": models,
                }
            else:
                return {
                    "online": False,
                    "mensagem": f"O servidor respondeu com status {resp.status_code}: {resp.text[:120]}",
                    "modelos_disponiveis": [],
                }
    except Exception as exc:
        logger.info("Ollama inacessível em %s: %s", target_url, exc)
        return {
            "online": False,
            "mensagem": f"Não foi possível conectar ao servidor Ollama em {target_url}. Verifique se o serviço está em execução.",
            "modelos_disponiveis": [],
        }
