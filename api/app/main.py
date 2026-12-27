from fastapi import FastAPI

from app.routers import auth, catalog, events, me, registrations, system
from app.admin import setup_admin

TAGS = [
    {"name": "Мероприятия", "description": "Афиша: создание, просмотр, изменение и удаление."},
    {"name": "Справочники", "description": "Клубы и аудитории."},
    {"name": "Записи", "description": "Запись на мероприятие, мои записи и отмена."},
    {"name": "Вход", "description": "Регистрация, вход, выход, смена пароля."},
    {"name": "Служебное", "description": "Проверка, что сервис жив."},
]

app = FastAPI(
    title="WEB-ОИС API",
    description="API студенческой афиши мероприятий. Бизнес-правила BR-1…BR-10 — в docs/tz.md.",
    version="0.2.0",
    openapi_tags=TAGS,
)

app.include_router(system.router)
app.include_router(catalog.router)
app.include_router(events.router)
app.include_router(auth.router)
app.include_router(registrations.router)
app.include_router(me.router)

setup_admin(app)