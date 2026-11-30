from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user, require_ai_user
from ..config import AI_RATE_LIMIT_PER_HOUR, GEMINI_MODEL
from ..database import get_session, lock_keys
from ..models import AIAnalysis, AIUsage, Assunto, FeynmanNote, StudyCard, Subject, User
from ..routes.cards import owned_card
from ..schemas import AnalysisResult, NoteCreate, NoteOut
from ..security import security_log
from ..services.ai import AIAnalysisError, clean_fragment, get_provider, looks_like_prompt_leak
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
    content = clean_fragment(payload.content)
    if not content:
        raise HTTPException(status_code=422, detail="A explicação não pode ficar vazia")
    note = FeynmanNote(user_id=user.id, card_id=card.id, content=content)
    db.add(note)
    db.commit()
    db.refresh(note)
    security_log("note.created", user_id=user.id, card_id=card.id)
    return note_payload(db, note)


@router.post("/analyze/{note_id}", response_model=AnalysisResult)
def analyze_note(
    note_id: int,
    request: Request,
    user: User = Depends(require_ai_user),
    db: DBSession = Depends(get_session),
):
    note = db.get(FeynmanNote, note_id)
    if not note or note.user_id != user.id:
        security_log("ai.analyze.denied", request=request, reason="note_not_owned")
        raise HTTPException(status_code=404, detail="Nota não encontrada")

    card = db.get(StudyCard, note.card_id)
    subject = db.get(Subject, card.subject_id) if card else None
    if not card or card.user_id != user.id or not subject or subject.user_id != user.id:
        security_log("ai.analyze.denied", request=request, reason="card_not_owned")
        raise HTTPException(status_code=404, detail="Card da nota não encontrado")
    assunto = db.get(Assunto, card.assunto_id) if card.assunto_id else None
    assunto_name = assunto.name if assunto and assunto.user_id == user.id else "—"
    if not clean_fragment(note.content):
        raise HTTPException(status_code=422, detail="A explicação está vazia")

    # Reserva atômica do limite: contagem + INSERT na mesma transação travada.
    # A reserva é confirmada antes da chamada externa para não segurar lock de
    # banco durante o Gemini; se a análise falhar, ela é devolvida.
    lock_keys(db, f"kerno:ai:user:{user.id}")
    since = utcnow() - timedelta(hours=1)
    recent = db.exec(
        select(func.count())
        .select_from(AIUsage)
        .where(AIUsage.user_id == user.id, AIUsage.created_at >= since)
    ).one()
    if recent >= AI_RATE_LIMIT_PER_HOUR:
        security_log("ai.rate_limited", request=request, user_id=user.id)
        raise HTTPException(status_code=429, detail="Limite de análises por hora atingido")
    usage = AIUsage(user_id=user.id)
    db.add(usage)
    db.commit()
    db.refresh(usage)

    def release_usage() -> None:
        db.delete(usage)
        db.commit()

    try:
        result = get_provider().analyze(
            topico=card.topico,
            materia=subject.name,
            assunto=assunto_name,
            content=note.content,
        )
        if looks_like_prompt_leak(result):
            security_log("ai.prompt_leak_detected", request=request, user_id=user.id)
            raise AIAnalysisError(
                "Não foi possível concluir a análise com a IA.", 502
            )
    except AIAnalysisError as exc:
        release_usage()
        security_log("ai.analyze.failed", request=request, status=exc.status_code)
        detail = (
            str(exc)
            if exc.status_code == 429
            else "Não foi possível concluir a análise com a IA."
        )
        raise HTTPException(status_code=exc.status_code, detail=detail) from exc
    except Exception:
        release_usage()
        raise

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
    db.commit()
    security_log("ai.analyze.success", request=request, user_id=user.id, note_id=note.id)
    return result
