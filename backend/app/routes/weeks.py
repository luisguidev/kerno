from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import Allocation, ReviewCompletion, StudyCard, Subject, User
from ..schemas import AllocationCreate, AllocationMove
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
            Allocation.card_id == card_id, Allocation.week_start == week
        )
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail="Este card já está nesta semana")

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
    db.commit()
    db.refresh(allocation)
    return allocation


def _day_items(
    db: DBSession, user_id: int, week, cards: dict, subjects: dict, completed: set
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
                    "title": card.title,
                    "description": card.description,
                    "status": card.status,
                    "difficulty": card.difficulty,
                    "subject": subjects.get(card.subject_id),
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
    for allocation in source_allocations:
        card = cards.get(allocation.card_id)
        if not card:
            continue
        key = (allocation.id, week)
        days[allocation.assigned_day]["items"].append(
            {
                "id": f"review-{allocation.id}",
                "kind": "review",
                "source_allocation_id": allocation.id,
                "card_id": card.id,
                "title": card.title,
                "description": card.description,
                "status": card.status,
                "difficulty": card.difficulty,
                "subject": subjects.get(card.subject_id),
                "position_order": allocation.position_order,
                "studied_at": None,
                "is_review": True,
                "completed": key in completed,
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
    subjects = {
        subject.id: {
            "id": subject.id,
            "name": subject.name,
            "area": subject.area,
            "color_hex": subject.color_hex,
        }
        for subject in db.exec(
            select(Subject).where(Subject.user_id == user.id)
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
    days, total = _day_items(db, user.id, week, cards, subjects, completions)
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
    return allocate_card(db, user, payload.card_id, payload.week_start, payload.assigned_day)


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
    db.delete(allocation)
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
    if allocation.studied_at:
        card = db.get(StudyCard, allocation.card_id)
        if card and card.user_id == user.id and card.status == "backlog":
            card.status = "studying"
            db.add(card)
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
    existing = db.exec(
        select(ReviewCompletion).where(
            ReviewCompletion.source_allocation_id == source_id,
            ReviewCompletion.review_week == review_week,
        )
    ).first()
    if not existing:
        db.add(
            ReviewCompletion(
                user_id=user.id,
                source_allocation_id=source_id,
                review_week=review_week,
            )
        )
        card = db.get(StudyCard, source.card_id)
        if card and card.user_id == user.id:
            card.status = "mastered"
            db.add(card)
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
    existing = db.exec(
        select(ReviewCompletion).where(
            ReviewCompletion.source_allocation_id == source_id,
            ReviewCompletion.review_week == review_week,
        )
    ).first()
    if existing:
        db.delete(existing)
        card = db.get(StudyCard, source.card_id)
        if card and card.user_id == user.id and card.status == "mastered":
            card.status = "studying"
            db.add(card)
        db.commit()
    return {"ok": True}
