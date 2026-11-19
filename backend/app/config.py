import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"

DEFAULT_DATABASE_URL = f"sqlite:///{BASE_DIR / 'data' / 'study.db'}"
DATABASE_URL = os.getenv("DATABASE_URL") or DEFAULT_DATABASE_URL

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

DEFAULT_SUBJECTS = [
    ("Matemática", "Matemática", "#3B82F6", 3),
    ("Física", "Natureza", "#8B5CF6", 3),
    ("Química", "Natureza", "#10B981", 3),
    ("Biologia", "Natureza", "#84CC16", 2),
    ("Humanas", "Humanas", "#F59E0B", 2),
    ("Linguagens", "Linguagens", "#EC4899", 2),
]
