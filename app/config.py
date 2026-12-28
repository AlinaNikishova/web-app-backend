"""Настройки приложения из переменных окружения."""

import logging
import os
import secrets
from pathlib import Path

from dotenv import load_dotenv

load_dotenv()


def _database_url() -> str:
    """Хостинги выдают postgres://, а SQLAlchemy нужен явный драйвер psycopg."""
    url = os.getenv("DATABASE_URL") or "sqlite:///./app.db"
    for prefix in ("postgres://", "postgresql://"):
        if url.startswith(prefix):
            return "postgresql+psycopg://" + url[len(prefix) :]
    return url


def _secret_key() -> str:
    key = os.getenv("SECRET_KEY")
    if key:
        return key
    logging.getLogger("poster").warning(
        "SECRET_KEY не задан: используется временный ключ, "
        "после перезапуска всем придётся войти заново"
    )
    return secrets.token_urlsafe(48)


APP_NAME = os.getenv("APP_NAME", "POSTER API")
DATABASE_URL = _database_url()

SECRET_KEY = _secret_key()
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "30"))
REFRESH_TOKEN_DAYS = int(os.getenv("REFRESH_TOKEN_DAYS", "7"))
BCRYPT_ROUNDS = int(os.getenv("BCRYPT_ROUNDS", "12"))

CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:3000,http://localhost:5173,http://localhost:5500",
    ).split(",")
    if origin.strip()
]

MAX_DRAFTS = int(os.getenv("MAX_DRAFTS", "10"))
FORBIDDEN_WORDS = [
    word.strip().lower()
    for word in os.getenv("FORBIDDEN_WORDS", "дурак,идиот,чёрт").split(",")
    if word.strip()
]

REPORTS_DIR = Path(os.getenv("REPORTS_DIR", "reports"))
REPORT_TTL_DAYS = int(os.getenv("REPORT_TTL_DAYS", "7"))
