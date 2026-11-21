from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user, require_ai_user
from ..config import (
    AI_AUTO_MASTERY,
    AI_MASTERY_THRESHOLD,
    AI_RATE_LIMIT_PER_HOUR,
    GEMINI_MODEL,
)
from ..database import get_session
from ..models import AIAnalysis, FeynmanNote, StudyCard, Subject, User
from ..routes.cards import owned_card
from ..schemas import AnalysisResult, NoteCreate, NoteOut
from ..services.ai import AIAnalysisError, get_provider
from ..timeutil import utcnow

router = APIRouter(prefix="/api/ai", tags=["ai"])
notes_router = APIRouter(prefix="/api", tags=["feynman"])


def analysis_payload(analysis: AIAnalysis) -> dict:
    return {
        "id": analysis.id,
        "score": analysis.score,
        "strengths": analysis.strengths,
        "improvements": analysis.improvements,
        "recommendations": analysis.recommendations,
        "model": analysis.model,
        "created_at": analysis.created_at.isoformat(),
    }


def note_payload(db: DBSession, note: FeynmanNote) -> dict:
    analysis = db.exec(
        select(AIAnalysis)
        .where(AIAnalysis.note_id == note.id)
        .order_by(AIAnalysis.created_at.desc(), AIAnalysis.id.desc())
    ).first()
    return {
        "id": note.id,
        "card_id": note.card_id,
        "content": note.content,
        "created_at": note.created_at,
        "analysis": analysis_payload(analysis) if analysis else None,
    }


@notes_router.get("/cards/{card_id}/notes", response_model=list[NoteOut])
def list_notes(
    card_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    owned_card(db, user.id, card_id)
    notes = db.exec(
        select(FeynmanNote)
        .where(FeynmanNote.card_id == card_id, FeynmanNote.user_id == user.id)
        .order_by(FeynmanNote.created_at.desc(), FeynmanNote.id.desc())
    ).all()
    return [note_payload(db, note) for note in notes]


@notes_router.post("/cards/{card_id}/notes", response_model=NoteOut, status_code=201)
def create_note(
    card_id: int,
    payload: NoteCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    card = owned_card(db, user.id, card_id)
    note = FeynmanNote(
        user_id=user.id, card_id=card.id, content=payload.content.strip()
    )
    db.add(note)
    db.commit()
    db.refresh(note)
    return note_payload(db, note)


@router.post("/analyze/{note_id}", response_model=AnalysisResult)
def analyze_note(
    note_id: int,
    user: User = Depends(require_ai_user),
    db: DBSession = Depends(get_session),
):
    note = db.get(FeynmanNote, note_id)
    if not note or note.user_id != user.id:
        raise HTTPException(status_code=404, detail="Nota não encontrada")

    card = db.get(StudyCard, note.card_id)
    subject = db.get(Subject, card.subject_id) if card else None
    if not card or not subject:
        raise HTTPException(status_code=404, detail="Card da nota não encontrado")

    # O limite usa as análises já concluídas, sem depender de tabela de jobs.
    since = utcnow() - timedelta(hours=1)
    recent = db.exec(
        select(func.count())
        .select_from(AIAnalysis)
        .where(AIAnalysis.user_id == user.id, AIAnalysis.created_at >= since)
    ).one()
    if recent >= AI_RATE_LIMIT_PER_HOUR:
        raise HTTPException(status_code=429, detail="Limite de análises por hora atingido")

    try:
        result = get_provider().analyze(
            title=card.title, subject=subject.name, content=note.content
        )
    except AIAnalysisError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    db.add(
        AIAnalysis(
            user_id=user.id,
            note_id=note.id,
            score=result.score,
            strengths=result.strengths,
            improvements=result.improvements,
            recommendations=result.recommendations,
            model=GEMINI_MODEL,
        )
    )
    if AI_AUTO_MASTERY and result.score >= AI_MASTERY_THRESHOLD:
        card.status = "mastered"
        db.add(card)
    db.commit()
    return result
