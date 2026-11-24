import json

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import func, select

from ..auth import current_user
from ..database import get_session
from ..models import MathQuestion, MathSession, User
from ..schemas import MathAnswer, MathAnswerOut, MathSessionOut, MathStart, MathSummary
from ..services.math_generator import BASE_POINTS, OPERATIONS, fmt, generate_questions
from ..timeutil import utcnow

router = APIRouter(prefix="/api/math", tags=["math"])


def owned_session(db: DBSession, user_id: int, session_id: int) -> MathSession:
    session = db.get(MathSession, session_id)
    if not session or session.user_id != user_id:
        raise HTTPException(status_code=404, detail="Sessão não encontrada")
    return session


def question_data(question: MathQuestion) -> dict:
    return json.loads(question.payload)


def question_out(question: MathQuestion) -> dict:
    data = question_data(question)
    return {
        "id": question.id,
        "display": data["display"],
        "operation": data["operation"],
        "alternatives": [
            {"index": index, "label": fmt(value)}
            for index, value in enumerate(data["alternatives"])
        ],
    }


def finish(db: DBSession, session: MathSession) -> None:
    answered = db.exec(
        select(MathQuestion).where(MathQuestion.session_id == session.id)
    ).all()
    times = [q.elapsed_ms for q in answered if q.elapsed_ms is not None]
    session.avg_time_seconds = round(sum(times) / len(times) / 1000, 2) if times else 0.0
    session.finished = True
    session.finished_at = utcnow()
    db.add(session)


def records_for(db: DBSession, user_id: int) -> dict:
    sessions = db.exec(
        select(MathSession)
        .where(MathSession.user_id == user_id, MathSession.finished)
        .order_by(MathSession.played_at.desc())
    ).all()

    answered = {
        session_id: count
        for session_id, count in db.exec(
            select(MathQuestion.session_id, func.count(MathQuestion.id))
            .join(MathSession, MathQuestion.session_id == MathSession.id)
            .where(MathSession.user_id == user_id, MathQuestion.chosen_index.is_not(None))
            .group_by(MathQuestion.session_id)
        ).all()
    }

    def rounds_played(items: list[MathSession]) -> int:
        return sum(answered.get(session.id, 0) for session in items)

    def summarize(items: list[MathSession]) -> dict:
        timed = [s.avg_time_seconds for s in items if s.avg_time_seconds > 0]
        return {
            "best_score": max((s.score for s in items), default=0),
            "best_avg_time": min(timed) if timed else None,
            "best_streak": max((s.best_streak for s in items), default=0),
            "plays": len(items),
            "rounds": rounds_played(items),
        }

    fixed = [s for s in sessions if s.mode == "fixed10"]
    survival = [s for s in sessions if s.mode == "survival"]
    timed = [s.avg_time_seconds for s in sessions if s.avg_time_seconds > 0]
    return {
        "best_score": max((s.score for s in fixed), default=0),
        "best_avg_time": min(timed) if timed else None,
        "best_streak": max((s.best_streak for s in sessions), default=0),
        "rounds": rounds_played(sessions),
        "plays": len(sessions),
        "modes": {
            "fixed10": summarize(fixed),
            "survival": summarize(survival),
        },
        "history": [
            {
                "id": s.id,
                "mode": s.mode,
                "score": s.score,
                "correct_answers": s.correct_answers,
                "total_questions": s.total_questions,
                "avg_time_seconds": s.avg_time_seconds,
                "best_streak": s.best_streak,
                "played_at": s.played_at.isoformat(),
            }
            for s in sessions[:10]
        ],
    }


