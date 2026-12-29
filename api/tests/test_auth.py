import pytest


def login(client, email, password="test-password-123"):
    return client.post("/api/auth/login", json={"email": email, "password": password})


def test_wrong_password_and_unknown_email_are_indistinguishable(client_for):
    """Один и тот же ответ: иначе перебором видно, какие email зарегистрированы."""
    client = client_for()
    wrong = login(client, "anna@test.local", "не тот пароль")
    unknown = login(client, "nobody@test.local", "не тот пароль")
    assert wrong.status_code == unknown.status_code == 401
    assert wrong.json() == unknown.json()


def test_inactive_user_gets_same_answer(client_for, world, session):
    world["vera"].is_active = False
    session.flush()
    response = login(client_for(), "vera@test.local")
    assert response.status_code == 401
    assert response.json()["detail"] == "Неверный email или пароль"


def test_login_opens_session(client_for, world):
    client = client_for()
    assert login(client, "ANNA@test.local").status_code == 200
    me = client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["email"] == "anna@test.local"


def test_logout_closes_session(client_for, world):
    client = client_for(world["anna"])
    assert client.get("/api/auth/me").status_code == 200
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


def test_logout_without_login(client_for):
    assert client_for().post("/api/auth/logout").status_code == 401


def test_me_without_cookie(client_for):
    assert client_for().get("/api/auth/me").status_code == 401


def test_failed_login_is_logged_without_password(client_for, world, caplog):
    """В логе есть email и причина, но нет пароля."""
    with caplog.at_level("WARNING", logger="app.auth"):
        login(client_for(), "anna@test.local", "секретный-пароль-123")
    record = next(r for r in caplog.records if getattr(r, "action", None) == "login_failed")
    assert record.email == "anna@test.local"
    assert record.reason == "bad_password"
    assert "секретный-пароль-123" not in record.getMessage()
    assert "секретный-пароль-123" not in str(vars(record))


@pytest.mark.parametrize(
    ("email", "reason"),
    [("anna@test.local", "bad_password"), ("nobody@test.local", "unknown_email")],
)
def test_login_failure_reason(client_for, world, caplog, email, reason):
    with caplog.at_level("WARNING", logger="app.auth"):
        login(client_for(), email, "мимо")
    record = next(r for r in caplog.records if getattr(r, "action", None) == "login_failed")
    assert record.reason == reason
    assert record.levelname == "WARNING"
