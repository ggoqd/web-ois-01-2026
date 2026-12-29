import asyncio
import logging
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.notifier import Notifier
from app.repositories import OutboxRepository

logger = logging.getLogger("app.outbox")

BATCH = 20
MAX_ATTEMPTS = 5
INTERVAL = 2.0

def deliver_pending(session: Session, notifier: Notifier) -> int:
    delivered = 0
    for message in OutboxRepository(session).take_pending(BATCH, MAX_ATTEMPTS):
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

def deliver_once(notifier: Notifier) -> int:
    with SessionLocal() as session:
        return deliver_pending(session, notifier)


async def run_outbox(notifier: Notifier) -> None:
    while True:
        try:
            await asyncio.to_thread(deliver_once, notifier)
        except Exception:
            logger.exception("Сбой цикла доставки, повтор через %s с", INTERVAL)
        await asyncio.sleep(INTERVAL)

