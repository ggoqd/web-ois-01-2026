import pytest

from tests.conftest import in_days


def register(client, event):
    return client.post(f"/api/events/{event.id}/registrations")


def test_only_active_own_registrations_in_time_order(client_for, world, make_event):
    later = make_event(title="Позже", starts_at=in_days(3, 18), ends_at=in_days(3, 20))
    soon = make_event(title="Раньше", starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    future = make_event(title="Самое позднее", starts_at=in_days(5, 18), ends_at=in_days(5, 20))

    anna = client_for(world["anna"])
    assert register(anna, later).status_code == 201
    assert register(anna, future).status_code == 201
    assert register(anna, soon).status_code == 201
    assert register(client_for(world["boris"]), soon).status_code == 201

    assert anna.delete(f"/api/events/{later.id}/registrations/me").status_code == 204

    response = anna.get("/api/me/registrations")
    assert response.status_code == 200
    titles = [row["title"] for row in response.json()]
    assert titles == ["Раньше", "Самое позднее"]
    assert all(row["registration_id"] for row in response.json())
    assert response.json()[0]["club"]["name"] == "IT"


def test_empty_list_without_registrations(client_for, world):
    assert client_for(world["anna"]).get("/api/me/registrations").json() == []


def test_anonymous_is_401(client_for):
    assert client_for().get("/api/me/registrations").status_code == 401
