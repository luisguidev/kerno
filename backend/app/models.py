from datetime import date, datetime
from typing import Optional

from sqlmodel import Field, SQLModel
from sqlalchemy import UniqueConstraint

from .timeutil import utcnow


class User(SQLModel, table=True):
    __tablename__ = "users"

    id: Optional[int] = Field(default=None, primary_key=True)
    username: str = Field(index=True, unique=True)
    email: Optional[str] = Field(default=None, index=True, unique=True)
    password_hash: str
    password_salt: str
    ai_allowed: bool = Field(default=False)
    created_at: datetime = Field(default_factory=utcnow)


class Session(SQLModel, table=True):
    __tablename__ = "sessions"

    token_hash: str = Field(primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    expires_at: datetime
    created_at: datetime = Field(default_factory=utcnow)


class AuthAttempt(SQLModel, table=True):
    """Tentativas de login/cadastro para rate limit e auditoria (sem credenciais)."""

    __tablename__ = "auth_attempts"

    id: Optional[int] = Field(default=None, primary_key=True)
    kind: str = Field(index=True)
    username: str = Field(index=True)
    ip_hash: str = Field(index=True)
    success: bool
    created_at: datetime = Field(default_factory=utcnow, index=True)


class Subject(SQLModel, table=True):
    __tablename__ = "subjects"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str
    area: str
    color_hex: str
    difficulty: int = Field(default=3)
    created_at: datetime = Field(default_factory=utcnow)


class Area(SQLModel, table=True):
    __tablename__ = "areas"
    __table_args__ = (UniqueConstraint("user_id", "name"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    name: str
    color_hex: str = Field(default="#94a3b8")
    created_at: datetime = Field(default_factory=utcnow)


class Assunto(SQLModel, table=True):
    __tablename__ = "assuntos"
    __table_args__ = (UniqueConstraint("user_id", "subject_id", "name_key"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    subject_id: int = Field(foreign_key="subjects.id", index=True)
    name: str
    name_key: str
    created_at: datetime = Field(default_factory=utcnow)


class StudyCard(SQLModel, table=True):
    __tablename__ = "study_cards"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    subject_id: int = Field(foreign_key="subjects.id", index=True)
    assunto_id: Optional[int] = Field(default=None, foreign_key="assuntos.id", index=True)
    topico: str
    description: Optional[str] = None
    status: str = Field(default="backlog", index=True)
    difficulty: int = Field(default=3)
    created_at: datetime = Field(default_factory=utcnow)
    updated_at: datetime = Field(
        default_factory=utcnow,
        sa_column_kwargs={"onupdate": utcnow},
    )


class Allocation(SQLModel, table=True):
    __tablename__ = "allocations"
    # O mesmo card pode voltar em vários dias da semana, mas não duas vezes no mesmo dia.
    __table_args__ = (UniqueConstraint("card_id", "week_start", "assigned_day"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    card_id: int = Field(foreign_key="study_cards.id", index=True)
    week_start: date = Field(index=True)
    assigned_day: int
    position_order: int = Field(default=0)
    studied_at: Optional[datetime] = None
    created_at: datetime = Field(default_factory=utcnow)


class ReviewCompletion(SQLModel, table=True):
    __tablename__ = "review_completions"
    __table_args__ = (UniqueConstraint("source_allocation_id", "review_week"),)

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    source_allocation_id: int = Field(foreign_key="allocations.id", index=True)
    review_week: date = Field(index=True)
    completed_at: datetime = Field(default_factory=utcnow)


class FeynmanNote(SQLModel, table=True):
    __tablename__ = "feynman_notes"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    card_id: int = Field(foreign_key="study_cards.id", index=True)
    content: str
    created_at: datetime = Field(default_factory=utcnow)


class AIUsage(SQLModel, table=True):
    """Reserva atômica por análise de IA, usada apenas para rate limit."""

    __tablename__ = "ai_usage"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    created_at: datetime = Field(default_factory=utcnow, index=True)


class AIAnalysis(SQLModel, table=True):
    __tablename__ = "ai_analyses"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    note_id: int = Field(foreign_key="feynman_notes.id", index=True)
    score: float
    strengths: str
    improvements: str
    recommendations: str
    model: str
    created_at: datetime = Field(default_factory=utcnow)


class MathSession(SQLModel, table=True):
    __tablename__ = "math_sessions"

    id: Optional[int] = Field(default=None, primary_key=True)
    user_id: int = Field(foreign_key="users.id", index=True)
    mode: str
    operations: str
    min_range: int
    max_range: int
    total_questions: int
    correct_answers: int = Field(default=0)
    score: int = Field(default=0)
    current_streak: int = Field(default=0)
    best_streak: int = Field(default=0)
    avg_time_seconds: float = Field(default=0.0)
    finished: bool = Field(default=False)
    played_at: datetime = Field(default_factory=utcnow)
    finished_at: Optional[datetime] = None


class MathQuestion(SQLModel, table=True):
    __tablename__ = "math_questions"

    id: Optional[int] = Field(default=None, primary_key=True)
    session_id: int = Field(foreign_key="math_sessions.id", index=True)
    payload: str
    correct_index: int
    chosen_index: Optional[int] = None
    elapsed_ms: Optional[int] = None
    points: Optional[int] = None
    answered_at: Optional[datetime] = None
