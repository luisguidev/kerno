import hashlib
import hmac
import secrets
from datetime import datetime, timedelta
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from sqlmodel import Session as DBSession
from sqlmodel import or_, select

from .config import (
    AI_ENABLED,
    AUTH_LOGIN_MAX_ATTEMPTS,
    AUTH_RATE_LIMIT_WINDOW_MINUTES,
    AUTH_REGISTER_MAX_PER_HOUR,
    COOKIE_NAME,
    COOKIE_SAMESITE,
    COOKIE_SECURE,
    DEFAULT_SUBJECTS,
    SESSION_MAX_AGE_DAYS,
)
from .database import get_session, lock_keys
from .models import AuthAttempt
from .models import Session as SessionModel
from .models import Subject, User
from .security import client_ip_hash, security_log
from .schemas import UserLogin, UserOut, UserRegister
from .services.areas import resolve_area_name
from .timeutil import utcnow

router = APIRouter(prefix="/api/auth", tags=["auth"])


def hash_password(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 200_000).hex()


def create_session(db: DBSession, user: User) -> str:
    token = secrets.token_urlsafe(32)
    db.add(
        SessionModel(
            token_hash=hash_token(token),
            user_id=user.id,
            expires_at=utcnow() + timedelta(days=SESSION_MAX_AGE_DAYS),
        )
    )
    db.commit()
    return token


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def set_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        max_age=SESSION_MAX_AGE_DAYS * 86400,
        httponly=True,
        samesite=COOKIE_SAMESITE,
        secure=COOKIE_SECURE,
        path="/",
    )


def current_user(
    request: Request, db: DBSession = Depends(get_session)
) -> User:
    token = request.cookies.get(COOKIE_NAME)
    if not token:
        raise HTTPException(status_code=401, detail="Faça login para continuar")
    session = db.get(SessionModel, hash_token(token))
    if not session or session.expires_at < utcnow():
        raise HTTPException(status_code=401, detail="Sessão expirada")
    user = db.get(User, session.user_id)
    if not user:
        raise HTTPException(status_code=401, detail="Usuário não encontrado")
    return user


def require_ai_user(user: User = Depends(current_user)) -> User:
    if not AI_ENABLED:
        raise HTTPException(status_code=403, detail="A análise por IA está desativada")
    if not user.ai_allowed:
        raise HTTPException(status_code=403, detail="Seu usuário não tem acesso à IA")
    return user


def _attempts_since(
    db: DBSession,
    kind: str,
    since: datetime,
    username: str,
    ip_hash: str,
    failed_only: bool = False,
) -> list[AuthAttempt]:
    conditions = [
        AuthAttempt.kind == kind,
        AuthAttempt.created_at >= since,
        or_(AuthAttempt.username == username, AuthAttempt.ip_hash == ip_hash),
    ]
    if failed_only:
        conditions.append(AuthAttempt.success.is_(False))
    return list(db.exec(select(AuthAttempt).where(*conditions)).all())


def enforce_auth_limit(
    db: DBSession,
    kind: str,
    username: str,
    ip_hash: str,
    limit: int,
    minutes: int,
    failed_only: bool = False,
) -> None:
    if limit <= 0:
        return
    # No Postgres, a contagem e o registro da tentativa precisam da mesma
    # transação travada; sem isso, instâncias serverless paralelas poderiam
    # ultrapassar o limite antes de qualquer INSERT ser confirmado.
    lock_keys(
        db,
        f"kerno:auth:{kind}:user:{username}",
        f"kerno:auth:{kind}:ip:{ip_hash}",
    )
    since = utcnow() - timedelta(minutes=minutes)
    if len(_attempts_since(db, kind, since, username, ip_hash, failed_only)) >= limit:
        security_log("auth.rate_limited", username=username, kind=kind)
        raise HTTPException(
            status_code=429, detail="Muitas tentativas. Tente novamente em instantes"
        )


def record_attempt(
    db: DBSession, kind: str, username: str, ip_hash: str, success: bool
) -> None:
    db.add(AuthAttempt(kind=kind, username=username, ip_hash=ip_hash, success=success))
    db.commit()


@router.post("/register", response_model=UserOut)
def register(
    payload: UserRegister,
    response: Response,
    request: Request,
    db: DBSession = Depends(get_session),
):
    username = payload.username.strip().lower()
    email = (payload.email or "").strip().lower() or None
    ip_hash = client_ip_hash(request)
    enforce_auth_limit(
        db, "register", username, ip_hash, AUTH_REGISTER_MAX_PER_HOUR, 60
    )
    query = select(User).where(User.username == username)
    if email:
        query = select(User).where(
            or_(User.username == username, User.email == email)
        )
    existing = db.exec(query).first()
    if existing:
        security_log(
            "auth.register.denied", request=request, username=username, reason="duplicate"
        )
        raise HTTPException(status_code=409, detail="Usuário ou e-mail já cadastrado")

    salt = secrets.token_hex(16)
    user = User(
        username=username,
        email=email,
        password_salt=salt,
        password_hash=hash_password(payload.password, salt),
    )
    db.add(user)
    db.flush()

    for name, area, color, difficulty in DEFAULT_SUBJECTS:
        # Cria (ou reutiliza) a área antes da matéria para que /api/areas já
        # venha preenchido para usuários recém-cadastrados.
        area_name = resolve_area_name(db, user.id, area)
        db.add(
            Subject(
                user_id=user.id,
                name=name,
                area=area_name,
                color_hex=color,
                difficulty=difficulty,
            )
        )
    token = create_session(db, user)
    set_cookie(response, token)
    record_attempt(db, "register", username, ip_hash, True)
    security_log("auth.register.success", request=request, username=username)
    return user


@router.post("/login", response_model=UserOut)
def login(
    payload: UserLogin,
    response: Response,
    request: Request,
    db: DBSession = Depends(get_session),
):
    username = payload.username.strip().lower()
    ip_hash = client_ip_hash(request)
    enforce_auth_limit(
        db,
        "login",
        username,
        ip_hash,
        AUTH_LOGIN_MAX_ATTEMPTS,
        AUTH_RATE_LIMIT_WINDOW_MINUTES,
        failed_only=True,
    )
    user = db.exec(select(User).where(User.username == username)).first()
    if not user or not hmac.compare_digest(
        user.password_hash, hash_password(payload.password, user.password_salt)
    ):
        record_attempt(db, "login", username, ip_hash, False)
        security_log("auth.login.failed", request=request, username=username)
        raise HTTPException(status_code=401, detail="Usuário ou senha inválidos")
    token = create_session(db, user)
    set_cookie(response, token)
    record_attempt(db, "login", username, ip_hash, True)
    security_log("auth.login.success", request=request, username=username)
    return user


@router.post("/logout")
def logout(request: Request, response: Response, db: DBSession = Depends(get_session)):
    token: Optional[str] = request.cookies.get(COOKIE_NAME)
    if token:
        session = db.get(SessionModel, hash_token(token))
        if session:
            db.delete(session)
            db.commit()
    response.delete_cookie(
        COOKIE_NAME,
        path="/",
        secure=COOKIE_SECURE,
        samesite=COOKIE_SAMESITE,
        httponly=True,
    )
    security_log("auth.logout", request=request)
    return {"ok": True}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.get("/features")
def features(user: User = Depends(current_user)):
    return {"ai_enabled": AI_ENABLED, "ai_allowed": user.ai_allowed}
