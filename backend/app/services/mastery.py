from sqlmodel import Session as DBSession
from sqlmodel import select

from ..models import Allocation, ReviewCompletion, StudyCard
from ..timeutil import add_weeks


def refresh_card_status(db: DBSession, user_id: int, card_id: int) -> None:
    """Recalcula o status do card a partir dos seus estudos e revisões.

    O status nunca é decidido pelo usuário: ``backlog`` quando nada foi estudado,
    ``studying`` enquanto faltar qualquer revisão e ``mastered`` somente quando
    todas as revisões geradas pelas alocações do card foram concluídas.
    """
    card = db.get(StudyCard, card_id)
    if not card or card.user_id != user_id:
        return

    allocations = db.exec(
        select(Allocation).where(
            Allocation.user_id == user_id, Allocation.card_id == card_id
        )
    ).all()

    if not any(allocation.studied_at for allocation in allocations):
        status = "backlog"
    else:
        missing_review = any(
            db.exec(
                select(ReviewCompletion).where(
                    ReviewCompletion.source_allocation_id == allocation.id,
                    ReviewCompletion.review_week == add_weeks(allocation.week_start, 3),
                )
            ).first()
            is None
            for allocation in allocations
        )
        status = "studying" if missing_review else "mastered"

    if card.status != status:
        card.status = status
        db.add(card)
