import json
import logging

import pytest

from tests.conftest import in_days


@pytest.mark.parametrize(
    ("setup", "reason"),
    [
        ("not_published", "not_published"),
        ("already_started", "already_started"),
        ("already_registered", "already_registered"),
        ("no_seats", "no_seats"),
    ],
)
def test_every_rejection_is_logged_with_reason(client_for, world, make_event, caplog, setup, reason):
    """Жалоба «не смог записаться» разбирается одним grep по reason."""
    fields = {"capacity": 1}
    if setup == "not_published":
        fields["status"] = "pending"
    if setup == "already_started":
        fields["starts_at"], fields["ends_at"] = in_days(0, 0), in_days(2, 0)
    event = make_event(**fields)

    anna = client_for(world["anna"])
    if setup == "already_registered":
        assert anna.post(f"/api/events/{event.id}/registrations").status_code == 201
    elif setup == "no_seats":
        assert client_for(world["boris"]).post(f"/api/events/{event.id}/registrations").status_code == 201

    with caplog.at_level(logging.INFO, logger="app.registrations"):
        response = anna.post(f"/api/events/{event.id}/registrations")
    assert response.status_code == 409

    record = next(r for r in caplog.records if getattr(r, "action", None) == "register_rejected")
    assert record.reason == reason
    assert record.event_id == event.id
    assert record.user_id == world["anna"].id


def test_unhandled_error_is_logged_and_hidden_from_client(broken_endpoint, caplog):
    with caplog.at_level(logging.ERROR, logger="app.errors"):
        response = broken_endpoint.get("/api/_test/broken", headers={"x-request-id": "trace-me-1"})

    assert response.status_code == 500
    assert response.json() == {"detail": "Внутренняя ошибка сервера"}
    assert "Traceback" not in response.text
    assert response.headers["x-request-id"] == "trace-me-1"

    record = next(r for r in caplog.records if r.name == "app.errors")
    assert record.levelname == "ERROR"
    assert record.request_id == "trace-me-1"
    assert record.exc_info is not None
    assert "RuntimeError: тестовая поломка" in logging.Formatter().formatException(record.exc_info)


def test_json_format_has_level_request_id_and_message(client_for, json_logs):
    response = client_for().get("/api/health")
    assert response.status_code == 200

    assert json_logs, "форматтер не выдал ни одной строки"
    for line in json_logs:
        data = json.loads(line)
        assert {"level", "request_id", "message"} <= data.keys()

    access = next(item for item in map(json.loads, json_logs) if "GET /api/health" in item["message"])
    assert access["level"] == "INFO"
    assert access["request_id"] == response.headers["x-request-id"]
    assert access["status"] == 200
    assert access["duration_ms"] >= 0
