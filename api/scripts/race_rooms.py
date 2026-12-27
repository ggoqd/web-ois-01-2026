"""Гонка за аудиторию: три запроса одновременно бронируют одну аудиторию на одно время.

Запуск (API должен быть поднят):
    python api/scripts/race_rooms.py
    API_URL=http://localhost:8000 python api/scripts/race_rooms.py

Скрипт не падает, если параллельно его запустить дважды: каждый запуск берёт свой
будущий слот, поэтому предыдущие мероприятия в той же аудитории не мешают.
"""
import json
import os
import random
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from threading import Barrier

API = os.environ.get("API_URL", "http://localhost:8000").rstrip("/")
TOMSK = timezone(timedelta(hours=7))
PARALLEL = 3


def request(method: str, path: str, payload: dict | None = None) -> tuple[int, dict]:
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(
        f"{API}{path}", data=data, method=method,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=30) as response:
            body = response.read().decode()
            return response.status, json.loads(body) if body else {}
    except urllib.error.HTTPError as exc:
        body = exc.read().decode()
        return exc.code, json.loads(body) if body else {}


def main() -> None:
    status, rooms = request("GET", "/api/rooms")
    status_clubs, clubs = request("GET", "/api/clubs")
    if status != 200 or status_clubs != 200:
        raise SystemExit(f"API не отвечает: /api/rooms -> {status}, /api/clubs -> {status_clubs}")

    room = random.choice(rooms)
    club = random.choice(clubs)

    # Свой слот на каждый запуск: случайный вечер в ближайший год, чтобы не пересечься
    # с мероприятиями прошлых запусков и с демо-данными.
    day = datetime.now(TOMSK) + timedelta(days=random.randint(30, 400))
    starts_at = day.replace(hour=18, minute=0, second=0, microsecond=0)
    ends_at = starts_at + timedelta(hours=2)

    payload = {
        "title": "Гонка за аудиторию",
        "description": "Три одновременных запроса на одну аудиторию",
        "club_id": club["id"],
        "room_id": room["id"],
        "starts_at": starts_at.isoformat(),
        "ends_at": ends_at.isoformat(),
        "capacity": min(10, room["capacity"]),
    }

    print(f"Аудитория: {room['name']} | клуб: {club['name']} | {starts_at:%d.%m.%Y %H:%M}–{ends_at:%H:%M}")
    barrier = Barrier(PARALLEL)

    def create(number: int) -> tuple[int, dict]:
        barrier.wait()  # все три запроса уходят одновременно
        return request("POST", "/api/events", {**payload, "description": f"запрос №{number}"})

    with ThreadPoolExecutor(max_workers=PARALLEL) as pool:
        results = list(pool.map(create, range(1, PARALLEL + 1)))

    created = 0
    print()
    for number, (code, body) in enumerate(results, start=1):
        if code == 201:
            created += 1
            print(f"  запрос {number}: {code} — мероприятие создано, id={body.get('id')}")
        else:
            print(f"  запрос {number}: {code} — {body.get('detail')}")

    print(f"\nСоздано мероприятий: {created} из {PARALLEL}")


if __name__ == "__main__":
    main()
