"""Эксперимент: две доставки одновременно на очереди из 100 сообщений.

Запуск (база должна быть пустой по outbox, скрипт сам её очищает):

    python -m scripts.outbox_race

Печатает для обоих режимов: сколько сообщений доставлено дважды и за сколько секунд.
"""

import collections
import threading
import time

from sqlalchemy import delete

from app.db import SessionLocal
from app.models import OutboxMessage
from app.outbox import BATCH, deliver_once, MAX_ATTEMPTS  # noqa: F401  (BATCH — чтобы было видно размер пачки)

COUNT = 100
SEND_DELAY = 0.002


class CountingNotifier:
    def __init__(self) -> None:
        self.counts: collections.Counter[int] = collections.Counter()
        self.lock = threading.Lock()

    def send(self, message_id: int, recipient: str, subject: str, body: str) -> None:
        time.sleep(SEND_DELAY)  # имитация сети: без задержки окно гонки слишком узкое
        with self.lock:
            self.counts[message_id] += 1


def reset(count: int = COUNT) -> None:
    with SessionLocal() as session:
        session.execute(delete(OutboxMessage))
        session.add_all([
            OutboxMessage(kind="bench", recipient=f"user{i}@test.local", subject="Тема", body="Текст")
            for i in range(count)
        ])
        session.commit()


def worker(notifier: CountingNotifier, skip_locked: bool, stop: threading.Event, result: list[int]) -> None:
    sent = 0
    while not stop.is_set():
        batch = deliver_once(notifier, skip_locked=skip_locked)
        sent += batch
        if batch == 0:
            stop.set()
    result.append(sent)


def run_once(skip_locked: bool) -> None:
    reset()
    notifier = CountingNotifier()
    stop = threading.Event()
    result: list[int] = []
    threads = [
        threading.Thread(target=worker, args=(notifier, skip_locked, stop, result)) for _ in range(2)
    ]

    started = time.perf_counter()
    for thread in threads:
        thread.start()
    time.sleep(0.05)  # чтобы оба потока начали одновременно
    for thread in threads:
        thread.join(timeout=120)
    elapsed = time.perf_counter() - started

    delivered = sum(notifier.counts.values())
    duplicates = {message_id: times for message_id, times in notifier.counts.items() if times > 1}
    twice = sum(times - 1 for times in duplicates.values())
    print(
        f"skip_locked={skip_locked}: отправок {delivered}, уникальных {len(notifier.counts)}, "
        f"повторных {twice}, время {elapsed:.2f} с, по потокам {sorted(result)}"
    )


if __name__ == "__main__":
    print(f"Очередь: {COUNT} сообщений, пачка {BATCH}, задержка отправки {SEND_DELAY * 1000:.0f} мс")
    for attempt in (1, 2, 3):
        print(f"Попытка {attempt}")
        run_once(skip_locked=True)
        run_once(skip_locked=False)
