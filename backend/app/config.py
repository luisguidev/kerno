import os
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[1]
load_dotenv(BASE_DIR.parent / ".env")
_front_end_override = os.getenv("FRONTEND_DIR")
FRONTEND_DIR = (
    Path(_front_end_override).expanduser()
    if _front_end_override
    else Path(__file__).resolve().parents[2] / "frontend"
)

DEFAULT_DATABASE_URL = f"sqlite:///{BASE_DIR / 'data' / 'study.db'}"
DB_SETUP_ON_STARTUP = os.getenv("DB_SETUP_ON_STARTUP", "auto").strip().lower()
DB_SSLMODE = os.getenv("DB_SSLMODE", "require")
DB_POOL_SIZE = int(os.getenv("DB_POOL_SIZE", "1"))
DB_MAX_OVERFLOW = int(os.getenv("DB_MAX_OVERFLOW", "2"))
DB_POOL_RECYCLE = int(os.getenv("DB_POOL_RECYCLE", "1800"))
VERCEL = os.getenv("VERCEL", "").lower() in {"1", "true", "yes"}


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
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "false").lower() in {"1", "true", "yes"}
COOKIE_NAME = os.getenv("COOKIE_NAME", "kerno_session")

AI_ENABLED = os.getenv("AI_ENABLED", "false").lower() in {"1", "true", "yes"}
AI_MODE = os.getenv("AI_MODE", "local").lower()
LM_STUDIO_BASE_URL = os.getenv("LM_STUDIO_BASE_URL", "http://127.0.0.1:1234/v1")
AI_MODEL = os.getenv("AI_MODEL", "local-model")
AI_RELAY_URL = os.getenv("AI_RELAY_URL", "")
AI_RELAY_TOKEN = os.getenv("AI_RELAY_TOKEN", "")
AI_WORKER_TOKEN = os.getenv("AI_WORKER_TOKEN", "")
AI_WORKER_POLL_SECONDS = float(os.getenv("AI_WORKER_POLL_SECONDS", "3"))
AI_CLAIM_LEASE_MINUTES = int(os.getenv("AI_CLAIM_LEASE_MINUTES", "10"))
AI_TIMEOUT_SECONDS = float(os.getenv("AI_TIMEOUT_SECONDS", "60"))
AI_RATE_LIMIT_PER_HOUR = int(os.getenv("AI_RATE_LIMIT_PER_HOUR", "10"))
AI_AUTO_MASTERY = os.getenv("AI_AUTO_MASTERY", "false").lower() in {"1", "true", "yes"}
AI_MASTERY_THRESHOLD = float(os.getenv("AI_MASTERY_THRESHOLD", "8"))

if VERCEL and not os.getenv("DATABASE_URL"):
    raise RuntimeError("DATABASE_URL é obrigatório na Vercel")
if VERCEL and AI_MODE == "worker" and not AI_WORKER_TOKEN:
    raise RuntimeError("AI_WORKER_TOKEN é obrigatório na Vercel quando AI_MODE=worker")

DEFAULT_SUBJECTS = [
    ("Matemática", "Matemática", "#3B82F6", 3),
    ("Física", "Natureza", "#8B5CF6", 3),
    ("Química", "Natureza", "#10B981", 3),
    ("Biologia", "Natureza", "#84CC16", 2),
    ("Humanas", "Humanas", "#F59E0B", 2),
    ("Linguagens", "Linguagens", "#EC4899", 2),
]
