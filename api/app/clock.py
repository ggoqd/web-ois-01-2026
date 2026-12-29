from collections.abc import Callable
from datetime import datetime, timezone

# Часы — это просто функция без аргументов, возвращающая момент времени.
# Так сервис не знает, откуда берётся «сейчас», и в тестах его можно подставить.
Clock = Callable[[], datetime]


def utcnow() -> datetime:
    return datetime.now(timezone.utc)
