import pytest

from tests.conftest import PASSWORD


def test_registered_user_can_login(client_for):
    client = client_for()
    response = client.post("/api/auth/register", json={
        "email": "new.student@tsu.ru", "full_name": "Мария Новикова", "password": PASSWORD,
    })
    assert response.status_code == 201
    assert response.json()["role"] == "student"

    login = client.post("/api/auth/login", json={"email": "new.student@tsu.ru", "password": PASSWORD})
    assert login.status_code == 200
    assert client.get("/api/auth/me").json()["full_name"] == "Мария Новикова"


def test_duplicate_email_is_409(client_for):
    client = client_for()
    body = {"email": "twice@tsu.ru", "full_name": "Первый Раз", "password": PASSWORD}
    assert client.post("/api/auth/register", json=body).status_code == 201

    response = client.post("/api/auth/register", json=body | {"full_name": "Второй Раз"})
    assert response.status_code == 409
    assert response.json()["detail"] == "Этот email уже зарегистрирован"


@pytest.mark.parametrize("password", ["короткий", "x" * 14])
def test_short_password_is_422(client_for, password):
    response = client_for().post("/api/auth/register", json={
        "email": "short@tsu.ru", "full_name": "Короткий Пароль", "password": password,
    })
    assert response.status_code == 422
    assert response.json()["detail"][0]["loc"][-1] == "password"


def test_password_is_not_stored_as_text(client_for, session):
    client_for().post("/api/auth/register", json={
        "email": "hash.check@tsu.ru", "full_name": "Проверка Хеша", "password": PASSWORD,
    })
    from app.models import User

    user = session.query(User).filter_by(email="hash.check@tsu.ru").one()
    assert PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2")
