from pathlib import Path

from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, create_engine, select

from .config import (
    DATABASE_URL,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
)
from .models import AIJob, Subject
from .services.areas import resolve_area_name

is_sqlite = DATABASE_URL.startswith("sqlite")

if is_sqlite:
    db_file = DATABASE_URL.split("sqlite:///", 1)[-1]
    if db_file and db_file != ":memory:":
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        DATABASE_URL,
        connect_args={"check_same_thread": False},
        pool_pre_ping=True,
    )
else:
    connect_args = {"prepare_threshold": None} if "psycopg://" in DATABASE_URL else {}
    engine = create_engine(
        DATABASE_URL,
        connect_args=connect_args,
        pool_pre_ping=True,
        pool_size=DB_POOL_SIZE,
        max_overflow=DB_MAX_OVERFLOW,
        pool_recycle=DB_POOL_RECYCLE,
        pool_timeout=10,
    )


def ensure_ai_job_columns() -> None:
    columns = {column["name"] for column in inspect(engine).get_columns(AIJob.__tablename__)}
    statements = []
    lease_type = "DATETIME" if is_sqlite else "TIMESTAMPTZ"
    if "lease_until" not in columns:
        statements.append(f"ALTER TABLE ai_jobs ADD COLUMN lease_until {lease_type}")
    if "attempts" not in columns:
        statements.append("ALTER TABLE ai_jobs ADD COLUMN attempts INTEGER DEFAULT 0")
    if statements:
        with engine.begin() as connection:
            for statement in statements:
                connection.exec_driver_sql(statement)


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)
    ensure_ai_job_columns()
    with Session(engine) as session:
        pairs = session.exec(select(Subject.user_id, Subject.area)).all()
        for user_id, area in pairs:
            resolve_area_name(session, user_id, area)
        session.commit()


def get_session():
    with Session(engine) as session:
        yield session
