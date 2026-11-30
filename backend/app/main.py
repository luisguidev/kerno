import logging
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlparse
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlmodel import Session

from . import auth
from .config import (
    ALLOWED_ORIGINS,
    COOKIE_SECURE,
    ENABLE_DOCS,
    FRONTEND_DIR,
    LOG_LEVEL,
    TRUST_PROXY,
    should_setup_database,
)
from .database import create_db_and_tables, get_session
from .routes import areas, assuntos, cards, feynman, math_game, subjects, weeks
from .security import security_log

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s %(message)s",
)
logger = logging.getLogger(__name__)

PAGES = {"index", "cards", "feynman", "math", "login"}
STATE_CHANGING = {"POST", "PUT", "PATCH", "DELETE"}
CSP = (
    "default-src 'self'; "
    "script-src 'self'; "
    "style-src 'self' 'unsafe-inline'; "
    "img-src 'self' data:; "
    "font-src 'self' data:; "
    "connect-src 'self'; "
    "frame-ancestors 'none'; "
    "base-uri 'self'; "
    "form-action 'self'; "
    "object-src 'none'"
)


@asynccontextmanager
async def lifespan(application: FastAPI):
    if should_setup_database():
        create_db_and_tables()
    yield


app = FastAPI(
    title="Kerno",
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs" if ENABLE_DOCS else None,
    redoc_url="/redoc" if ENABLE_DOCS else None,
    openapi_url="/openapi.json" if ENABLE_DOCS else None,
)

app.include_router(auth.router)
app.include_router(areas.router)
app.include_router(subjects.router)
app.include_router(assuntos.router)
app.include_router(cards.router)
app.include_router(weeks.router)
app.include_router(feynman.notes_router)
app.include_router(feynman.router)
app.include_router(math_game.router)

if FRONTEND_DIR is not None:
    # No Vercel Services esse diretório fica no serviço estático; em dev/local
    # o backend continua servindo as páginas e os assets em uma única porta.
    app.mount("/static", StaticFiles(directory=FRONTEND_DIR), name="static")


def public_origin(request: Request) -> str:
    scheme = request.url.scheme
    host = request.headers.get("host") or request.url.netloc
    if TRUST_PROXY:
        scheme = request.headers.get("x-forwarded-proto", scheme).split(",", 1)[0].strip()
        host = request.headers.get("x-forwarded-host", host).split(",", 1)[0].strip()
    return f"{scheme}://{host}"


def csrf_failure(request: Request) -> str | None:
    """Bloqueia requisições de estado vindas de outro site."""
    if request.headers.get("sec-fetch-site", "").lower() == "cross-site":
        return "cross-site"
    origin = request.headers.get("origin")
    if not origin:
        # Clients que não são navegador (curl, testes) não enviam Origin.
        return None
    parsed = urlparse(origin)
    allowed = set(ALLOWED_ORIGINS) | {public_origin(request)}
    if f"{parsed.scheme}://{parsed.netloc}" not in allowed:
        return "origin_mismatch"
    return None


@app.middleware("http")
async def security_middleware(request: Request, call_next):
    supplied_id = (request.headers.get("x-request-id") or "").strip()[:64]
    request.state.request_id = supplied_id or uuid4().hex
    path = request.url.path

    if any(part.startswith(".") for part in path.split("/")):
        response = JSONResponse(
            status_code=404, content={"detail": "Página não encontrada"}
        )
    else:
        failure = None
        if request.method in STATE_CHANGING and path.startswith("/api/"):
            failure = csrf_failure(request)
        if failure:
            security_log(
                "security.csrf_rejected", request=request, method=request.method, path=path,
                reason=failure,
            )
            response = JSONResponse(
                status_code=403,
                content={"detail": "Origem da requisição não autorizada"},
            )
        else:
            response = await call_next(request)

    response.headers["Content-Security-Policy"] = CSP
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-Request-ID"] = request.state.request_id
    if COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = (
            "max-age=31536000; includeSubDomains"
        )
    if response.status_code in {401, 403, 429}:
        security_log(
            "authz.denied",
            request=request,
            method=request.method,
            path=path,
            status=response.status_code,
        )
    return response


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception):
    security_log(
        "request.unhandled_error", request=request, error=type(exc).__name__
    )
    logger.error("Erro não tratado em %s", request.url.path, exc_info=exc)
    return JSONResponse(
        status_code=500,
        content={"detail": "Erro interno do servidor. Tente novamente mais tarde."},
    )


@app.get("/health", include_in_schema=False)
def health(session: Session = Depends(get_session)):
    try:
        session.exec(text("SELECT 1")).one()
    except Exception:
        raise HTTPException(status_code=503, detail="Banco indisponível")
    return {"status": "ok"}


def _frontend_file(name: str) -> Path:
    if FRONTEND_DIR is None:
        raise HTTPException(status_code=404, detail="Página não encontrada")
    root = FRONTEND_DIR.resolve()
    target = (root / name).resolve()
    if not target.is_file() or not target.is_relative_to(root):
        raise HTTPException(status_code=404, detail="Página não encontrada")
    return target


@app.get("/favicon.ico", include_in_schema=False)
def favicon():
    if FRONTEND_DIR is None:
        raise HTTPException(status_code=404, detail="Ícone não encontrado")
    return FileResponse(FRONTEND_DIR / "favicon.ico", media_type="image/x-icon")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(_frontend_file("index.html"))


@app.get("/{page}.html", include_in_schema=False)
def page(page: str):
    if page not in PAGES:
        raise HTTPException(status_code=404, detail="Página não encontrada")
    return FileResponse(_frontend_file(f"{page}.html"))
