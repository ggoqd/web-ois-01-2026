from datetime import datetime, timezone

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select

from app.db import SessionDep
from app.models import Event, Registration
from app.schemas import ErrorResponse

router = APIRouter(prefix="/api/events", tags=["Записи"])

NOT_FOUND = {404: {"model": ErrorResponse, "description": "Мероприятия или активной записи нет"}}
STARTED = {409: {"model": ErrorResponse, "description": "Мероприятие уже началось (BR-5)"}}


@router.delete(
    "/{event_id}/registrations/{user_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    responses={**NOT_FOUND, **STARTED},
    summary="Отменить запись",
)
def cancel_registration(event_id: int, user_id: int, session: SessionDep):
    """Отмена записи на мероприятие (BR-5).

    Запись не удаляется, а получает `status = 'cancelled'` — так остаётся история,
    а частичный уникальный индекс `registrations_one_active` перестаёт её учитывать,
    и студент может записаться снова.

    - `204` — запись отменена, место сразу свободно.
    - `404` — мероприятия нет или активной записи у этого студента нет.
    - `409` — мероприятие уже началось, отменять поздно.

    Путь временный: когда появится вход в систему, он станет `.../registrations/me`.
    """
    event = session.get(Event, event_id)
    if event is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Мероприятие не найдено")

    registration = session.scalars(
        select(Registration).where(
            Registration.event_id == event_id,
            Registration.user_id == user_id,
            Registration.status == "active",
        )
    ).first()
    if registration is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Активной записи нет")

    if event.starts_at <= datetime.now(timezone.utc):
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            f"Мероприятие «{event.title}» уже началось — отменить запись нельзя",
        )

    registration.status = "cancelled"
    session.commit()
