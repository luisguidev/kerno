import os
from pathlib import Path
from typing import Optional
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR.parent / ".env")
_front_end_override = os.getenv("FRONTEND_DIR")
FRONTEND_DIR: Optional[Path] = (
    Path(_front_end_override).expanduser()
    if _front_end_override
    else Path(__file__).resolve().parents[2] / "frontend"
).resolve()
# No deploy em services o bundle do backend não contém frontend/: as páginas
# são servidas pelo serviço estático. Localmente o diretório existe e o
# FastAPI continua servindo tudo em uma única porta.
if not FRONTEND_DIR.is_dir():
    FRONTEND_DIR = None

# `.as_posix()` mantém a URL válida tanto em Linux quanto em Windows (barras "/").
DEFAULT_DATABASE_URL = f"sqlite:///{ (BASE_DIR / 'data' / 'study.db').as_posix() }"
DB_SETUP_ON_STARTUP = os.getenv("DB_SETUP_ON_STARTUP", "auto").strip().lower()
DB_SSLMODE = os.getenv("DB_SSLMODE", "require")
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "1"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "2"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "1800"))
VERCEL = os.getenv("VERCEL", "").lower() in {"1", "true", "yes"}
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
IS_PRODUCTION = VERCEL or ENVIRONMENT in {"production", "prod"}
ENABLE_DOCS = os.getenv(
    "ENABLE_DOCS", "false" if IS_PRODUCTION else "true"
).lower() in {"1", "true", "yes"}
TRUST_PROXY = os.getenv(
    "TRUST_PROXY", "true" if VERCEL else "false"
).lower() in {"1", "true", "yes"}
LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO").upper()


def normalize_database_url(value: str, sslmode: str = DB_SSLMODE) -> str:
    normalized = value
    if normalized.startswith("postgres://"):
        normalized = "postgresql+psycopg://" + normalized[len("postgres://") :]
    elif normalized.startswith("postgresql://"):
        normalized = "postgresql+psycopg://" + normalized[len("postgresql://") :]
    if (
        normalized.startswith(("postgresql://", "postgresql+psycopg://"))
        and sslmode
        and "sslmode=" not in normalized
    ):
        separator = "&" if "?" in normalized else "?"
        normalized = f"{normalized}{separator}sslmode={sslmode}"
    return normalized


def should_setup_database() -> bool:
    if DB_SETUP_ON_STARTUP in {"1", "true", "yes"}:
        return True
    if DB_SETUP_ON_STARTUP in {"0", "false", "no"}:
        return False
    return DATABASE_URL.startswith("sqlite")


DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL)

APP_TIMEZONE = os.getenv("APP_TIMEZONE", "America/Sao_Paulo")
SESSION_MAX_AGE_DAYS = int(os.getenv("SESSION_MAX_AGE_DAYS", "7"))
COOKIE_SECURE = IS_PRODUCTION or os.getenv("COOKIE_SECURE", "false").lower() in {
    "1",
    "true",
    "yes",
}
COOKIE_SAMESITE = os.getenv("COOKIE_SAMESITE", "lax").strip().lower()
if COOKIE_SAMESITE not in {"lax", "strict", "none"}:
    raise RuntimeError(f"COOKIE_SAMESITE inválido: {COOKIE_SAMESITE}")
if COOKIE_SAMESITE == "none" and not COOKIE_SECURE:
    raise RuntimeError("COOKIE_SAMESITE=none exige COOKIE_SECURE=true")
COOKIE_NAME = os.getenv("COOKIE_NAME", "kerno_session")


def normalize_origin(value: str) -> str:
    parsed = urlparse(value)
    if parsed.scheme and parsed.netloc:
        return f"{parsed.scheme}://{parsed.netloc}"
    return value.rstrip("/")


ALLOWED_ORIGINS = [
    normalize_origin(value.strip())
    for value in os.getenv("ALLOWED_ORIGINS", "").split(",")
    if value.strip()
]

AUTH_RATE_LIMIT_WINDOW_MINUTES = int(os.getenv("AUTH_RATE_LIMIT_WINDOW_MINUTES", "15"))
AUTH_LOGIN_MAX_ATTEMPTS = int(os.getenv("AUTH_LOGIN_MAX_ATTEMPTS", "10"))
AUTH_REGISTER_MAX_PER_HOUR = int(os.getenv("AUTH_REGISTER_MAX_PER_HOUR", "5"))

AI_ENABLED = os.getenv("AI_ENABLED", "false").lower() in {"1", "true", "yes"}
AI_PROVIDER = os.getenv("AI_PROVIDER", "gemini").lower()
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-3.8-flash")
# Orçamento total da análise (inclui tentativas). Fica abaixo do maxDuration=60
# da Vercel para sobrar tempo para o restante da requisição.
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "50"))
AI_RATE_LIMIT_PER_HOUR = int(os.getenv("AI_RATE_LIMIT_PER_HOUR", "10"))

def validate_database_url() -> None:
    if IS_PRODUCTION and DATABASE_URL.startswith("sqlite"):
        raise RuntimeError(
            "DATABASE_URL Postgres é obrigatório em produção/Vercel "
            "(o filesystem é efêmero e SQLite não persiste)"
        )


validate_database_url()
if AI_ENABLED and AI_PROVIDER != "gemini":
    raise RuntimeError(f"Provedor de IA não suportado: {AI_PROVIDER}")
if AI_ENABLED and not GEMINI_API_KEY:
    raise RuntimeError("GEMINI_API_KEY é obrigatório quando AI_ENABLED=true")

DEFAULT_SUBJECTS = [
    ("Matemática", "Matemática", "#3B82F6", 3),
    ("Física", "Natureza", "#8B5CF6", 3),
    ("Química", "Natureza", "#10B981", 3),
    ("Biologia", "Natureza", "#84CC16", 2),
    ("Humanas", "Humanas", "#F59E0B", 2),
    ("Linguagens", "Linguagens", "#EC4899", 2),
]
