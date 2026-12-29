import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.notifier import Notifier
from app.repositories import OutboxRepository

logger = logging.getLogger("app.outbox")

BATCH = 20
MAX_ATTEMPTS = 5
INTERVAL = 2.0
KEEP_DELIVERED = timedelta(days=30)
CLEANUP_INTERVAL = 3600.0

def deliver_pending(session: Session, notifier: Notifier, *, skip_locked: bool = True) -> int:
    delivered = 0
    for message in OutboxRepository(session).take_pending(BATCH, MAX_ATTEMPTS, skip_locked=skip_locked):
        message.attempts += 1
        try:
            notifier.send(message.id, message.recipient, message.subject, message.body)
        except Exception as exc:
            message.last_error = f"{type(exc).__name__}: {exc}"[:500]
            logger.warning("Не доставлено сообщение %s (попытка %s): %s", message.id, message.attempts, exc,
                           extra={"action": "notify_failed", "message_id": message.id})
        else:
            message.sent_at = datetime.now(timezone.utc)
            delivered += 1
    session.commit()
    return delivered

def deliver_once(notifier: Notifier, *, skip_locked: bool = True) -> int:
    with SessionLocal() as session:
        return deliver_pending(session, notifier, skip_locked=skip_locked)

def purge_delivered(session: Session, now: datetime | None = None) -> int:
    """Доставленные сообщения старше 30 дней. Недоставленные остаются навсегда."""
    moment = (now or datetime.now(timezone.utc)) - KEEP_DELIVERED
    removed = OutboxRepository(session).delete_delivered_before(moment)
    session.commit()
    return removed

def purge_once() -> int:
    with SessionLocal() as session:
        return purge_delivered(session)


async def run_outbox(notifier: Notifier) -> None:
    while True:
        try:
            await asyncio.to_thread(deliver_once, notifier)
        except Exception:
            logger.exception("Сбой цикла доставки, повтор через %s с", INTERVAL)
        await asyncio.sleep(INTERVAL)


async def run_cleanup() -> None:
    while True:
        try:
            removed = await asyncio.to_thread(purge_once)
            if removed:
                logger.info("Убрано доставленных сообщений старше 30 дней: %s", removed,
                            extra={"action": "outbox_cleaned", "removed": removed})
        except Exception:
            logger.exception("Сбой уборки очереди, повтор через %s с", CLEANUP_INTERVAL)
        await asyncio.sleep(CLEANUP_INTERVAL)
