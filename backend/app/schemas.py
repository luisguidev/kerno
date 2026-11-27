from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

COMMON_PASSWORDS = {
    "1234567890",
    "123456789",
    "12345678",
    "password",
    "password123",
    "senha123",
    "senha1234",
    "qwerty123",
    "admin123",
    "letmein",
}


class UserRegister(BaseModel):
    username: str = Field(min_length=3, max_length=40)
    email: Optional[str] = Field(default=None, max_length=120)
    password: str = Field(min_length=10, max_length=200)

    @field_validator("password")
    @classmethod
    def reject_common_passwords(cls, value: str) -> str:
        if value.strip().lower() in COMMON_PASSWORDS:
            raise ValueError("Escolha uma senha menos comum")
        return value


class UserLogin(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: Optional[str] = None
    ai_allowed: bool


class SubjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    area: str = Field(min_length=1, max_length=60)
    color_hex: str = Field(default="#3B82F6", pattern=r"^#[0-9A-Fa-f]{6}$")
    difficulty: int = Field(default=3, ge=1, le=5)


class SubjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    area: Optional[str] = Field(default=None, min_length=1, max_length=60)
    color_hex: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    difficulty: Optional[int] = Field(default=None, ge=1, le=5)


class SubjectOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    area: str
    color_hex: str
    area_color_hex: Optional[str] = None
    difficulty: int


class AreaCreate(BaseModel):
    name: str = Field(min_length=1, max_length=60)
    color_hex: str = Field(default="#94a3b8", pattern=r"^#[0-9A-Fa-f]{6}$")


class AreaUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    color_hex: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")


class AreaOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    color_hex: str


class AssuntoCreate(BaseModel):
    subject_id: int
    name: str = Field(min_length=1, max_length=60)


class AssuntoOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    name: str


class CardCreate(BaseModel):
    subject_id: int
    assunto_id: int
    topico: str = Field(min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    difficulty: int = Field(default=3, ge=1, le=5)
    week_start: Optional[date] = None
    assigned_day: Optional[int] = Field(default=None, ge=0, le=6)


class CardUpdate(BaseModel):
    subject_id: Optional[int] = None
    assunto_id: Optional[int] = None
    topico: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=4000)
    difficulty: Optional[int] = Field(default=None, ge=1, le=5)


class CardOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    subject_id: int
    assunto_id: Optional[int] = None
    topico: str
    description: Optional[str] = None
    status: str
    difficulty: int
    created_at: datetime
    updated_at: datetime
    subject: Optional[SubjectOut] = None
    assunto: Optional[AssuntoOut] = None
    allocation_count: int = 0


class AllocationCreate(BaseModel):
    card_id: int
    week_start: date
    assigned_day: int = Field(ge=0, le=6)


class AllocationMove(BaseModel):
    assigned_day: int = Field(ge=0, le=6)
    position: Optional[int] = Field(default=None, ge=0)


class NoteCreate(BaseModel):
    content: str = Field(min_length=1, max_length=20000)


class NoteOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    card_id: int
    content: str
    created_at: datetime
    analysis: Optional[dict] = None


class AnalysisResult(BaseModel):
    score: float = Field(ge=0, le=10)
    strengths: str
    improvements: str
    recommendations: str


class MathStart(BaseModel):
    mode: str = Field(pattern=r"^(survival|fixed10)$")
    operations: Optional[list[str]] = Field(default=None)
    question_count: int = Field(default=10, ge=1, le=100)
    min_range: int = Field(default=1, ge=1, le=100)
    max_range: int = Field(default=100, ge=1, le=100)


class MathAnswer(BaseModel):
    question_id: int
    answer_index: int = Field(ge=0, le=3)
    elapsed_ms: int = Field(default=3000, ge=0, le=600000)


class MathQuestionOut(BaseModel):
    id: int
    display: str
    operation: str
    alternatives: list[dict]


class MathSessionOut(BaseModel):
    id: int
    mode: str
    total_questions: int
    questions: list[MathQuestionOut]


class MathAnswerOut(BaseModel):
    correct: bool
    correct_label: str
    points: int
    streak: int
    finished: bool


class MathSummary(BaseModel):
    session_id: int
    score: int
    correct_answers: int
    total_questions: int
    avg_time_seconds: float
    best_streak: int
    records: dict
