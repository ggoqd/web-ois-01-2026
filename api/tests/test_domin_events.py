import pytest
from sqlalchemy import select

from app.domain_events import EventRescheduled, SeatsChanged
from app.errors import Conflict
from app.models import Event, OutboxMessage, Registration
from app.outbox import MAX_ATTEMPTS, deliver_pending
from app.services.events import EventService
from app.uow import UnitOfWork
from tests.conftest import in_days

class MemoryNotifier:
    def __init__(self, fail_times: int = 0) -> None:
        self.sent: list[tuple[int, str, str]] = []
        self.fail_times = fail_times

    def send(self, message_id: int, recipient: str, subject: str, body: str) -> None:
        if self.fail_times > 0:
            self.fail_times -= 1
            raise ConnectionError("канал недоступен")
        self.sent.append((message_id, recipient, subject))


@pytest.fixture
def uow(session):
    return UnitOfWork(session)


def outbox(session) -> list[OutboxMessage]:
    return list(session.scalars(select(OutboxMessage).order_by(OutboxMessage.id)))


def test_new_capacity_changes_seats(uow, world, make_event):
    event = make_event(capacity=1)
    EventService(uow).update(world["irina"], event.id, {"capacity": 2})
    assert SeatsChanged(event.id) in uow.dispatched


def test_same_values_change_nothing(uow, world, make_event):
    event = make_event()
    EventService(uow).update(world["irina"], event.id, {"starts_at": event.starts_at, "capacity": event.capacity})
    assert uow.dispatched == []


def test_reschedule_notifies_active_participants(client_for, session, world, make_event):
    event = make_event(capacity=2)
    session.add_all([
        Registration(event_id=event.id, user_id=world["anna"].id),
        Registration(event_id=event.id, user_id=world["boris"].id, status="cancelled"),
    ])
    session.flush()
    new_start, new_end = in_days(3, 10), in_days(3, 12)
    response = client_for(world["irina"]).patch(
        f"/api/events/{event.id}", json={"starts_at": new_start.isoformat(), "ends_at": new_end.isoformat()}
    )
    assert response.status_code == 200, response.text
    [message] = outbox(session)
    assert message.recipient == "anna@test.local"
    assert f"{new_start:%d.%m} 10:00–12:00" in message.body
    assert message.sent_at is None  # записано в очередь, ещё не отправлено


def test_rolled_back_change_queues_nothing(uow, session, world, make_event):
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    session.add(Registration(event_id=event.id, user_id=world["anna"].id))
    session.flush()
    uow.events.add(Event(club=world["it"], room=world["small"], author=world["irina"], title="Мешает",
                         starts_at=in_days(2, 19), ends_at=in_days(2, 21), capacity=1))
    uow.record(EventRescheduled(event.id, event.starts_at, event.ends_at))
    with pytest.raises(Conflict):
        uow.commit()
    assert outbox(session) == []
    assert uow.dispatched == []


def queue(uow, count: int = 1) -> None:
    for i in range(count):
        uow.outbox.add(kind="test", recipient=f"user{i}@test.local", subject="Тема", body="Текст")
    uow.commit()


def test_delivery_marks_sent(uow, session):
    queue(uow, count=2)
    notifier = MemoryNotifier()
    assert deliver_pending(session, notifier) == 2
    assert [recipient for _, recipient, _ in notifier.sent] == ["user0@test.local", "user1@test.local"]
    assert all(m.sent_at is not None for m in outbox(session))
    assert deliver_pending(session, notifier) == 0


def test_failed_delivery_is_retried(uow, session):
    queue(uow)
    notifier = MemoryNotifier(fail_times=1)
    assert deliver_pending(session, notifier) == 0
    [message] = outbox(session)
    assert (message.sent_at, message.attempts) == (None, 1)
    assert "канал недоступен" in message.last_error
    assert deliver_pending(session, notifier) == 1
    assert message.sent_at is not None


def test_gives_up_after_max_attempts(uow, session):
    queue(uow)
    notifier = MemoryNotifier(fail_times=100)
    for _ in range(MAX_ATTEMPTS + 2):
        deliver_pending(session, notifier)
    [message] = outbox(session)
    assert (message.sent_at, message.attempts) == (None, MAX_ATTEMPTS)