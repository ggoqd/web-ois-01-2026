from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any

from app.domain_events import EventRescheduled, SeatsChanged
from app.live import notify_seats

if TYPE_CHECKING:
    from app.uow import UnitOfWork

TOMSK = timezone(timedelta(hours=7))

def publish_seats(event: SeatsChanged, uow: UnitOfWork) -> None:
    notify_seats(uow.session, event.event_id)

def notify_participants_about_new_time(event: EventRescheduled, uow: UnitOfWork) -> None:
    meeting = uow.events.get(event.event_id)
    start, end = event.starts_at.astimezone(TOMSK), event.ends_at.astimezone(TOMSK)
    for _, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(
            kind="event_rescheduled",
            recipient=user.email,
            subject=f"Мероприятие перенесено: {meeting.title}",
            body=(
                f"{user.full_name}, мероприятие «{meeting.title}» пройдёт {start:%d.%m %H:%M}–{end:%H:%M}, "
                f"аудитория «{meeting.room.name}». Если не получается прийти — отмените запись, "
                "место достанется другому."
            ),
        )

HANDLERS: dict[type, list[Callable[[Any, UnitOfWork], None]]] = {
    SeatsChanged: [publish_seats],
    EventRescheduled: [notify_participants_about_new_time]
}