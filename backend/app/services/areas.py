import unicodedata

from sqlmodel import Session as DBSession
from sqlmodel import select

from ..models import Area


def clean_area_name(value: str) -> str:
    return " ".join(value.strip().split())


def area_key(value: str) -> str:
    normalized = unicodedata.normalize("NFKD", clean_area_name(value))
    return "".join(
        char for char in normalized if not unicodedata.combining(char)
    ).casefold()


def find_area(db: DBSession, user_id: int, name: str) -> Area | None:
    wanted = area_key(name)
    return next(
        (
            area
            for area in db.exec(select(Area).where(Area.user_id == user_id)).all()
            if area_key(area.name) == wanted
        ),
        None,
    )


def resolve_area_name(
    db: DBSession, user_id: int, value: str, color_hex: str | None = None
) -> str:
    name = clean_area_name(value)
    matched = find_area(db, user_id, name)
    if matched:
        if color_hex and matched.color_hex != color_hex:
            matched.color_hex = color_hex
            db.add(matched)
        return matched.name
    area = Area(user_id=user_id, name=name, color_hex=color_hex or "#94a3b8")
    db.add(area)
    db.flush()
    return area.name
