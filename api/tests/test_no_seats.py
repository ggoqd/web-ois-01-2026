"""Реакция «мест не осталось» — обработчик, сервис регистрации не менялся."""

import pytest
from sqlalchemy import select

from app.models import OutboxMessage

IT_ORGANIZER = "irina@test.local"
CHESS_ORGANIZER = "gleb@test.local"


@pytest.fixture
def outbox(session):
    def read() -> list[OutboxMessage]:
        return list(session.scalars(
            select(OutboxMessage).where(OutboxMessage.kind == "no_seats").order_by(OutboxMessage.id)
        ))
    return read


def test_last_seat_notifies_club_organizers(client_for, world, make_event, outbox):
    event = make_event(capacity=1)
    assert client_for(world["anna"]).post(f"/api/events/{event.id}/registrations").status_code == 201

    [message] = outbox()
    assert message.recipient == IT_ORGANIZER
    assert message.subject == f"Мест не осталось: {event.title}"
    assert "записались все 1 человек" in message.body
    assert message.sent_at is None


def test_letter_goes_to_own_club_only(client_for, world, make_event, outbox):
    event = make_event(club=world["chess"], author=world["gleb"], capacity=1)
    assert client_for(world["anna"]).post(f"/api/events/{event.id}/registrations").status_code == 201
    assert [message.recipient for message in outbox()] == [CHESS_ORGANIZER]


def test_seats_left_no_letter(client_for, world, make_event, outbox):
    event = make_event(capacity=3)
    assert client_for(world["anna"]).post(f"/api/events/{event.id}/registrations").status_code == 201
    assert outbox() == []


def test_second_fill_does_not_notify_again(client_for, world, make_event, outbox):
    event = make_event(capacity=1)
    anna = client_for(world["anna"])
    assert anna.post(f"/api/events/{event.id}/registrations").status_code == 201
    assert anna.delete(f"/api/events/{event.id}/registrations/me").status_code == 204
    assert client_for(world["boris"]).post(f"/api/events/{event.id}/registrations").status_code == 201

    assert len(outbox()) == 1


def test_capacity_drop_to_full_notifies(client_for, world, make_event, outbox):
    event = make_event(capacity=2)
    assert client_for(world["anna"]).post(f"/api/events/{event.id}/registrations").status_code == 201
    assert outbox() == []

    response = client_for(world["irina"]).patch(f"/api/events/{event.id}", json={"capacity": 1})
    assert response.status_code == 200, response.text

    [message] = outbox()
    assert "записались все 1 человек" in message.body
