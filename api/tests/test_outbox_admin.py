"""Очередь под присмотром: статистика только для администратора и уборка доставленных."""

from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import select

from app.models import OutboxMessage
from app.outbox import KEEP_DELIVERED, MAX_ATTEMPTS, purge_delivered


@pytest.fixture
def uow(session):
    from app.uow import UnitOfWork
    return UnitOfWork(session)


def message(**fields) -> OutboxMessage:
    values = {"kind": "test", "recipient": "anna@test.local", "subject": "Тема", "body": "Текст"} | fields
    return OutboxMessage(**values)


def test_stats_only_for_admin(client_for, world):
    url = "/api/admin/outbox-stats"
    assert client_for(world["anna"]).get(url).status_code == 403
    assert client_for(world["irina"]).get(url).status_code == 403
    assert client_for().get(url).status_code == 401
    assert client_for(world["admin"]).get(url).status_code == 200


def test_empty_queue(client_for, world):
    response = client_for(world["admin"]).get("/api/admin/outbox-stats")
    assert response.json() == {"waiting": 0, "exhausted": 0, "oldest_waiting_seconds": None}


def test_stats_counts_waiting_exhausted_and_age(client_for, session, world):
    two_hours_ago = datetime.now(timezone.utc) - timedelta(hours=2)
    session.add_all([
        message(created_at=two_hours_ago),
        message(created_at=two_hours_ago + timedelta(minutes=10)),
        message(attempts=MAX_ATTEMPTS, created_at=two_hours_ago),
        message(sent_at=datetime.now(timezone.utc) - timedelta(days=40)),
    ])
    session.flush()

    body = client_for(world["admin"]).get("/api/admin/outbox-stats").json()
    assert body["waiting"] == 2
    assert body["exhausted"] == 1
    assert 7190 <= body["oldest_waiting_seconds"] <= 7260


def test_purge_removes_only_old_delivered(session):
    now = datetime.now(timezone.utc)
    session.add_all([
        message(sent_at=now - KEEP_DELIVERED - timedelta(days=1)),
        message(sent_at=now - timedelta(days=1)),
        message(created_at=now - timedelta(days=100)),
    ])
    session.flush()

    assert purge_delivered(session, now) == 1
    left = session.scalars(select(OutboxMessage)).all()
    assert len(left) == 2
    assert any(item.sent_at is None for item in left)


def test_purge_keeps_undelivered_forever(session):
    session.add(message(attempts=MAX_ATTEMPTS, created_at=datetime.now(timezone.utc) - timedelta(days=400)))
    session.flush()
    assert purge_delivered(session) == 0
    assert len(session.scalars(select(OutboxMessage)).all()) == 1


def test_stats_after_delivery(client_for, session, world, uow):
    uow.outbox.add(kind="test", recipient="anna@test.local", subject="Тема", body="Текст")
    uow.commit()
    session.execute(
        OutboxMessage.__table__.update().values(sent_at=datetime.now(timezone.utc))
    )
    session.flush()
    assert client_for(world["admin"]).get("/api/admin/outbox-stats").json()["waiting"] == 0
