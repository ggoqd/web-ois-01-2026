"""Хранилище в памяти.

Данные живут, пока работает процесс: перезапуск сервера возвращает всё к начальному
состоянию. Это временная замена базы данных.
"""
from datetime import datetime, timedelta, timezone
from itertools import count

TOMSK = timezone(timedelta(hours=7))

CLUBS = {
    1: {"id": 1, "name": "IT-клуб"},
    2: {"id": 2, "name": "Шахматный клуб"},
    3: {"id": 3, "name": "Киноклуб"},
}

ROOMS = {
    1: {"id": 1, "name": "Ауд. 214", "building": "Главный корпус", "capacity": 40},
    2: {"id": 2, "name": "Ауд. 101", "building": "Главный корпус", "capacity": 120},
    3: {"id": 3, "name": "Коворкинг", "building": "Научная библиотека", "capacity": 25},
}

EVENTS = {
    1: {
        "id": 1,
        "title": "Как устроен поиск Яндекса",
        "description": "Лекция выпускника о поисковых системах",
        "club_id": 1,
        "room_id": 1,
        "starts_at": datetime(2026, 11, 20, 18, 0, tzinfo=TOMSK),
        "ends_at": datetime(2026, 11, 20, 20, 0, tzinfo=TOMSK),
        "capacity": 40,
    },
    2: {
        "id": 2,
        "title": "Турнир по шахматам",
        "description": "Блиц, контроль 5+3",
        "club_id": 2,
        "room_id": 2,
        "starts_at": datetime(2026, 11, 22, 12, 0, tzinfo=TOMSK),
        "ends_at": datetime(2026, 11, 22, 16, 0, tzinfo=TOMSK),
        "capacity": 64,
    },
}

_event_ids = count(start=len(EVENTS) + 1)
_club_ids = count(start=len(CLUBS) + 1)


def next_event_id() -> int:
    return next(_event_ids)


def next_club_id() -> int:
    return next(_club_ids)


def find_club_by_name(name: str, exclude_id: int | None = None) -> dict | None:
    """Ищет клуб по названию без учёта регистра и лишних пробелов (BR-2)."""
    needle = name.strip().casefold()
    for club in CLUBS.values():
        if club["id"] == exclude_id:
            continue
        if club["name"].strip().casefold() == needle:
            return club
    return None


def count_events_of_club(club_id: int) -> int:
    return sum(1 for event in EVENTS.values() if event["club_id"] == club_id)
