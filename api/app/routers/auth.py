import math
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, status, HTTPException, Response, Request
from sqlalchemy import select, func, delete
from sqlalchemy.exc import IntegrityError

from app.auth import CurrentUser
from app.schemas import ErrorResponse, UserRead, RegisterRequest, LoginRequest, PasswordChange
from app.db import SessionDep, violated_constraint
from app.models import AuthSession, LoginAttempt, User
from app.security import (
    hash_password,
    verify_password,
    new_session_token,
    token_digest,
    SESSION_TTL, SESSION_COOKIE, COOKIE_SECURE
)

router = APIRouter(prefix="/api/auth", tags=["Вход"])

UNAUTHORIZED = {401: {"model": ErrorResponse, "description": "Не выполнен вход"}}

ATTEMPTS_WINDOW = timedelta(minutes=15)
ATTEMPTS_LIMIT = 5


def attempts_in_window(session: SessionDep, email: str) -> tuple[int, datetime | None]:
    """Сколько неудачных попыток было у email за последние 15 минут и когда была первая."""
    since = datetime.now(timezone.utc) - ATTEMPTS_WINDOW
    times = session.scalars(
        select(LoginAttempt.attempted_at)
        .where(func.lower(LoginAttempt.email) == email, LoginAttempt.attempted_at > since)
        .order_by(LoginAttempt.attempted_at)
    ).all()
    return len(times), (times[0] if times else None)

@router.post(
    "/resister",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={409: {"model": ErrorResponse, "description": "Email уже зарегистрирован"}},
    summary="Регистрация студента",
)
def register(payload: RegisterRequest, session: SessionDep):
    user = User(
        email=payload.email,
        full_name=payload.full_name,
        password_hash=hash_password(payload.password),
    )
    session.add(user)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        if violated_constraint(exc) == "users_email_key":
            raise HTTPException(status.HTTP_409_CONFLICT, "Этот email уже зарегистрирован") from exc
        raise
    return user

@router.post(
    "/login",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    responses={401: {"model": ErrorResponse, "description": "Неверный логин или пароль"}},
    summary="Вход",
)
def login(payload: LoginRequest, response: Response, session: SessionDep):
    """Вход по email и паролю. Больше 5 неудачных попыток за 15 минут — 429."""
    email = payload.email.strip().lower()

    # Лимит проверяем до сверки пароля: иначе по разным ответам можно понять,
    # что пароль угадан, и перебор продолжается.
    attempts, first_attempt = attempts_in_window(session, email)
    if attempts >= ATTEMPTS_LIMIT:
        minutes = math.ceil((first_attempt + ATTEMPTS_WINDOW - datetime.now(timezone.utc)).total_seconds() / 60)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            f"Слишком много попыток, попробуйте через {max(minutes, 1)} минут",
            headers={"Retry-After": str(max(minutes, 1) * 60)},
        )

    user = session.scalars(select(User).where(func.lower(User.email) == email)).first()
    if not verify_password(user.password_hash if user else None, payload.password) or not user.is_active:
        # Попытку записываем в базу, а не в память процесса: так лимит общий для всех копий API.
        session.add(LoginAttempt(email=email))
        session.commit()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Неверный email или пароль")

    token = new_session_token()
    session.add(
        AuthSession(
            token_hash=token_digest(token),
            user=user,
            expires_at=datetime.now(timezone.utc) + SESSION_TTL,
        )
    )
    session.commit()

    response.set_cookie(
        SESSION_COOKIE,
        token,
        max_age=int(SESSION_TTL.total_seconds()),
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax"
    )

    return user

@router.post(
    "/password",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={
        **UNAUTHORIZED,
        400: {"model": ErrorResponse, "description": "Старый пароль неверен"},
        422: {"model": ErrorResponse, "description": "Новый пароль короче 15 символов"},
    },
    summary="Сменить пароль",
)
def change_password(
    payload: PasswordChange, request: Request, user: CurrentUser, session: SessionDep
):
    """Меняет пароль текущего пользователя и удаляет все его остальные сессии.

    Текущая сессия остаётся рабочей, остальные устройства после смены пароля
    должны войти заново — иначе украденный токен продолжил бы жить.
    """
    if not verify_password(user.password_hash, payload.old_password):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Старый пароль неверен")

    current_token = token_digest(request.cookies.get(SESSION_COOKIE, ""))
    user.password_hash = hash_password(payload.new_password)
    session.execute(
        delete(AuthSession).where(
            AuthSession.user_id == user.id, AuthSession.token_hash != current_token
        )
    )
    session.commit()


@router.post(
    "/loguot",
    status_code=status.HTTP_204_NO_CONTENT,
    responses=UNAUTHORIZED,
    summary="Выход"
)
def logout(request: Request, response: Response, user: CurrentUser, session: SessionDep):
    token = request.cookies.get(SESSION_COOKIE, "")
    session.execute(delete(AuthSession).where(AuthSession.token_hash == token_digest(token)))
    session.commit()
    response.delete_cookie(SESSION_COOKIE, httponly=True, secure=COOKIE_SECURE, samesite="lax")

@router.get("/me", response_model=UserRead, responses=UNAUTHORIZED, summary="Кто я")
def me(user: CurrentUser):
    return user
