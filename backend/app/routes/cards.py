from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import (
    AIAnalysis,
    Allocation,
    Assunto,
    FeynmanNote,
    ReviewCompletion,
    StudyCard,
    Subject,
    User,
)
from ..routes.assuntos import owned_assunto
from ..schemas import CardCreate, CardOut, CardUpdate
from ..timeutil import utcnow
from .weeks import allocate_card

router = APIRouter(prefix="/api/cards", tags=["cards"])


def owned_card(db: DBSession, user_id: int, card_id: int) -> StudyCard:
    card = db.get(StudyCard, card_id)
    if not card or card.user_id != user_id:
        raise HTTPException(status_code=404, detail="Card não encontrado")
    return card


def subject_payload(subject: Subject | None, area_color: str | None = None) -> dict | None:
    if not subject:
        return None
    return {
        "id": subject.id,
        "name": subject.name,
        "area": subject.area,
        "color_hex": subject.color_hex,
        "area_color_hex": area_color,
        "difficulty": subject.difficulty,
    }


def assunto_payload(assunto: Assunto | None) -> dict | None:
    if not assunto:
        return None
    return {"id": assunto.id, "subject_id": assunto.subject_id, "name": assunto.name}


def hierarchy_maps(db: DBSession, user_id: int) -> tuple[dict, dict]:
    from ..models import Area

    area_colors = {
        area.name: area.color_hex
        for area in db.exec(select(Area).where(Area.user_id == user_id)).all()
    }
    subjects = {
        subject.id: subject_payload(subject, area_colors.get(subject.area))
        for subject in db.exec(
            select(Subject).where(Subject.user_id == user_id)
        ).all()
    }
    assuntos = {
        assunto.id: assunto_payload(assunto)
        for assunto in db.exec(
            select(Assunto).where(Assunto.user_id == user_id)
        ).all()
    }
    return subjects, assuntos


def card_payload(
    db: DBSession, card: StudyCard, subjects: dict, assuntos: dict
) -> dict:
    allocations = db.exec(
        select(Allocation).where(Allocation.card_id == card.id)
    ).all()
    return {
        "id": card.id,
        "subject_id": card.subject_id,
        "assunto_id": card.assunto_id,
        "topico": card.topico,
        "description": card.description,
        "status": card.status,
        "difficulty": card.difficulty,
        "created_at": card.created_at,
        "updated_at": card.updated_at,
        "subject": subjects.get(card.subject_id),
        "assunto": assuntos.get(card.assunto_id),
        "allocation_count": len(allocations),
    }


@router.get("", response_model=list[CardOut])
def list_cards(
    user: User = Depends(current_user), db: DBSession = Depends(get_session)
):
    cards = db.exec(
        select(StudyCard)
        .where(StudyCard.user_id == user.id)
        .order_by(StudyCard.created_at.desc(), StudyCard.id.desc())
    ).all()
    subjects, assuntos = hierarchy_maps(db, user.id)
    return [card_payload(db, card, subjects, assuntos) for card in cards]


@router.post("", response_model=CardOut, status_code=201)
def create_card(
    payload: CardCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    subject = db.get(Subject, payload.subject_id)
    if not subject or subject.user_id != user.id:
        raise HTTPException(status_code=404, detail="Matéria não encontrada")
    assunto = owned_assunto(db, user.id, payload.assunto_id)
    if assunto.subject_id != payload.subject_id:
        raise HTTPException(status_code=400, detail="O assunto não pertence à matéria")

    card = StudyCard(
        user_id=user.id,
        subject_id=payload.subject_id,
        assunto_id=payload.assunto_id,
        topico=payload.topico,
        description=payload.description,
        difficulty=payload.difficulty,
    )
    db.add(card)
    db.flush()

    if payload.week_start and payload.assigned_day is not None:
        allocate_card(db, user, card.id, payload.week_start, payload.assigned_day)

    db.commit()
    db.refresh(card)
    return card_payload(
        db,
        card,
        {subject.id: subject_payload(subject)},
        {assunto.id: assunto_payload(assunto)},
    )


@router.patch("/{card_id}", response_model=CardOut)
def update_card(
    card_id: int,
    payload: CardUpdate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    card = owned_card(db, user.id, card_id)
    data = payload.model_dump(exclude_unset=True)
    subject_id = data.get("subject_id", card.subject_id)
    if "subject_id" in data:
        subject = db.get(Subject, subject_id)
        if not subject or subject.user_id != user.id:
            raise HTTPException(status_code=404, detail="Matéria não encontrada")
    if "assunto_id" in data or "subject_id" in data:
        assunto_id = data.get("assunto_id", card.assunto_id)
        if assunto_id is not None:
            assunto = owned_assunto(db, user.id, assunto_id)
            if assunto.subject_id != subject_id:
                raise HTTPException(
                    status_code=400, detail="O assunto não pertence à matéria"
                )
    for field, value in data.items():
        setattr(card, field, value)
    card.updated_at = utcnow()
    db.add(card)
    db.commit()
    db.refresh(card)
    subjects, assuntos = hierarchy_maps(db, user.id)
    return card_payload(db, card, subjects, assuntos)


@router.delete("/{card_id}")
def delete_card(
    card_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    owned_card(db, user.id, card_id)
    note_ids = [
        note.id
        for note in db.exec(
            select(FeynmanNote).where(FeynmanNote.card_id == card_id)
        ).all()
    ]
    allocation_ids = [
        allocation.id
        for allocation in db.exec(
            select(Allocation).where(Allocation.card_id == card_id)
        ).all()
    ]

    for note_id in note_ids:
        for analysis in db.exec(
            select(AIAnalysis).where(AIAnalysis.note_id == note_id)
        ).all():
            db.delete(analysis)

    for allocation_id in allocation_ids:
        for completion in db.exec(
            select(ReviewCompletion).where(
                ReviewCompletion.source_allocation_id == allocation_id
            )
        ).all():
            db.delete(completion)

    for note in db.exec(select(FeynmanNote).where(FeynmanNote.card_id == card_id)).all():
        db.delete(note)
    for allocation in db.exec(
        select(Allocation).where(Allocation.card_id == card_id)
    ).all():
        db.delete(allocation)

    card = db.get(StudyCard, card_id)
    db.delete(card)
    db.commit()
    return {"ok": True}
