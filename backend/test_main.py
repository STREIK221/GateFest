import pytest
from fastapi.testclient import TestClient

from . import db, main


@pytest.fixture
def client(tmp_path, monkeypatch):
    engine = db.database("sqlite:///" + str(tmp_path / "test.db"))
    db.metadata.create_all(engine)
    monkeypatch.setattr(main, "engine", engine)
    main.attempts.clear()
    with TestClient(main.app, headers={"X-GateFest": "1"}) as api:
        yield api
    engine.dispose()


def test_auth(client):
    data = {"email": " User@example.org ", "password": "example-12345"}
    signup = dict(**data, name="Тест")
    assert client.get("/api/health").is_success
    assert client.get("/api/me").status_code == 401
    assert (
        client.post("/api/register", json=signup | {"role": "ORGANIZER"}).status_code
        == 422
    )
    assert client.post("/api/register", json=signup).status_code == 201
    assert (
        client.post(
            "/api/register", json=signup | {"email": "user@example.org"}
        ).status_code
        == 409
    )
    assert (
        client.post("/api/login", json=data | {"password": "wrong-pass"}).status_code
        == 401
    )
    assert client.post("/api/login", json=data).is_success
    assert client.get("/api/me").json()["role"] == "VISITOR"
    assert client.post("/api/logout", headers={"X-GateFest": "0"}).status_code == 403
    assert client.post("/api/logout").is_success
    assert client.get("/api/me").status_code == 401


def test_roles(client):
    url = "/api/admin/venues"
    assert client.get(url).status_code == 401
    creds = {"email": "demo@example.org", "password": "only-for-test"}
    client.post("/api/register", json=creds | {"name": "Посетитель"}).raise_for_status()
    client.post("/api/login", json=creds).raise_for_status()
    assert client.get(url).status_code == 403
    creds["email"] = "admin@example.org"
    main.create_user(main.Signup(**creds, name="Организатор"), "ORGANIZER")
    client.post("/api/login", json=creds).raise_for_status()
    base = {"name": "Зал", "windows": [[540, 600]]}
    assert client.post(url, json=base | {"capacity": 0}).status_code == 422
    for name, extra in [
        ("venues", {"capacity": 20}),
        ("resources", {}),
        ("speakers", {"specialty": "ИТ"}),
        (
            "events",
            {
                "description": "Тест",
                "category": "ИТ",
                "kind": "Доклад",
                "duration": 30,
                "audience": 5,
                "equipment": 1,
                "speaker_id": 1,
                "status": "ACTIVE",
            },
        ),
    ]:
        url = "/api/admin/" + name
        assert client.post(url, json=base | extra).status_code == 201
        client.put(url + "/1", json=base | extra | {"name": "Новое"}).raise_for_status()
        assert client.get(url).json()[0]["name"] == "Новое"
    assert client.delete("/api/admin/speakers/1").status_code == 409
    for name in ["events", "speakers", "resources", "venues"]:
        client.delete("/api/admin/" + name + "/1").raise_for_status()
