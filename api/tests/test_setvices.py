import asyncio
import logging
from contextlib import nullcontext
from datetime import datetime, timedelta

import pytest
from starlette.requests import Request

from app import admin
from app.errors import Conflict, Forbidden, Invalid, NotFound
from app.models import Event
from app.services.events import EventService
from app.services.registrations import RegistrationService
from app.uow import UnitOfWork
from tests.conftest import in_days


@pytest.fixture
def uow(session):
    return UnitOfWork(session)


def fields(world, **changes) -> dict:
    return {
        "club_id": world["it"].id, "room_id": world["small"].id, "title": "Семинар", "description": "",
        "starts_at": in_days(2, 18), "ends_at": in_days(2, 20), "capacity": 2,
    } | changes


def test_room_capacity(uow, world):
    with pytest.raises(Conflict, match="вмещает 2 человек"):
        EventService(uow).check_rules(fields(world, capacity=3))


def test_room_overlap(uow, world, make_event):
    make_event(title="Занято", starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    with pytest.raises(Conflict, match="занята: Занято"):
        EventService(uow).check_rules(fields(world))


def test_event_does_not_overlap_itself(uow, world, make_event):
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    EventService(uow).check_rules(fields(world), event_id=event.id)  # без ошибки


def test_foreign_club_is_forbidden(uow, world):
    with pytest.raises(Forbidden, match="не организатор клуба «IT»"):
        EventService(uow).create(world["gleb"], fields(world))


def test_hidden_event_is_not_found(uow, world, make_event):
    event = make_event(status="pending")
    with pytest.raises(NotFound):
        EventService(uow).get_visible(world["anna"], event.id)
    assert EventService(uow).get_visible(world["irina"], event.id).id == event.id


def test_register_twice(uow, world, make_event):
    event = make_event()
    service = RegistrationService(uow)
    service.register(world["anna"], event.id)
    with pytest.raises(Conflict, match="уже записаны"):
        service.register(world["anna"], event.id)


def test_constraint_becomes_conflict(uow, world, make_event):
    make_event(starts_at=in_days(2, 19), ends_at=in_days(2, 21))
    uow.events.add(Event(**fields(world), author=world["irina"]))  # мимо check_rules
    with pytest.raises(Conflict, match="только что заняли"):
        uow.commit()


# --- Модерация: только из «на модерации» и только не начавшееся (BR-11)

def at(moment: datetime):
    """Часы, которые всегда показывают один и тот же момент."""
    return lambda: moment


def test_moderate_publishes_pending(uow, world, make_event):
    event = make_event(status="pending")
    assert EventService(uow).moderate(event.id, "published").status == "published"
    assert uow.events.get(event.id).status == "published"


def test_moderate_rejects_pending(uow, world, make_event):
    event = make_event(status="pending")
    assert EventService(uow).moderate(event.id, "rejected").status == "rejected"


def test_moderate_twice_conflicts(uow, world, make_event):
    event = make_event(status="pending")
    service = EventService(uow)
    service.moderate(event.id, "published")
    with pytest.raises(Conflict, match="модерация не нужна"):
        service.moderate(event.id, "published")


def test_moderate_cancelled_conflicts(uow, world, make_event):
    event = make_event(status="cancelled")
    with pytest.raises(Conflict, match="модерация не нужна"):
        EventService(uow).moderate(event.id, "published")


def test_moderate_unknown_event(uow):
    with pytest.raises(NotFound, match="Мероприятие не найдено"):
        EventService(uow).moderate(999, "published")


def test_moderate_unknown_status(uow, world, make_event):
    event = make_event(status="pending")
    with pytest.raises(Invalid, match="Модерировать можно только"):
        EventService(uow).moderate(event.id, "cancelled")


# --- BR-11: мероприятие в тестах всегда в будущем, «сейчас» подставляем часами

def test_publish_minute_before_start(uow, world, make_event):
    start = in_days(3, 18)
    event = make_event(status="pending", starts_at=start, ends_at=in_days(3, 20))
    service = EventService(uow, at(start - timedelta(minutes=1)))
    assert service.moderate(event.id, "published").status == "published"


def test_publish_exactly_at_start(uow, world, make_event):
    start = in_days(3, 18)
    event = make_event(status="pending", starts_at=start, ends_at=in_days(3, 20))
    with pytest.raises(Conflict, match="уже началось"):
        EventService(uow, at(start)).moderate(event.id, "published")


def test_publish_minute_after_start(uow, world, make_event):
    start = in_days(3, 18)
    event = make_event(status="pending", starts_at=start, ends_at=in_days(3, 20))
    with pytest.raises(Conflict, match="уже началось"):
        EventService(uow, at(start + timedelta(minutes=1))).moderate(event.id, "published")


def test_reject_started_event_is_allowed(uow, world, make_event):
    start = in_days(3, 18)
    event = make_event(status="pending", starts_at=start, ends_at=in_days(3, 20))
    service = EventService(uow, at(start + timedelta(days=1)))
    assert service.moderate(event.id, "rejected").status == "rejected"


# --- BR-4 / BR-5: те же границы, но время подставлено

def test_register_minute_before_start(uow, world, make_event):
    start = in_days(4, 18)
    event = make_event(starts_at=start, ends_at=in_days(4, 20))
    service = RegistrationService(uow, at(start - timedelta(minutes=1)))
    assert service.register(world["anna"], event.id).status == "active"


@pytest.mark.parametrize("shift", [timedelta(0), timedelta(minutes=1)])
def test_register_at_or_after_start(uow, world, make_event, shift):
    start = in_days(4, 18)
    event = make_event(starts_at=start, ends_at=in_days(4, 20))
    with pytest.raises(Conflict, match="уже началось"):
        RegistrationService(uow, at(start + shift)).register(world["anna"], event.id)


def test_cancel_minute_before_start(uow, world, make_event):
    starts_at, event = _registered(uow, world, make_event)
    RegistrationService(uow, at(starts_at - timedelta(minutes=1))).cancel(world["anna"], event.id)
    assert uow.registrations.find_active(event.id, world["anna"].id) is None


@pytest.mark.parametrize("shift", [timedelta(0), timedelta(minutes=1)])
def test_cancel_at_or_after_start(uow, world, make_event, shift):
    starts_at, event = _registered(uow, world, make_event)
    service = RegistrationService(uow, at(starts_at + shift))
    with pytest.raises(Conflict, match="отменить запись нельзя"):
        service.cancel(world["anna"], event.id)


def _registered(uow, world, make_event):
    starts_at = in_days(4, 18)
    event = make_event(starts_at=starts_at, ends_at=in_days(4, 20))
    RegistrationService(uow, at(starts_at - timedelta(days=1))).register(world["anna"], event.id)
    return starts_at, event


def test_admin_publishes_what_it_can(uow, world, make_event, monkeypatch, caplog):
    """Массовое действие: годное публикуется, начавшееся — нет, audit пишется только по факту."""
    now = in_days(2, 19)
    fresh = make_event(status="pending", starts_at=in_days(2, 20), ends_at=in_days(2, 22), room_id=world["big"].id)
    started = make_event(status="pending", starts_at=in_days(2, 18), ends_at=in_days(2, 19))

    monkeypatch.setattr(admin, "SessionLocal", lambda: nullcontext(uow.session))
    monkeypatch.setattr(admin, "EventService", lambda unit_of_work: EventService(unit_of_work, at(now)))

    request = admin_request(f"{fresh.id},{started.id}")
    with caplog.at_level(logging.INFO, logger="sqladmin.audit"):
        asyncio.run(admin.EventAdmin._set_status(admin.EventAdmin, request, "published"))

    assert uow.events.get(fresh.id).status == "published"
    assert uow.events.get(started.id).status == "pending"
    pks = [record.getMessage().split("pk=")[1].split()[0] for record in caplog.records]
    assert pks == [str(fresh.id)]
    assert request.scope["session"]["_messages"][-1]["category"] == "danger"


def admin_request(pks: str):
    request = Request({
        "type": "http", "method": "GET", "path": "/admin/event/action/publish",
        "query_string": f"pks={pks}".encode(), "headers": [], "session": {},
    })
    request.state.user_id = 1
    request.url_for = lambda *args, **kwargs: "http://testserver/admin/event/list"
    return request
