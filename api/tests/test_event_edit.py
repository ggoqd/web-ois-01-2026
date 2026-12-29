import pytest

from app.models import Registration
from tests.conftest import in_days


def patch_event(client, event, **fields):
    return client.patch(f"/api/events/{event.id}", json=fields)


def test_organizer_edits_own_event(client_for, world, make_event):
    event = make_event(title="Старое название")
    response = patch_event(client_for(world["irina"]), event, title="Новое название")
    assert response.status_code == 200
    assert response.json()["title"] == "Новое название"
    assert response.json()["free_seats"] == 2


def test_partial_update_keeps_other_fields(client_for, world, make_event):
    event = make_event(title="Лекция", capacity=2)
    response = patch_event(client_for(world["irina"]), event, capacity=1)
    body = response.json()
    assert response.status_code == 200
    assert (body["capacity"], body["title"], body["room"]["id"]) == (1, "Лекция", world["small"].id)


def test_shift_inside_own_time_does_not_conflict(client_for, world, make_event):
    """BR-1: мероприятие не должно пересекаться с самим собой. Сдвиг внутри своего времени — 200."""
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    response = patch_event(
        client_for(world["irina"]), event,
        starts_at=in_days(2, 18).isoformat(), ends_at=in_days(2, 19).isoformat(),
    )
    assert response.status_code == 200
    assert response.json()["ends_at"].startswith(in_days(2, 19).date().isoformat())


@pytest.mark.parametrize("start", [18, 19, 17])
def test_room_busy_by_another_event(client_for, world, make_event, start):
    """BR-1 при изменении: та же проверка, что при создании."""
    make_event(title="Занято", starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    event = make_event(title="Своё", starts_at=in_days(3, 18), ends_at=in_days(3, 20))
    response = patch_event(
        client_for(world["irina"]), event,
        starts_at=in_days(2, start).isoformat(), ends_at=in_days(2, start + 2).isoformat(),
    )
    assert response.status_code == 409
    assert "Занято" in response.json()["detail"]


def test_capacity_not_above_room(client_for, world, make_event):
    """BR-6: лимит мест не больше вместимости аудитории."""
    event = make_event(capacity=2)
    response = patch_event(client_for(world["irina"]), event, capacity=3)
    assert response.status_code == 409
    assert "вмещает 2" in response.json()["detail"]


def test_end_before_start_rejected(client_for, world, make_event):
    """BR-7: конец позже начала — проверяется и при изменении."""
    event = make_event(starts_at=in_days(2, 18), ends_at=in_days(2, 20))
    response = patch_event(client_for(world["irina"]), event, ends_at=in_days(2, 17).isoformat())
    assert response.status_code == 422


def test_missing_event_is_404(client_for, world):
    response = client_for(world["irina"]).patch("/api/events/9999", json={"title": "Нет такого"})
    assert response.status_code == 404


@pytest.mark.parametrize(("who", "code"), [("gleb", 403), ("anna", 403), (None, 401)])
def test_foreign_event_cannot_be_edited(client_for, world, make_event, who, code):
    """BR-8: менять может только организатор клуба и администратор."""
    event = make_event()
    client = client_for(world[who] if who else None)
    assert patch_event(client, event, title="Чужое").status_code == code


def test_admin_edits_any_event(client_for, world, make_event):
    event = make_event()
    assert patch_event(client_for(world["admin"]), event, title="Правка админа").status_code == 200


def test_organizer_deletes_own_event(client_for, world, make_event):
    event = make_event()
    assert client_for(world["irina"]).delete(f"/api/events/{event.id}").status_code == 204
    assert client_for().get(f"/api/events/{event.id}").status_code == 404


@pytest.mark.parametrize(("who", "code"), [("gleb", 403), ("anna", 403), (None, 401)])
def test_foreign_event_cannot_be_deleted(client_for, world, make_event, who, code):
    event = make_event()
    client = client_for(world[who] if who else None)
    assert client.delete(f"/api/events/{event.id}").status_code == code


def test_delete_takes_registrations_with_it(client_for, world, make_event, session):
    event = make_event(capacity=2)
    client_for(world["anna"]).post(f"/api/events/{event.id}/registrations")
    assert session.query(Registration).filter_by(event_id=event.id).count() == 1

    assert client_for(world["irina"]).delete(f"/api/events/{event.id}").status_code == 204
    assert session.query(Registration).filter_by(event_id=event.id).count() == 0
