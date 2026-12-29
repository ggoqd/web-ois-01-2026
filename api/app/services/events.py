import logging
from datetime import date, datetime, time, timedelta, timezone

from pydantic import ValidationError

from app.auth import can_manage, ensure_can_manage
from app.clock import Clock, utcnow
from app.domain_events import EventCancelled, EventRescheduled, SeatsChanged
from app.errors import NotFound, Conflict, Invalid
from app.models import Event, User, Club
from app.schemas import EventCreate
from app.uow import UnitOfWork

logger = logging.getLogger("app.events")

TOMSK = timezone(timedelta(hours=7))
MODERATION = ("published", "rejected")

class EventService:
    def __init__(self, uow: UnitOfWork, clock: Clock = utcnow) -> None:
        self.uow = uow
        self.clock = clock

    def list_published(
            self, *, club_id: int | None, date_from: date | None, date_to: date | None, page: int, size: int
    ) -> tuple[list[Event], int]:
        starts_from = datetime.combine(date_from, time.min, TOMSK) if date_from else None
        starts_before = datetime.combine(date_to + timedelta(days=1), time.min, TOMSK) if date_to else None
        return self.uow.events.published_page(
            club_id=club_id, starts_from=starts_from, starts_before=starts_before,
            offset=(page - 1) * size, limit=size,
        )

    def get_visible(self, user: User | None, event_id: int) -> Event:
        event = self.uow.events.get_for_read(event_id)
        if event is None or (event.status != "published" and not can_manage(user, event.club)):
            raise NotFound("Мероприятие не найдено")
        return event

    def check_rules(self, data: dict, event_id: int | None = None) -> Club:
        club = self.uow.catalog.club(data["club_id"])
        if club is None:
            raise Invalid(f"Клуба {data['club_id']} нет")
        room = self.uow.catalog.room(data["room_id"])
        if room is None:
            raise Invalid(f"Аудитории {data['room_id']} нет")

        if data["capacity"] > room.capacity:
            raise Conflict(
                f"Аудитория «{room.name}» вмещает {room.capacity} человек, а указано {data['capacity']}"
            )

        other = self.uow.events.find_overlapping(
            data["room_id"], data["starts_at"], data["ends_at"], exclude_id=event_id
        )
        if other is not None:
            start, end = other.starts_at.astimezone(TOMSK), other.ends_at.astimezone(TOMSK)
            raise Conflict(f"Аудитория «{room.name}» занята: {other.title}, {start:%d.%m %H:%M}–{end:%H:%M}")
        return club

    def create(self, user: User, data: dict) -> Event:
        club = self.check_rules(data)
        ensure_can_manage(user, club)
        event = Event(**data, author=user)
        self.uow.events.add(event)
        self.uow.commit()
        logger.info("Создано мероприятие %s «%s», клуб %s", event.id, event.title, club.id,
                    extra={"action": "event_created", "event_id": event.id, "club_id": club.id, "user_id": user.id})
        return self.uow.events.get_for_read(event.id)

    def update(self, user: User, event_id: int, changes: dict) -> Event:
        event = self._get_managed(user, event_id)
        current = {name: getattr(event, name) for name in EventCreate.model_fields}
        try:
            checked = EventCreate.model_validate(current | changes).model_dump()
        except ValidationError as exc:
            raise Invalid(exc.errors(include_url=False, include_context=False, include_input=False)) from exc
        self.check_rules(checked, event_id=event_id)
        before = _snapshot(event)
        for name, value in checked.items():
            setattr(event, name, value)
        self.record_changes(event_id, before, _snapshot(event))
        self.uow.commit()
        return self.uow.events.get_for_read(event_id)

    def record_changes(self, event_id: int, before: dict, after: dict) -> None:
        """Что изменилось — в доменные события. Коммитит тот, кто вызвал."""
        if (before["starts_at"], before["ends_at"]) != (after["starts_at"], after["ends_at"]):
            self.uow.record(EventRescheduled(event_id, after["starts_at"], after["ends_at"]))
        if before["capacity"] != after["capacity"]:
            self.uow.record(SeatsChanged(event_id))

    def report_changes(self, event_id: int, before: dict, after: dict) -> None:
        """Для тех, кто сохраняет мероприятие сам (админка): сравнить было/стало и разослать письма."""
        self.record_changes(event_id, before, after)
        self.uow.commit()

    def delete(self, user: User, event_id: int) -> None:
        event = self._get_managed(user, event_id)
        self.uow.events.delete(event)
        self.uow.commit()

    def cancel(self, user: User, event_id: int) -> Event:
        """Отмена организатором: только не начавшееся и ещё не отменённое/отклонённое."""
        event = self._get_managed(user, event_id)
        if event.status == "cancelled":
            raise Conflict("Мероприятие уже отменено")
        if event.status not in ("pending", "published"):
            raise Conflict(f"Мероприятие в статусе «{event.status}» отменить нельзя")
        if event.starts_at <= self.clock():
            raise Conflict("Мероприятие уже началось — отменить нельзя")

        event.status = "cancelled"
        self.uow.record(EventCancelled(event_id))
        self.uow.commit()
        logger.info("Мероприятие %s отменено, клуб %s, пользователь %s", event_id, event.club_id, user.id,
                    extra={"action": "event_cancelled", "event_id": event_id, "user_id": user.id})
        return self.uow.events.get_for_read(event_id)

    def moderate(self, event_id: int, new_status: str) -> Event:
        """Перевод мероприятия из «на модерации» в «опубликовано» или «отклонено»."""
        if new_status not in MODERATION:
            raise Invalid(f"Модерировать можно только в {', '.join(MODERATION)}, а не в {new_status!r}")

        event = self.uow.events.get(event_id)
        if event is None:
            raise NotFound("Мероприятие не найдено")
        if event.status != "pending":
            raise Conflict(f"Мероприятие уже в статусе «{event.status}», модерация не нужна")
        if new_status == "published" and event.starts_at <= self.clock():
            raise Conflict("Нельзя опубликовать мероприятие, которое уже началось")

        event.status = new_status
        self.uow.commit()
        logger.info("Модерация: мероприятие %s → %s", event_id, new_status,
                    extra={"action": "moderated", "event_id": event_id, "status": new_status})
        return event

    def _get_managed(self, user: User, event_id: int) -> Event:
        event = self.uow.events.get(event_id)
        if event is None:
            raise NotFound("Мероприятие не найдено")
        ensure_can_manage(user, event.club)
        return event


def _snapshot(event: Event) -> dict:
    return {"starts_at": event.starts_at, "ends_at": event.ends_at, "capacity": event.capacity}
