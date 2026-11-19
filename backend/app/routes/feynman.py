import hmac
import json
from datetime import timedelta
from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from sqlalchemy import and_, or_
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user, require_ai_user
from ..config import (
    AI_AUTO_MASTERY,
    AI_CLAIM_LEASE_MINUTES,
    AI_MASTERY_THRESHOLD,
    AI_MODE,
    AI_RATE_LIMIT_PER_HOUR,
    AI_WORKER_TOKEN,
)
from ..database import engine, get_session
from ..models import AIAnalysis, AIJob, FeynmanNote, StudyCard, Subject, User
from ..routes.cards import owned_card
from ..schemas import AnalysisResult, JobOut, NoteCreate, NoteOut, WorkerClaimOut, WorkerFailIn
from ..services.ai import get_provider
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


def require_worker(request: Request) -> None:
    if not AI_WORKER_TOKEN:
        raise HTTPException(status_code=503, detail="Worker não configurado no servidor")
    authorization = request.headers.get("Authorization", "").encode()
    expected = f"Bearer {AI_WORKER_TOKEN}".encode()
    if not hmac.compare_digest(authorization, expected):
        raise HTTPException(status_code=401, detail="Token de worker inválido")


def claim_is_valid(job: AIJob) -> bool:
    return job.status == "running" and bool(
        job.lease_until and job.lease_until > utcnow()
    )


def persist_analysis(db: DBSession, job: AIJob, result: AnalysisResult) -> None:
    note = db.get(FeynmanNote, job.note_id)
    card = db.get(StudyCard, note.card_id) if note else None
    db.add(
        AIAnalysis(
            user_id=job.user_id,
            note_id=job.note_id,
            score=result.score,
            strengths=result.strengths,
            improvements=result.improvements,
            recommendations=result.recommendations,
            model="llm-lm-studio",
        )
    )
    job.result_json = result.model_dump_json()
    job.status = "done"
    job.error = None
    job.lease_until = None
    db.add(job)
    if AI_AUTO_MASTERY and result.score >= AI_MASTERY_THRESHOLD and card:
        card.status = "mastered"
        db.add(card)
    db.commit()


def fail_job(db: DBSession, job: AIJob, message: str, requeue: bool = False) -> None:
    job.status = "pending" if requeue else "error"
    job.error = message[:1000]
    job.lease_until = None
    db.add(job)
    db.commit()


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


def run_job(job_id: str, note_id: int, user_id: int, card_id: int) -> None:
    with DBSession(engine) as db:
        job = db.get(AIJob, job_id)
        note = db.get(FeynmanNote, note_id)
        card = db.get(StudyCard, card_id)
        subject = db.get(Subject, card.subject_id) if card else None
        if not job or not note or not card or not subject:
            return
        job.status = "running"
        job.lease_until = utcnow() + timedelta(minutes=AI_CLAIM_LEASE_MINUTES)
        db.add(job)
        db.commit()
        try:
            result: AnalysisResult = get_provider().analyze(
                title=card.title, subject=subject.name, content=note.content
            )
            persist_analysis(db, job, result)
        except Exception as exc:
            fail_job(db, job, str(exc))


@router.post("/analyze/{note_id}", response_model=JobOut, status_code=202)
def analyze_note(
    note_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_ai_user),
    db: DBSession = Depends(get_session),
):
    note = db.get(FeynmanNote, note_id)
    if not note or note.user_id != user.id:
        raise HTTPException(status_code=404, detail="Nota não encontrada")
    since = utcnow() - timedelta(hours=1)
    recent = db.exec(
        select(AIJob).where(AIJob.user_id == user.id, AIJob.created_at >= since)
    ).all()
    if len(recent) >= AI_RATE_LIMIT_PER_HOUR:
        raise HTTPException(status_code=429, detail="Limite de análises por hora atingido")

    job = AIJob(id=str(uuid4()), user_id=user.id, note_id=note_id)
    db.add(job)
    db.commit()
    if AI_MODE != "worker":
        background_tasks.add_task(run_job, job.id, note_id, user.id, note.card_id)
    return {"id": job.id, "status": job.status}


@router.get("/worker/claim", response_model=WorkerClaimOut)
def claim_job(
    db: DBSession = Depends(get_session),
    _: None = Depends(require_worker),
):
    now = utcnow()
    query = (
        select(AIJob)
        .where(
            or_(
                AIJob.status == "pending",
                and_(AIJob.status == "running", AIJob.lease_until <= now),
            )
        )
        .order_by(AIJob.created_at, AIJob.id)
    )
    if db.get_bind().dialect.name != "sqlite":
        query = query.with_for_update(skip_locked=True)
    job = db.exec(query).first()
    if not job:
        return WorkerClaimOut()

    note = db.get(FeynmanNote, job.note_id)
    card = db.get(StudyCard, note.card_id) if note else None
    subject = db.get(Subject, card.subject_id) if card else None
    if not note or not card or not subject:
        fail_job(db, job, "Dados da análise não encontrados")
        return WorkerClaimOut()

    job.status = "running"
    job.lease_until = now + timedelta(minutes=AI_CLAIM_LEASE_MINUTES)
    job.attempts += 1
    job.error = None
    db.add(job)
    db.commit()
    return WorkerClaimOut(
        job_id=job.id,
        title=card.title,
        subject=subject.name,
        content=note.content,
    )


@router.post("/worker/{job_id}/result", response_model=JobOut)
def submit_result(
    job_id: str,
    payload: AnalysisResult,
    db: DBSession = Depends(get_session),
    _: None = Depends(require_worker),
):
    job = db.get(AIJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado")
    if not claim_is_valid(job):
        raise HTTPException(status_code=409, detail="Job não está mais disponível")
    persist_analysis(db, job, payload)
    return {
        "id": job.id,
        "status": job.status,
        "result": json.loads(job.result_json) if job.result_json else None,
    }


@router.post("/worker/{job_id}/fail", response_model=JobOut)
def fail_worker_job(
    job_id: str,
    payload: WorkerFailIn,
    db: DBSession = Depends(get_session),
    _: None = Depends(require_worker),
):
    job = db.get(AIJob, job_id)
    if not job:
        raise HTTPException(status_code=404, detail="Job não encontrado")
    if not claim_is_valid(job):
        raise HTTPException(status_code=409, detail="Job não está mais disponível")
    fail_job(db, job, payload.error, requeue=payload.requeue)
    return {"id": job.id, "status": job.status, "error": job.error}


@router.get("/jobs/{job_id}", response_model=JobOut)
def get_job(
    job_id: str,
    user: User = Depends(require_ai_user),
    db: DBSession = Depends(get_session),
):
    job = db.get(AIJob, job_id)
    if not job or job.user_id != user.id:
        raise HTTPException(status_code=404, detail="Job não encontrado")
    result = json.loads(job.result_json) if job.result_json else None
    return {"id": job.id, "status": job.status, "result": result, "error": job.error}
