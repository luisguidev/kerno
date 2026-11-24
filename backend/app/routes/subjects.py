from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import Assunto, StudyCard, Subject, User
from ..schemas import SubjectCreate, SubjectOut, SubjectUpdate
from ..services.areas import resolve_area_name

router = APIRouter(prefix="/api/subjects", tags=["subjects"])


def owned_subject(db: DBSession, user_id: int, subject_id: int) -> Subject:
    subject = db.get(Subject, subject_id)
    if not subject or subject.user_id != user_id:
        raise HTTPException(status_code=404, detail="Matéria não encontrada")
    return subject


@router.get("", response_model=list[SubjectOut])
def list_subjects(
    user: User = Depends(current_user), db: DBSession = Depends(get_session)
):
    return db.exec(
        select(Subject).where(Subject.user_id == user.id).order_by(Subject.name)
    ).all()


@router.post("", response_model=SubjectOut, status_code=201)
def create_subject(
    payload: SubjectCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    exists = db.exec(
        select(Subject).where(Subject.user_id == user.id, Subject.name == payload.name)
    ).first()
    if exists:
        raise HTTPException(status_code=409, detail="Já existe uma matéria com esse nome")
    subject = Subject(
        user_id=user.id,
        name=payload.name,
        area=resolve_area_name(db, user.id, payload.area),
        color_hex=payload.color_hex,
        difficulty=payload.difficulty,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return subject


@router.patch("/{subject_id}", response_model=SubjectOut)
def update_subject(
    subject_id: int,
    payload: SubjectUpdate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    subject = owned_subject(db, user.id, subject_id)
    values = payload.model_dump(exclude_unset=True)
    if "area" in values:
        values["area"] = resolve_area_name(db, user.id, values["area"])
    if "name" in values:
        exists = db.exec(
            select(Subject).where(
                Subject.user_id == user.id,
                Subject.name == values["name"],
                Subject.id != subject_id,
            )
        ).first()
        if exists:
            raise HTTPException(status_code=409, detail="Já existe uma matéria com esse nome")
    for field, value in values.items():
        setattr(subject, field, value)
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return subject


@router.delete("/{subject_id}")
def delete_subject(
    subject_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    subject = owned_subject(db, user.id, subject_id)
    cards = db.exec(select(StudyCard).where(StudyCard.subject_id == subject_id)).first()
    if cards:
        raise HTTPException(
            status_code=409, detail="Exclua os cards desta matéria antes de excluí-la"
        )
    for assunto in db.exec(
        select(Assunto).where(Assunto.subject_id == subject_id)
    ).all():
        db.delete(assunto)
    db.delete(subject)
    db.commit()
    return {"ok": True}
