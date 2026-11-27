from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import Allocation, Assunto, ReviewCompletion, StudyCard, Subject, User
from ..schemas import AllocationCreate, AllocationMove
from ..services.mastery import refresh_card_status
from ..timeutil import (
    DAY_LABELS,
    add_weeks,
    current_week_start,
    parse_week,
    week_range,
    week_state,
    utcnow,
)

router = APIRouter(prefix="/api", tags=["weeks"])


def owned_allocation(db: DBSession, user_id: int, allocation_id: int) -> Allocation:
    allocation = db.get(Allocation, allocation_id)
    if not allocation or allocation.user_id != user_id:
        raise HTTPException(status_code=404, detail="Alocação não encontrada")
    return allocation


def review_sources(db: DBSession, source: Allocation) -> list[Allocation]:
    """Todos os estudos do mesmo card que geram revisão na mesma semana."""
    return list(
        db.exec(
            select(Allocation).where(
                Allocation.user_id == source.user_id,
                Allocation.card_id == source.card_id,
                Allocation.week_start == source.week_start,
            )
        ).all()
    )


def allocate_card(
    db: DBSession, user: User, card_id: int, week: object, assigned_day: int
) -> Allocation:
    card = db.get(StudyCard, card_id)
    if not card or card.user_id != user.id:
        raise HTTPException(status_code=404, detail="Card não encontrado")
    if week_state(week) != "current":
        raise HTTPException(
            status_code=400, detail="Só é possível alocar cards na semana atual"
        )
    existing = db.exec(
        select(Allocation).where(
            Allocation.card_id == card_id,
            Allocation.week_start == week,
            Allocation.assigned_day == assigned_day,
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Este card já está neste dia")

    last = db.exec(
        select(Allocation).where(
            Allocation.user_id == user.id,
            Allocation.week_start == week,
            Allocation.assigned_day == assigned_day,
        ).order_by(Allocation.position_order.desc())
    ).first()
    allocation = Allocation(
        user_id=user.id,
        card_id=card_id,
        week_start=week,
        assigned_day=assigned_day,
        position_order=(last.position_order + 1) if last else 0,
    )
    db.add(allocation)
    db.flush()
    refresh_card_status(db, user.id, card_id)
    db.commit()
    db.refresh(allocation)
    return allocation


def _day_items(
    db: DBSession,
    user_id: int,
    week,
    cards: dict,
    subjects: dict,
    assuntos: dict,
    completed: set,
) -> tuple[list, int]:
    days = [{"day": i, "label": DAY_LABELS[i], "items": []} for i in range(7)]
    state = week_state(week)
    total = 0

    if state in {"current", "past"}:
        allocations = db.exec(
            select(Allocation).where(
                Allocation.user_id == user_id, Allocation.week_start == week
            )
        ).all()
        for allocation in allocations:
            card = cards.get(allocation.card_id)
            if not card:
                continue
            days[allocation.assigned_day]["items"].append(
                {
                    "id": f"alloc-{allocation.id}",
                    "kind": "study",
                    "allocation_id": allocation.id,
                    "card_id": card.id,
                    "topico": card.topico,
                    "description": card.description,
                    "status": card.status,
                    "difficulty": card.difficulty,
                    "subject": subjects.get(card.subject_id),
                    "assunto": assuntos.get(card.assunto_id),
                    "position_order": allocation.position_order,
                    "studied_at": (
                        allocation.studied_at.isoformat()
                        if allocation.studied_at
                        else None
                    ),
                    "is_review": False,
                    "completed": allocation.studied_at is not None,
                }
            )
            total += 1

    source_allocations = db.exec(
        select(Allocation).where(
            Allocation.user_id == user_id,
            Allocation.week_start == add_weeks(week, -3),
        )
    ).all()
    by_card: dict[int, list[Allocation]] = {}
    for allocation in source_allocations:
        by_card.setdefault(allocation.card_id, []).append(allocation)

    # Vários estudos do mesmo card na mesma semana geram uma única revisão.
    for card_id, sources in by_card.items():
        card = cards.get(card_id)
        if not card:
            continue
        sources.sort(key=lambda item: (item.assigned_day, item.position_order, item.id))
        primary = sources[0]
        days[primary.assigned_day]["items"].append(
            {
                "id": f"review-{card_id}",
                "kind": "review",
                "source_allocation_id": primary.id,
                "source_allocation_ids": [item.id for item in sources],
                "card_id": card.id,
                "topico": card.topico,
                "description": card.description,
                "status": card.status,
                "difficulty": card.difficulty,
                "subject": subjects.get(card.subject_id),
                "assunto": assuntos.get(card.assunto_id),
                "position_order": primary.position_order,
                "studied_at": None,
                "is_review": True,
                "review_count": len(sources),
                "completed": all((item.id, week) in completed for item in sources),
                "review_week": week.isoformat(),
            }
        )
        total += 1

    for day in days:
        day["items"].sort(key=lambda item: (item["position_order"], item["id"]))
    return days, total


@router.get("/weeks/{week_value}")
def get_week(
    week_value: str,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    try:
        week = parse_week(week_value)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    cards = {
        card.id: card
        for card in db.exec(select(StudyCard).where(StudyCard.user_id == user.id)).all()
    }
    from ..models import Area

    area_colors = {
        area.name: area.color_hex
        for area in db.exec(select(Area).where(Area.user_id == user.id)).all()
    }
    subjects = {
        subject.id: {
            "id": subject.id,
            "name": subject.name,
            "area": subject.area,
            "color_hex": subject.color_hex,
            "area_color_hex": area_colors.get(subject.area),
        }
        for subject in db.exec(
            select(Subject).where(Subject.user_id == user.id)
        ).all()
    }
    assuntos = {
        assunto.id: {"id": assunto.id, "subject_id": assunto.subject_id, "name": assunto.name}
        for assunto in db.exec(
            select(Assunto).where(Assunto.user_id == user.id)
        ).all()
    }
    completions = {
        (item.source_allocation_id, item.review_week)
        for item in db.exec(
            select(ReviewCompletion).where(
                ReviewCompletion.user_id == user.id,
                ReviewCompletion.review_week == week,
            )
        ).all()
    }
    days, total = _day_items(db, user.id, week, cards, subjects, assuntos, completions)
    return {
        "week_start": week.isoformat(),
        "week_end": week_range(week)[1].isoformat(),
        "state": week_state(week),
        "days": days,
        "stats": {"total": total, "current_week": current_week_start().isoformat()},
    }


@router.post("/allocations", status_code=201)
def create_allocation(
    payload: AllocationCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    allocate_card(db, user, payload.card_id, payload.week_start, payload.assigned_day)
    return {"ok": True}


def _reindex(db: DBSession, items: list[Allocation]) -> None:
    for index, allocation in enumerate(items):
        allocation.position_order = index
        db.add(allocation)


@router.patch("/allocations/{allocation_id}")
def move_allocation(
    allocation_id: int,
    payload: AllocationMove,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    allocation = owned_allocation(db, user.id, allocation_id)
    if week_state(allocation.week_start) != "current":
        raise HTTPException(status_code=400, detail="Só é possível mover cards da semana atual")

    if payload.assigned_day != allocation.assigned_day:
        duplicate = db.exec(
            select(Allocation).where(
                Allocation.card_id == allocation.card_id,
                Allocation.week_start == allocation.week_start,
                Allocation.assigned_day == payload.assigned_day,
                Allocation.id != allocation.id,
            )
        ).first()
        if duplicate:
            raise HTTPException(status_code=409, detail="Este card já está neste dia")

    def items_for(day: int) -> list[Allocation]:
        return list(
            db.exec(
                select(Allocation)
                .where(
                    Allocation.user_id == user.id,
                    Allocation.week_start == allocation.week_start,
                    Allocation.assigned_day == day,
                )
                .order_by(Allocation.position_order, Allocation.id)
            ).all()
        )

    old_items = [item for item in items_for(allocation.assigned_day) if item.id != allocation_id]
    new_items = [item for item in items_for(payload.assigned_day) if item.id != allocation_id]
    if payload.assigned_day != allocation.assigned_day:
        allocation.assigned_day = payload.assigned_day
        _reindex(db, old_items)

    position = payload.position if payload.position is not None else len(new_items)
    new_items.insert(min(position, len(new_items)), allocation)
    _reindex(db, new_items)
    db.commit()
    return {"ok": True}


@router.delete("/allocations/{allocation_id}")
def delete_allocation(
    allocation_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    allocation = owned_allocation(db, user.id, allocation_id)
    if week_state(allocation.week_start) != "current":
        raise HTTPException(status_code=400, detail="Só é possível excluir cards da semana atual")
    week = allocation.week_start
    day = allocation.assigned_day
    card_id = allocation.card_id
    # Remove as revisões geradas por esta alocação antes de apagar a alocação.
    for completion in db.exec(
        select(ReviewCompletion).where(
            ReviewCompletion.user_id == user.id,
            ReviewCompletion.source_allocation_id == allocation_id,
        )
    ).all():
        db.delete(completion)
    db.delete(allocation)
    db.flush()
    refresh_card_status(db, user.id, card_id)
    remaining = db.exec(
        select(Allocation)
        .where(
            Allocation.user_id == user.id,
            Allocation.week_start == week,
            Allocation.assigned_day == day,
        )
        .order_by(Allocation.position_order, Allocation.id)
    ).all()
    _reindex(db, list(remaining))
    db.commit()
    return {"ok": True}


@router.post("/allocations/{allocation_id}/studied")
def toggle_studied(
    allocation_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    allocation = owned_allocation(db, user.id, allocation_id)
    if week_state(allocation.week_start) != "current":
        raise HTTPException(status_code=400, detail="Só é possível alterar cards da semana atual")
    allocation.studied_at = None if allocation.studied_at else utcnow()
    db.add(allocation)
    db.flush()
    refresh_card_status(db, user.id, allocation.card_id)
    db.commit()
    return {"studied": allocation.studied_at is not None}


@router.post("/reviews/{source_id}/complete")
def complete_review(
    source_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    source = owned_allocation(db, user.id, source_id)
    review_week = add_weeks(source.week_start, 3)
    sources = review_sources(db, source)
    source_ids = [item.id for item in sources]
    existing = {
        item.source_allocation_id
        for item in db.exec(
            select(ReviewCompletion).where(
                ReviewCompletion.user_id == user.id,
                ReviewCompletion.review_week == review_week,
                ReviewCompletion.source_allocation_id.in_(source_ids),
            )
        ).all()
    }
    for item in sources:
        if item.id not in existing:
            db.add(
                ReviewCompletion(
                    user_id=user.id,
                    source_allocation_id=item.id,
                    review_week=review_week,
                )
            )
    db.flush()
    refresh_card_status(db, user.id, source.card_id)
    db.commit()
    return {"ok": True, "review_week": review_week.isoformat()}


@router.delete("/reviews/{source_id}/complete")
def undo_review(
    source_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    source = owned_allocation(db, user.id, source_id)
    review_week = add_weeks(source.week_start, 3)
    source_ids = [item.id for item in review_sources(db, source)]
    completions = db.exec(
        select(ReviewCompletion).where(
            ReviewCompletion.user_id == user.id,
            ReviewCompletion.review_week == review_week,
            ReviewCompletion.source_allocation_id.in_(source_ids),
        )
    ).all()
    for completion in completions:
        db.delete(completion)
    db.flush()
    refresh_card_status(db, user.id, source.card_id)
    db.commit()
    return {"ok": True}
