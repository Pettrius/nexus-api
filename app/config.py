from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # JWT
    JWT_SECRET: str
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Catálogo (conexão fixa)
    CATALOG_DATABASE_URL: str

    # Credencial compartilhada para bancos de tenant sem credencial própria
    TENANT_DB_USER: str
    TENANT_DB_PASSWORD: str

    # Pool de cada banco de tenant
    TENANT_POOL_SIZE: int = 3
    TENANT_MAX_OVERFLOW: int = 2

    # Descriptografia de credencial dedicada de tenant (opcional)
    FERNET_KEY: str | None = None

    # Integração com Ollama IA (Local)
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_MODEL: str = "gemma4:e4b"

    # Integração com Google Gemini (Nuvem)
    GEMINI_API_KEY: str | None = None
    GEMINI_MODEL: str = "gemini-flash-latest"


settings = Settings()