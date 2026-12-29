import asyncio
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.live import hub
from app.logs import RequestLogMiddleware, request_id_var, setup_logging
from app.routers import auth, registrations, catalog, events, me, system, live
from app.admin import setup_admin
from app.settings import settings

setup_logging(settings)

TAGS = [
    {"name": "Мероприятия", "description": "Афиша: создание, просмотр, изменение и удаление."},
    {"name": "Записи", "description": "Запись студентов на мероприятия."},
    {"name": "Вход", "description": "Регистрация, вход и выход. Сессия хранится в cookie `session`."},
    {"name": "Реальное время", "description": "Потоки Server-Sent Events."},
    {"name": "Справочники", "description": "Клубы и аудитории."},
    {"name": "Служебное", "description": "Проверка, что сервис жив."},
]

@asynccontextmanager
async def lifespan(app: FastAPI):
    listener = asyncio.create_task(hub.listen())
    yield
    listener.cancel()

app = FastAPI(
    lifespan=lifespan,
    title="WEB-ОИС API",
    description="API студенческой афиши мероприятий. Бизнес-правила BR-1…BR-10 — в docs/tz.md.",
    version="0.6.0",
    openapi_tags=TAGS,
)

app.add_middleware(RequestLogMiddleware)

error_log = logging.getLogger("app.errors")


@app.exception_handler(Exception)
async def unhandled_exception(request: Request, exc: Exception) -> JSONResponse:
    """Необработанная ошибка: в лог — с номером запроса и трассировкой, клиенту — 500 без подробностей.

    Внутренние детали в ответе помогают только тому, кто ищет уязвимости.
    """
    request_id = request.scope.get("state", {}).get("request_id", "-")
    token = request_id_var.set(request_id)
    try:
        error_log.error(
            "Необработанная ошибка: %s %s", request.method, request.url.path,
            exc_info=exc,
            extra={"method": request.method, "path": request.url.path, "request_id": request_id},
        )
    finally:
        request_id_var.reset(token)
    return JSONResponse(
        status_code=500,
        content={"detail": "Внутренняя ошибка сервера"},
        headers={"x-request-id": request_id},
    )

app.include_router(system.router)
app.include_router(catalog.router)
app.include_router(events.router)
app.include_router(auth.router)
app.include_router(registrations.router)
app.include_router(me.router)
app.include_router(live.router)

setup_admin(app)