@router.post("/sessions", response_model=MathSessionOut, status_code=201)
def start_session(
    payload: MathStart,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    operations = list(dict.fromkeys(payload.operations or OPERATIONS))
    invalid = [op for op in operations if op not in OPERATIONS]
    if invalid:
        raise HTTPException(status_code=422, detail=f"Operações inválidas: {invalid}")
    if payload.min_range >= payload.max_range:
        raise HTTPException(status_code=422, detail="O valor mínimo deve ser menor que o máximo")

    count = payload.question_count if payload.mode == "fixed10" else 30
    session = MathSession(
        user_id=user.id,
        mode=payload.mode,
        operations=json.dumps(operations),
        min_range=payload.min_range,
        max_range=payload.max_range,
        total_questions=count,
    )
    db.add(session)
    db.flush()

    questions = []
    for generated in generate_questions(operations, payload.min_range, payload.max_range, count):
        question = MathQuestion(
            session_id=session.id,
            payload=json.dumps(
                {
                    "display": generated.display,
                    "operation": generated.operation,
                    "alternatives": generated.alternatives,
                    "magnitude": generated.magnitude,
                    "operand_count": generated.operand_count,
                    "correct": generated.correct,
                }
            ),
            correct_index=generated.correct_index,
        )
        db.add(question)
        questions.append(question)
    db.commit()

    for question in questions:
        db.refresh(question)
    return {
        "id": session.id,
        "mode": session.mode,
        "total_questions": count,
        "questions": [question_out(question) for question in questions],
    }


@router.post("/sessions/{session_id}/answers", response_model=MathAnswerOut)
def answer(
    session_id: int,
    payload: MathAnswer,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    session = owned_session(db, user.id, session_id)
    if session.finished:
        raise HTTPException(status_code=400, detail="Esta sessão já terminou")
    question = db.get(MathQuestion, payload.question_id)
    if not question or question.session_id != session.id:
        raise HTTPException(status_code=404, detail="Pergunta não encontrada")
    if question.chosen_index is not None:
        raise HTTPException(status_code=400, detail="Esta pergunta já foi respondida")

    data = question_data(question)
    correct = payload.answer_index == question.correct_index
    question.chosen_index = payload.answer_index
    question.elapsed_ms = payload.elapsed_ms
    points = 0
    if correct:
        base = (
            BASE_POINTS.get(data["operation"], 10)
            + min(10, data["magnitude"] // 10)
            + (data.get("operand_count", 2) - 2) * 6
        )
        seconds = payload.elapsed_ms / 1000
        speed = 0.3 + 0.7 * max(0.0, min(1.0, (15 - seconds) / 12))
        streak_bonus = 1 + min(0.5, session.current_streak * 0.1)
        points = round(base * speed * streak_bonus)
        session.score += points
        session.correct_answers += 1
        session.current_streak += 1
        session.best_streak = max(session.best_streak, session.current_streak)
    else:
        session.current_streak = 0
    question.points = points
    db.add(question)

    remaining = db.exec(
        select(MathQuestion)
        .where(
            MathQuestion.session_id == session.id,
            MathQuestion.chosen_index.is_(None),
        )
    ).all()
    answered_count = session.total_questions - len(remaining)
    finished = (session.mode == "survival" and not correct) or answered_count >= session.total_questions
    if finished:
        finish(db, session)
    db.commit()

    return {
        "correct": correct,
        "correct_label": fmt(data["alternatives"][question.correct_index]),
        "points": points,
        "streak": session.current_streak,
        "finished": finished,
    }


@router.post("/sessions/{session_id}/finish", response_model=MathSummary)
def finish_session(
    session_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    session = owned_session(db, user.id, session_id)
    if not session.finished:
        finish(db, session)
        db.commit()
    return {
        "session_id": session.id,
        "score": session.score,
        "correct_answers": session.correct_answers,
        "total_questions": session.total_questions,
        "avg_time_seconds": session.avg_time_seconds,
        "best_streak": session.best_streak,
        "records": records_for(db, user.id),
    }


@router.get("/records")
def get_records(
    user: User = Depends(current_user), db: DBSession = Depends(get_session)
):
    return records_for(db, user.id)
