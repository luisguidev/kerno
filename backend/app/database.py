from pathlib import Path

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel, create_engine, select

from .config import (
    DATABASE_URL,
    DB_MAX_OVERFLOW,
    DB_POOL_RECYCLE,
    DB_POOL_SIZE,
)
from .models import Subject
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


def migrate_allocations(target_engine: Engine) -> None:
    """Troca a unicidade (card, semana) por (card, semana, dia) em bancos antigos.

    ``create_all`` não altera tabelas existentes, então a migração precisa ser
    explícita e idempotente. Duplicatas no mesmo dia são descartadas antes de
    criar a nova restrição.
    """
    inspector = inspect(target_engine)
    if "allocations" not in inspector.get_table_names():
        return

    old_key = frozenset({"card_id", "week_start"})
    new_key = frozenset({"card_id", "week_start", "assigned_day"})
    existing = {
        frozenset(constraint["column_names"])
        for constraint in inspector.get_unique_constraints("allocations")
    }
    if old_key not in existing or new_key in existing:
        return

    with target_engine.begin() as connection:
        if target_engine.dialect.name == "sqlite":
            connection.exec_driver_sql("PRAGMA foreign_keys = OFF")
            connection.exec_driver_sql(
                """CREATE TABLE allocations_migration (
                     id INTEGER NOT NULL PRIMARY KEY,
                     user_id INTEGER NOT NULL,
                     card_id INTEGER NOT NULL,
                     week_start DATE NOT NULL,
                     assigned_day INTEGER NOT NULL,
                     position_order INTEGER NOT NULL DEFAULT 0,
                     studied_at DATETIME,
                     created_at DATETIME NOT NULL,
                     UNIQUE (card_id, week_start, assigned_day)
                   )"""
            )
            connection.exec_driver_sql(
                """INSERT INTO allocations_migration
                     (id, user_id, card_id, week_start, assigned_day,
                      position_order, studied_at, created_at)
                   SELECT id, user_id, card_id, week_start, assigned_day,
                          position_order, studied_at, created_at
                   FROM allocations
                   WHERE id IN (
                     SELECT MIN(id) FROM allocations
                     GROUP BY card_id, week_start, assigned_day
                   )"""
            )
            connection.exec_driver_sql("DROP TABLE allocations")
            connection.exec_driver_sql(
                "ALTER TABLE allocations_migration RENAME TO allocations"
            )
            for column in ("user_id", "card_id", "week_start"):
                connection.exec_driver_sql(
                    f"CREATE INDEX ix_allocations_{column} ON allocations ({column})"
                )
            connection.exec_driver_sql("PRAGMA foreign_keys = ON")
        else:
            for constraint in inspect(connection).get_unique_constraints("allocations"):
                if frozenset(constraint["column_names"]) == old_key and constraint["name"]:
                    name = constraint["name"].replace('"', '""')
                    connection.exec_driver_sql(
                        f'ALTER TABLE allocations DROP CONSTRAINT "{name}"'
                    )
            connection.exec_driver_sql(
                """DELETE FROM allocations a USING allocations b
                   WHERE a.id > b.id
                     AND a.card_id = b.card_id
                     AND a.week_start = b.week_start
                     AND a.assigned_day = b.assigned_day"""
            )
            connection.exec_driver_sql(
                "ALTER TABLE allocations ADD CONSTRAINT uq_allocations_card_week_day "
                "UNIQUE (card_id, week_start, assigned_day)"
            )


def migrate_topics(target_engine: Engine) -> None:
    """Adapta cards antigos para assunto_id + tópico sem perder dados."""
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    if "study_cards" not in tables:
        return

    columns = {column["name"] for column in inspector.get_columns("study_cards")}
    with target_engine.begin() as connection:
        if "title" in columns and "topico" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE study_cards RENAME COLUMN title TO topico"
            )
        if "assunto_id" not in columns:
            reference = "" if target_engine.dialect.name == "sqlite" else " REFERENCES assuntos(id)"
            connection.exec_driver_sql(
                f"ALTER TABLE study_cards ADD COLUMN assunto_id INTEGER{reference}"
            )
        indexes = {index["name"] for index in inspect(connection).get_indexes("study_cards")}
        if "ix_study_cards_assunto_id" not in indexes:
            connection.exec_driver_sql(
                "CREATE INDEX ix_study_cards_assunto_id ON study_cards (assunto_id)"
            )

        if "assuntos" in tables:
            unique_keys = {
                frozenset(constraint["column_names"])
                for constraint in inspect(connection).get_unique_constraints("assuntos")
            }
            key = frozenset({"user_id", "subject_id", "name_key"})
            if key not in unique_keys:
                connection.exec_driver_sql(
                    "CREATE UNIQUE INDEX uq_assuntos_user_subject_name_key "
                    "ON assuntos (user_id, subject_id, name_key)"
                )


def migrate_areas(target_engine: Engine) -> None:
    """Adiciona cor às áreas e preenche a partir das matérias existentes."""
    inspector = inspect(target_engine)
    tables = inspector.get_table_names()
    if "areas" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("areas")}
    with target_engine.begin() as connection:
        if "color_hex" not in columns:
            connection.exec_driver_sql(
                "ALTER TABLE areas ADD COLUMN color_hex VARCHAR NOT NULL DEFAULT '#94a3b8'"
            )
        # Preenche cor da área com a cor da primeira matéria da área (se existir).
        if "subjects" in tables:
            connection.exec_driver_sql(
                """
                UPDATE areas
                SET color_hex = (
                    SELECT s.color_hex FROM subjects s
                    WHERE s.user_id = areas.user_id AND s.area = areas.name
                    ORDER BY s.id
                    LIMIT 1
                )
                WHERE (color_hex IS NULL OR color_hex = '#94a3b8')
                  AND EXISTS (
                    SELECT 1 FROM subjects s
                    WHERE s.user_id = areas.user_id AND s.area = areas.name
                  )
                """
            )


def create_db_and_tables() -> None:
    SQLModel.metadata.create_all(engine)
    migrate_allocations(engine)
    migrate_topics(engine)
    migrate_areas(engine)
    with Session(engine) as session:
        from .models import Area

        pairs = session.exec(select(Subject.user_id, Subject.area, Subject.color_hex)).all()
        for user_id, area, color_hex in pairs:
            resolve_area_name(session, user_id, area)
        session.commit()
        # Garante que áreas sem cor personalizada herdem cor de uma matéria.
        areas = session.exec(select(Area)).all()
        for area in areas:
            if area.color_hex and area.color_hex != "#94a3b8":
                continue
            subject = session.exec(
                select(Subject).where(
                    Subject.user_id == area.user_id, Subject.area == area.name
                )
            ).first()
            if subject and subject.color_hex:
                area.color_hex = subject.color_hex
                session.add(area)
        session.commit()


def lock_keys(db: Session, *keys: str) -> None:
    """Serializa contagens de limite no Postgres; no SQLite nada é feito.

    O lock é de transação: quem chama deve commitar (ou encerrar a sessão)
    para liberá-lo. Mantê-lo apenas durante a contagem/inserção evita
    segurar o lock enquanto uma chamada externa acontece.
    """
    if db.get_bind().dialect.name != "postgresql":
        return
    for key in sorted(set(keys)):
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext(:key))"), {"key": key})


def get_session():
    with Session(engine) as session:
        yield session
