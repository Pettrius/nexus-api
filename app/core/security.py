from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings


# --- Senha ---
def hash_password(senha: str) -> str:
    # bcrypt considera apenas os primeiros 72 bytes
    return bcrypt.hashpw(senha.encode()[:72], bcrypt.gensalt()).decode()


def verify_password(senha: str, senha_hash: str) -> bool:
    return bcrypt.checkpw(senha.encode()[:72], senha_hash.encode())


# --- JWT ---
def create_access_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(minutes=settings.ACCESS_TOKEN_EXPIRE_MINUTES)
    payload["type"] = "access"
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def create_refresh_token(data: dict) -> str:
    payload = data.copy()
    payload["exp"] = datetime.now(timezone.utc) + timedelta(days=settings.REFRESH_TOKEN_EXPIRE_DAYS)
    payload["type"] = "refresh"
    return jwt.encode(payload, settings.JWT_SECRET, algorithm=settings.JWT_ALGORITHM)


def decode_token(token: str) -> dict:
    # Lança jwt.PyJWTError se inválido/expirado — tratado nas dependencies.
    return jwt.decode(token, settings.JWT_SECRET, algorithms=[settings.JWT_ALGORITHM])


# --- Criptografia e Proteção de Segredos (Fernet) ---
def _fernet():
    import base64
    import hashlib
    from cryptography.fernet import Fernet

    if settings.FERNET_KEY:
        return Fernet(settings.FERNET_KEY)
    # Derivação determinística a partir do JWT_SECRET caso FERNET_KEY não esteja no .env
    derived = base64.urlsafe_b64encode(hashlib.sha256(settings.JWT_SECRET.encode()).digest())
    return Fernet(derived)


def encrypt_db_password(senha: str) -> bytes:
    return _fernet().encrypt(senha.encode())


def decrypt_db_password(cifrada: bytes) -> str:
    return _fernet().decrypt(cifrada).decode()


def encrypt_secret_text(text: str) -> str:
    """Criptografa um texto confidencial (ex: API key) retornando string em base64."""
    if not text:
        return ""
    return _fernet().encrypt(text.encode("utf-8")).decode("utf-8")


def decrypt_secret_text(encrypted_text: str) -> str:
    """Descriptografa um texto confidencial (ex: API key)."""
    if not encrypted_text:
        return ""
    return _fernet().decrypt(encrypted_text.encode("utf-8")).decode("utf-8")