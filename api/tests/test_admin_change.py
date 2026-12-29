"""Перенос через админку даёт те же письма, что и через API."""

import asyncio
from contextlib import nullcontext

import pytest
from sqlalchemy import select
from starlette.requests import Request

from app import admin
from app.models import OutboxMessage, Registration
from tests.conftest import in_days


def admin_request() -> Request:
    request = Request({
        "type": "http", "method": "POST", "path": "/admin/event/edit/1",
        "query_string": b"", "headers": [], "session": {},
    })
    request.state.user_id = 1
    return request


def form_data(world, starts_at, ends_at, capacity: int) -> dict:
    return {
        "club": str(world["it"].id), "room": str(world["small"].id),
        "starts_at": starts_at, "ends_at": ends_at, "capacity": capacity,
    }


def save_through_admin(monkeypatch, session, event, data) -> None:
    """Повторяет то, что делает sqladmin: сначала on_model_change, потом after_model_change."""
    monkeypatch.setattr(admin, "SessionLocal", lambda: nullcontext(session))
    request = admin_request()
    asyncio.run(admin.EventAdmin.on_model_change(admin.EventAdmin, data, event, False, request))
    asyncio.run(admin.EventAdmin.after_model_change(admin.EventAdmin, data, event, False, request))


@pytest.fixture
def outbox(session):
    def read() -> list[OutboxMessage]:
        return list(session.scalars(select(OutboxMessage).order_by(OutboxMessage.id)))
    return read


def test_reschedule_in_admin_notifies_participants(monkeypatch, session, world, make_event, outbox):
    event = make_event(capacity=2)
    session.add(Registration(event_id=event.id, user_id=world["anna"].id))
    session.flush()

    new_start, new_end = in_days(3, 10), in_days(3, 12)
    save_through_admin(monkeypatch, session, event, form_data(world, new_start, new_end, 2))

    [message] = outbox()
    assert message.kind == "event_rescheduled"
    assert message.recipient == "anna@test.local"
    assert f"{new_start:%d.%m} 10:00–12:00" in message.body


def test_admin_and_api_make_the_same_letter(monkeypatch, client_for, session, world, make_event, outbox):
    moved_by_admin = make_event(title="Лекция", capacity=2)
    moved_by_api = make_event(title="Лекция", room=world["big"], capacity=2)
    session.add_all([
        Registration(event_id=moved_by_admin.id, user_id=world["anna"].id),
        Registration(event_id=moved_by_api.id, user_id=world["anna"].id),
    ])
    session.flush()

    new_start, new_end = in_days(4, 10), in_days(4, 12)
    save_through_admin(monkeypatch, session, moved_by_admin, form_data(world, new_start, new_end, 2))
    response = client_for(world["irina"]).patch(
        f"/api/events/{moved_by_api.id}",
        json={"starts_at": new_start.isoformat(), "ends_at": new_end.isoformat()},
    )
    assert response.status_code == 200, response.text

    first, second = outbox()
    same_room = lambda text: text.replace("«Большая»", "«Малая»")
    assert first.subject == second.subject
    assert first.body == same_room(second.body)


def test_nothing_changed_no_letters(monkeypatch, session, world, make_event, outbox):
    event = make_event()
    session.add(Registration(event_id=event.id, user_id=world["anna"].id))
    session.flush()

    save_through_admin(
        monkeypatch, session, event,
        form_data(world, event.starts_at, event.ends_at, event.capacity),
    )
    assert outbox() == []


def test_creation_does_not_notify(monkeypatch, session, world, make_event, outbox):
    event = make_event()
    monkeypatch.setattr(admin, "SessionLocal", lambda: nullcontext(session))
    request = admin_request()
    data = form_data(world, in_days(6, 10), in_days(6, 12), 2)
    asyncio.run(admin.EventAdmin.on_model_change(admin.EventAdmin, data, event, True, request))
    asyncio.run(admin.EventAdmin.after_model_change(admin.EventAdmin, data, event, True, request))
    assert outbox() == []
