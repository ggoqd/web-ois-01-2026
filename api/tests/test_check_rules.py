"""Правила афиши на подделках: ни одного обращения к PostgreSQL."""

from datetime import datetime, timedelta, timezone

import pytest

from app.errors import Conflict, Invalid
from app.models import Club, Event
from app.services.events import EventService
from tests.conftest import in_days
from tests.fakes import FakeCatalogRepository, FakeEventRepository, FakeUnitOfWork, fake_uow

TOMSK = timezone(timedelta(hours=7))


def fields(uow: FakeUnitOfWork, **changes) -> dict:
    return {
        "club_id": uow.catalog.clubs[0].id, "room_id": uow.catalog.rooms[0].id,
        "title": "Семинар", "description": "",
        "starts_at": datetime(2027, 3, 1, 18, tzinfo=TOMSK),
        "ends_at": datetime(2027, 3, 1, 20, tzinfo=TOMSK),
        "capacity": 2,
    } | changes


def busy(uow: FakeUnitOfWork, **changes) -> Event:
    values = {
        "id": 7, "room_id": uow.catalog.rooms[0].id, "club_id": uow.catalog.clubs[0].id,
        "title": "Занято", "status": "published",
        "starts_at": datetime(2027, 3, 1, 19, tzinfo=TOMSK),
        "ends_at": datetime(2027, 3, 1, 21, tzinfo=TOMSK),
    } | changes
    event = Event(**values)
    uow.events.events.append(event)
    return event


def test_no_database_at_all():
    uow = fake_uow()
    with pytest.raises(Conflict, match="вмещает 2 человек"):
        EventService(uow).check_rules(fields(uow, capacity=3))


def test_capacity_matches_room():
    uow = fake_uow(capacity=5)
    assert EventService(uow).check_rules(fields(uow, capacity=5)).slug == "it"


def test_unknown_club_and_room():
    uow = fake_uow()
    with pytest.raises(Invalid, match="Клуба 99 нет"):
        EventService(uow).check_rules(fields(uow, club_id=99))
    with pytest.raises(Invalid, match="Аудитории 99 нет"):
        EventService(uow).check_rules(fields(uow, room_id=99))


@pytest.mark.parametrize("status", ["pending", "published"])
def test_active_event_occupies_room(status):
    uow = fake_uow()
    busy(uow, status=status)
    with pytest.raises(Conflict, match="занята: Занято"):
        EventService(uow).check_rules(fields(uow))


@pytest.mark.parametrize("status", ["rejected", "cancelled"])
def test_inactive_event_frees_room(status):
    uow = fake_uow()
    busy(uow, status=status)
    EventService(uow).check_rules(fields(uow))


@pytest.mark.parametrize(
    "start, end, free",
    [
        (19, 21, False),  # то же время
        (17, 19, True),   # конец ровно в начало
        (21, 23, True),   # начало ровно в конец
        (10, 18, True),   # кончается ровно в начало
        (18, 18, True),   # пустой интервал внутри чужого
    ],
)
def test_interval_borders(start, end, free):
    uow = fake_uow()
    busy(uow, starts_at=datetime(2027, 3, 1, 19, tzinfo=TOMSK), ends_at=datetime(2027, 3, 1, 21, tzinfo=TOMSK))
    data = fields(
        uow,
        starts_at=datetime(2027, 3, 1, start, tzinfo=TOMSK),
        ends_at=datetime(2027, 3, 1, end, tzinfo=TOMSK),
    )
    if free:
        EventService(uow).check_rules(data)
    else:
        with pytest.raises(Conflict, match="занята"):
            EventService(uow).check_rules(data)


def test_other_room_and_itself_do_not_count():
    uow = fake_uow()
    second = uow.catalog.clubs.append(Club(id=2, name="Шахматы", slug="chess"))
    busy(uow, room_id=20)
    EventService(uow).check_rules(fields(uow))
    EventService(uow).check_rules(fields(uow), event_id=7)  # правим то же мероприятие


def test_fakes_are_not_the_database():
    """Подделка не знает про NULL, транзакции и ограничения — только про списки."""
    uow = fake_uow()
    busy(uow, room_id=10, starts_at=in_days(1, 18), ends_at=in_days(1, 20))
    assert isinstance(uow.catalog, FakeCatalogRepository)
    assert isinstance(uow.events, FakeEventRepository)
