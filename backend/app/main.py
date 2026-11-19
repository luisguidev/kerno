from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import FRONTEND_DIR, should_setup_database
from .database import create_db_and_tables
from . import auth
from .routes import areas, cards, feynman, math_game, subjects, weeks


@asynccontextmanager
async def lifespan(application: FastAPI):
    if should_setup_database():
        create_db_and_tables()
    yield


app = FastAPI(title="Kerno", version="0.1.0", lifespan=lifespan)

app.include_router(auth.router)
app.include_router(areas.router)
app.include_router(subjects.router)
app.include_router(cards.router)
app.include_router(weeks.router)
app.include_router(feynman.notes_router)
app.include_router(feynman.router)
app.include_router(math_game.router)

app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


@app.get("/health", include_in_schema=False)
def health():
    return {"status": "ok"}


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(FRONTEND_DIR / "index.html")


@app.get("/{page}.html", include_in_schema=False)
def page(page: str):
    target = FRONTEND_DIR / f"{page}.html"
    if not target.is_file():
        raise HTTPException(status_code=404, detail="Página não encontrada")
    return FileResponse(target)
