import logging

from app.models import User
from app.security import hash_password
from app.uow import UnitOfWork

logger = logging.getLogger("app.auth")


class UserService:
    def __init__(self, uow: UnitOfWork) -> None:
        self.uow = uow

    def register(self, email: str, full_name: str, password: str) -> User:
        """Создать студента. Повторный email отсекает уникальный индекс users_email_key."""
        user = User(email=email, full_name=full_name, password_hash=hash_password(password))
        self.uow.users.add(user)
        self.uow.commit()
        logger.info("Зарегистрирован пользователь %s", user.id, extra={"action": "user_registered", "user_id": user.id})
        return user

    def by_email(self, email: str) -> User | None:
        """Поиск для входа: пароль проверяет вызывающий код, здесь только данные."""
        return self.uow.users.by_email(email)
