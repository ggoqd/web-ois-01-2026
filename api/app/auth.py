from datetime import datetime, timezone
from typing import Annotated

from fastapi import Request, HTTPException, status, Depends
from sqlalchemy import select

from app.db import SessionDep
from app.models import User, AuthSession, Club, Event
from app.security import SESSION_COOKIE, token_digest


def session_user(request: Request, session: SessionDep) -> User | None:
    """Пользователь по cookie сессии или None, если её нет или она истекла."""
    token = request.cookies.get(SESSION_COOKIE)
    if not token:
        return None
    auth = session.scalars(select(AuthSession).where(
        AuthSession.token_hash == token_digest(token),
        AuthSession.expires_at > datetime.now(timezone.utc)
    )).first()
    if auth is not None and auth.user.is_active:
        return auth.user
    return None


def get_current_user(request: Request, session: SessionDep) -> User:
    user = session_user(request, session)
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Нужно войти в систему")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]
OptionalUser = Annotated[User | None, Depends(session_user)]


def ensure_can_manage(user: User, club: Club) -> None:
    if user.role == "admin":
        return
    if user.role == "organizer" and club in user.clubs:
        return
    raise HTTPException(status.HTTP_403_FORBIDDEN, f"Вы не организатор клуба «{club.name}»")


def ensure_event_visible(user: User | None, event: Event) -> None:
    # BR-9: неопубликованное видят только организаторы клуба и администратор.
    # Отвечаем 404, чтобы посторонний не узнал даже о существовании черновика.
    if event.status == "published":
        return
    if user is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
    if user.role == "admin" or (user.role == "organizer" and event.club in user.clubs):
        return
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")
