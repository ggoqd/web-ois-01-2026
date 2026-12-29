from fastapi import APIRouter

from app.auth import AdminUser
from app.deps import UowDep
from app.outbox import MAX_ATTEMPTS
from app.schemas import ErrorResponse, OutboxStats

router = APIRouter(prefix="/api/admin", tags=["Администрирование"])


@router.get(
    "/outbox-stats",
    response_model=OutboxStats,
    responses={
        401: {"model": ErrorResponse, "description": "Не выполнен вход"},
        403: {"model": ErrorResponse, "description": "Только администратор"},
    },
    summary="Состояние очереди писем",
)
def outbox_stats(user: AdminUser, uow: UowDep):
    return uow.outbox.stats(MAX_ATTEMPTS)
