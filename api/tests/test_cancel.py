"""Отмена мероприятия организатором: права, письма, освобождение аудитории."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.deps import get_clock
from app.errors import Conflict, Forbidden, NotFound
from app.main import app
from app.models import Event, OutboxMessage, Registration
from app.services.events import EventService
from app.uow import UnitOfWork
from tests.conftest import in_days


@pytest.fixture
def uow(session):
    return UnitOfWork(session)


def outbox(session) -> list[OutboxMessage]:
    return list(session.scalars(select(OutboxMessage).order_by(OutboxMessage.id)))


def test_organizer_cancels_published(client_for, world, make_event):
    event = make_event()
    response = client_for(world["irina"]).post(f"/api/events/{event.id}/cancel")
    assert response.status_code == 200, response.text
    assert response.json()["status"] == "cancelled"


def test_pending_event_can_be_cancelled(client_for, world, make_event):
    event = make_event(status="pending")
    assert client_for(world["irina"]).post(f"/api/events/{event.id}/cancel").status_code == 200


def test_admin_cancels_foreign_event(client_for, world, make_event):
    event = make_event()
    assert client_for(world["admin"]).post(f"/api/events/{event.id}/cancel").status_code == 200


def test_foreign_organizer_and_anonymous_are_refused(client_for, world, make_event):
    event = make_event()
    assert client_for(world["gleb"]).post(f"/api/events/{event.id}/cancel").status_code == 403
    assert client_for().post(f"/api/events/{event.id}/cancel").status_code == 401


def test_cancel_twice_conflicts(client_for, world, make_event):
    event = make_event()
    irina = client_for(world["irina"])
    assert irina.post(f"/api/events/{event.id}/cancel").status_code == 200
    response = irina.post(f"/api/events/{event.id}/cancel")
    assert response.status_code == 409
    assert response.json()["detail"] == "Мероприятие уже отменено"


def test_rejected_event_cannot_be_cancelled(uow, world, make_event):
    event = make_event(status="rejected")
    with pytest.raises(Conflict, match="отменить нельзя"):
        EventService(uow).cancel(world["irina"], event.id)


def test_started_event_cannot_be_cancelled(uow, world, make_event):
    start = in_days(2, 18)
    event = make_event(starts_at=start, ends_at=in_days(2, 20))
    with pytest.raises(Conflict, match="уже началось"):
        EventService(uow, lambda: start + timedelta(minutes=1)).cancel(world["irina"], event.id)
    assert EventService(uow).cancel(world["irina"], event.id).status == "cancelled"


def test_cancel_of_started_event_by_api(client_for, world, make_event):
    start = in_days(2, 18)
    event = make_event(starts_at=start, ends_at=in_days(2, 20))
    app.dependency_overrides[get_clock] = lambda: (lambda: start)
    try:
        response = client_for(world["irina"]).post(f"/api/events/{event.id}/cancel")
    finally:
        app.dependency_overrides.pop(get_clock, None)
    assert response.status_code == 409
    assert "уже началось" in response.json()["detail"]


def test_unknown_event(client_for, world):
    assert client_for(world["irina"]).post("/api/events/999/cancel").status_code == 404


def test_letters_only_to_active_participants(client_for, session, world, make_event):
    event = make_event(capacity=3)
    session.add_all([
        Registration(event_id=event.id, user_id=world["anna"].id),
        Registration(event_id=event.id, user_id=world["boris"].id, status="cancelled"),
    ])
    session.flush()

    assert client_for(world["irina"]).post(f"/api/events/{event.id}/cancel").status_code == 200

    [message] = outbox(session)
    assert message.kind == "event_cancelled"
    assert message.recipient == "anna@test.local"
    assert f"«{event.title}»" in message.body
    assert message.sent_at is None


def test_cancelled_event_frees_the_room(client_for, world, make_event):
    event = make_event(starts_at=in_days(5, 18), ends_at=in_days(5, 20))
    irina = client_for(world["irina"])
    assert irina.post(f"/api/events/{event.id}/cancel").status_code == 200

    response = irina.post("/api/events", json={
        "club_id": world["it"].id, "room_id": world["small"].id, "title": "Новое в то же время",
        "starts_at": in_days(5, 18).isoformat(), "ends_at": in_days(5, 20).isoformat(), "capacity": 2,
    })
    assert response.status_code == 201, response.text


def test_registrations_become_cancelled(session, world, make_event):
    event = make_event(capacity=2)
    registration = Registration(event_id=event.id, user_id=world["anna"].id)
    session.add(registration)
    session.flush()

    UnitOfWork(session).commit()
    EventService(UnitOfWork(session)).cancel(world["irina"], event.id)
    assert session.get(Registration, registration.id).status == "cancelled"


def test_cancelled_event_leaves_my_registrations(client_for, world, make_event):
    event = make_event()
    anna = client_for(world["anna"])
    assert anna.post(f"/api/events/{event.id}/registrations").status_code == 201
    assert client_for(world["irina"]).post(f"/api/events/{event.id}/cancel").status_code == 200
    assert anna.get("/api/me/registrations").json() == []


def test_cancelled_event_is_hidden_from_afisha(client_for, world, session, make_event):
    event = make_event()
    assert client_for(world["irina"]).post(f"/api/events/{event.id}/cancel").status_code == 200
    assert session.get(Event, event.id).status == "cancelled"
    assert client_for().get(f"/api/events/{event.id}").status_code == 404
