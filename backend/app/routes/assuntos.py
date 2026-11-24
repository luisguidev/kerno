from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import Assunto, Subject, User
from ..schemas import AssuntoCreate, AssuntoOut

router = APIRouter(prefix="/api/assuntos", tags=["assuntos"])


def owned_subject(db: DBSession, user_id: int, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if not subject or subject.user_id != user_id:
        raise HTTPException(status_code=404, detail="Matéria não encontrada")
    return subject


def owned_assunto(db: DBSession, user_id: int, assunto_id: int) -> Assunto:
    assunto = db.get(Assunto, assunto_id)
    if not assunto or assunto.user_id != user_id:
        raise HTTPException(status_code=404, detail="Assunto não encontrado")
    return assunto


@router.get("", response_model=list[AssuntoOut])
def list_assuntos(
    subject_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    owned_subject(db, user.id, subject_id)
    return db.exec(
        select(Assunto)
        .where(Assunto.user_id == user.id, Assunto.subject_id == subject_id)
        .order_by(Assunto.name)
    ).all()


@router.post("", response_model=AssuntoOut, status_code=201)
def create_assunto(
    payload: AssuntoCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    owned_subject(db, user.id, payload.subject_id)
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Informe o nome do assunto")
    name_key = name.casefold()
    exists = db.exec(
        select(Assunto).where(
            Assunto.user_id == user.id,
            Assunto.subject_id == payload.subject_id,
            Assunto.name_key == name_key,
        )
    ).first()
    if exists:
        raise HTTPException(status_code=409, detail="Já existe um assunto com esse nome")

    assunto = Assunto(
        user_id=user.id,
        subject_id=payload.subject_id,
        name=name,
        name_key=name_key,
    )
    db.add(assunto)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=409, detail="Já existe um assunto com esse nome"
        ) from exc
    db.refresh(assunto)
    return assunto
