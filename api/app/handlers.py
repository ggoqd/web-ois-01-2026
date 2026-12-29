from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta, timezone
from typing import TYPE_CHECKING, Any

from app.clock import utcnow
from app.domain_events import EventCancelled, EventRescheduled, SeatsChanged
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

def notify_participants_about_cancellation(event: EventCancelled, uow: UnitOfWork) -> None:
    """Письма активным участникам; записи на отменённое мероприятие закрываются."""
    meeting = uow.events.get(event.event_id)
    start = meeting.starts_at.astimezone(TOMSK)
    for registration, user in uow.registrations.participants(event.event_id):
        uow.outbox.add(
            kind="event_cancelled",
            recipient=user.email,
            subject=f"Мероприятие отменено: {meeting.title}",
            body=(
                f"{user.full_name}, мероприятие «{meeting.title}» {start:%d.%m %H:%M} отменено "
                f"организатором клуба «{meeting.club.name}». Ваша запись аннулирована, "
                "приносим извинения."
            ),
        )
        registration.status = "cancelled"
    notify_seats(uow.session, event.event_id)

def notify_organizers_no_seats(event: SeatsChanged, uow: UnitOfWork) -> None:
    """«Мест не осталось» — один раз на мероприятие, даже если места освободятся и кончатся снова."""
    meeting = uow.events.get(event.event_id)
    if meeting is None or meeting.no_seats_notified_at is not None:
        return
    if meeting.status not in ("pending", "published") or uow.events.free_seats(event.event_id) != 0:
        return

    meeting.no_seats_notified_at = utcnow()
    start = meeting.starts_at.astimezone(TOMSK)
    for organizer in meeting.club.organizers:
        uow.outbox.add(
            kind="no_seats",
            recipient=organizer.email,
            subject=f"Мест не осталось: {meeting.title}",
            body=(
                f"На мероприятие «{meeting.title}» ({start:%d.%m %H:%M}, аудитория "
                f"«{meeting.room.name}») записались все {meeting.capacity} человек. "
                "Новые записи закрыты."
            ),
        )

HANDLERS: dict[type, list[Callable[[Any, UnitOfWork], None]]] = {
    SeatsChanged: [publish_seats, notify_organizers_no_seats],
    EventRescheduled: [notify_participants_about_new_time],
    EventCancelled: [notify_participants_about_cancellation],
}
