import os
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

TIMEZONE = ZoneInfo(os.getenv("APP_TIMEZONE", "America/Sao_Paulo"))
DAY_LABELS = ["Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado", "Domingo"]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def now_local() -> datetime:
    return datetime.now(TIMEZONE)


def today_local() -> date:
    return now_local().date()


def week_start(value: date) -> date:
    return value - timedelta(days=value.weekday())


def current_week_start() -> date:
    return week_start(today_local())


def parse_week(value: str) -> date:
    parsed = date.fromisoformat(value)
    if parsed.weekday() != 0:
        raise ValueError("A semana deve começar na segunda-feira")
    return parsed


def add_weeks(value: date, count: int) -> date:
    return value + timedelta(weeks=count)


def week_state(value: date) -> str:
    current = current_week_start()
    if value < current:
        return "past"
    if value > current:
        return "future"
    return "current"


def week_range(value: date) -> tuple[date, date]:
    return value, value + timedelta(days=6)
