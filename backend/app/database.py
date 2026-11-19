from pathlib import Path

from sqlalchemy import inspect
from sqlmodel import Session, SQLModel, create_engine, select

from .config import DATABASE_URL
from .models import AIJob, Subject
from .services.areas import resolve_area_name

if DATABASE_URL.startswith("sqlite"):
    db_file = DATABASE_URL.split("sqlite:///", 1)[-1]
    if db_file and db_file != ":memory:":
        Path(db_file).parent.mkdir(parents=True, exist_ok=True)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)


def ensure_ai_job_columns() -> None:
    columns = {column["name"] for column in inspect(engine).get_columns(AIJob.__tablename__)}
    statements = []
    if "lease_until" not in columns:
        statements.append("ALTER TABLE ai_jobs ADD COLUMN lease_until TIMESTAMP")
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
