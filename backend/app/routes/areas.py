from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session as DBSession
from sqlmodel import select

from ..auth import current_user
from ..database import get_session
from ..models import Area, Subject, User
from ..schemas import AreaCreate, AreaOut, AreaUpdate
from ..services.areas import clean_area_name, find_area, resolve_area_name

router = APIRouter(prefix="/api/areas", tags=["areas"])


@router.get("", response_model=list[AreaOut])
def list_areas(
    user: User = Depends(current_user), db: DBSession = Depends(get_session)
):
    return db.exec(
        select(Area).where(Area.user_id == user.id).order_by(Area.name)
    ).all()


@router.post("", response_model=AreaOut, status_code=201)
def create_area(
    payload: AreaCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    name = clean_area_name(payload.name)
    if find_area(db, user.id, name):
        raise HTTPException(status_code=409, detail="Essa área já existe")
    area = Area(user_id=user.id, name=name, color_hex=payload.color_hex)
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.delete("/{area_id}")
def delete_area(
    area_id: int,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    area = db.get(Area, area_id)
    if not area or area.user_id != user.id:
        raise HTTPException(status_code=404, detail="Área não encontrada")
    used = db.exec(
        select(Subject).where(
            Subject.user_id == user.id, Subject.area == area.name
        )
    ).first()
    if used:
        raise HTTPException(
            status_code=409, detail="Existem matérias usando essa área"
        )
    db.delete(area)
    db.commit()
    return {"ok": True}


@router.patch("/{area_id}", response_model=AreaOut)
def update_area(
    area_id: int,
    payload: AreaUpdate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    area = db.get(Area, area_id)
    if not area or area.user_id != user.id:
        raise HTTPException(status_code=404, detail="Área não encontrada")
    if payload.name is not None:
        name = clean_area_name(payload.name)
        existing = find_area(db, user.id, name)
        if existing and existing.id != area.id:
            raise HTTPException(status_code=409, detail="Essa área já existe")
        old_name = area.name
        area.name = name
        subjects = db.exec(
            select(Subject).where(Subject.user_id == user.id, Subject.area == old_name)
        ).all()
        for subject in subjects:
            subject.area = name
            db.add(subject)
    if payload.color_hex is not None:
        area.color_hex = payload.color_hex
    db.add(area)
    db.commit()
    db.refresh(area)
    return area


@router.post("/resolve", response_model=AreaOut)
def resolve_area(
    payload: AreaCreate,
    user: User = Depends(current_user),
    db: DBSession = Depends(get_session),
):
    name = resolve_area_name(db, user.id, payload.name, payload.color_hex)
    db.commit()
    area = find_area(db, user.id, name)
    return area
