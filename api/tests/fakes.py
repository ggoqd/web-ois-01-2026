"""Поддельные репозитории для проверки правил без базы.

check_rules спрашивает у репозиториев три вещи: есть ли клуб, есть ли аудитория
и не занята ли аудитория на это время. Ровно это и повторяем списками.
"""

from dataclasses import dataclass, field

from app.models import Club, Event, Room

ACTIVE = ("pending", "published")


@dataclass
class FakeCatalogRepository:
    clubs: list[Club] = field(default_factory=list)
    rooms: list[Room] = field(default_factory=list)

    def club(self, club_id: int) -> Club | None:
        return next((club for club in self.clubs if club.id == club_id), None)

    def room(self, room_id: int) -> Room | None:
        return next((room for room in self.rooms if room.id == room_id), None)


@dataclass
class FakeEventRepository:
    events: list[Event] = field(default_factory=list)

    def find_overlapping(
        self, room_id: int, starts_at, ends_at, exclude_id: int | None = None
    ) -> Event | None:
        for event in self.events:
            if event.room_id != room_id or event.id == exclude_id:
                continue
            if event.status not in ACTIVE:
                continue
            if event.starts_at < ends_at and event.ends_at > starts_at:
                return event
        return None


@dataclass
class FakeUnitOfWork:
    """Только то, что нужно EventService.check_rules: без сессии, коммитов и блокировок."""

    catalog: FakeCatalogRepository
    events: FakeEventRepository
    session: None = None

    def commit(self) -> None:
        raise AssertionError("check_rules не должен ничего сохранять")

    def flush(self) -> None:
        raise AssertionError("check_rules не должен ничего сохранять")


def fake_uow(capacity: int = 2) -> FakeUnitOfWork:
    club = Club(id=1, name="IT", slug="it")
    room = Room(id=10, name="Малая", building="А", capacity=capacity)
    return FakeUnitOfWork(FakeCatalogRepository([club], [room]), FakeEventRepository())
