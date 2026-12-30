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


def test_booking(client):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier

    from fastapi import HTTPException

    from .booking import book, cancel_event

    base = {"name": "Тест", "windows": [[0, 120]]}
    people = []
    for i in range(2):
        creds = {"email": f"v{i}@example.org", "password": "only-for-test"}
        people.append(
            {
                "role": "VISITOR",
                "id": main.create_user(main.Signup(name="Тест", **creds)),
            }
        )
    with db.write(main.engine) as c:
        for i in (1, 2):
            c.execute(db.venues.insert().values(**base, capacity=1))
            c.execute(db.speakers.insert().values(**base, specialty="ИТ"))
            c.execute(
                db.events.insert().values(
                    **base,
                    speaker_id=i,
                    description="",
                    kind="Доклад",
                    category="ИТ",
                    audience=1,
                    equipment=0,
                    duration=30,
                    status="ACTIVE",
                )
            )
            c.execute(
                db.slots.insert().values(
                    event_id=i, venue_id=i, start=0, end=30, version=1
                )
            )
    barrier = Barrier(2)

    def race(person):
        barrier.wait()
        try:
            return book(main.engine, person, 1)["status"]
        except HTTPException as e:
            return e.detail

    with ThreadPoolExecutor(2) as pool:
        result = list(pool.map(race, people))
    assert sorted(result) == ["BOOKED", "Свободных мест нет"]
    creds["email"] = f"v{result.index('BOOKED')}@example.org"
    client.post("/api/login", json=creds).raise_for_status()
    assert client.get("/api/program").json()[0]["free"] == 0
    assert client.post("/api/book/1").json()["detail"] == "Вы уже записаны"
    assert client.post("/api/book/2").status_code == 409
    client.delete("/api/book/1").raise_for_status()
    client.post("/api/book/1").raise_for_status()
    client.post("/api/logout").raise_for_status()
    client.post("/api/login", json=creds).raise_for_status()
    assert client.get("/api/mine").json()[0]["id"] == 1
    with db.write(main.engine) as c:
        cancel_event(c, 1)
    assert client.get("/api/mine").json()[0]["status"] == "CANCELLED"
    assert len(client.get("/api/program").json()) == 1
    assert client.post("/api/book/1").status_code == 409


def test_preview(client, monkeypatch):
    import sys

    from fastapi import HTTPException

    from .scheduling import generate

    with db.write(main.engine) as c:
        c.execute(
            db.festival.insert().values(
                id=1,
                name="Тест",
                first_day="2027-01-01",
                last_day="2027-01-01",
                opens=540,
                closes=900,
                timezone="Europe/Moscow",
            )
        )
    assert not generate(main.engine, False)["published"]
    monkeypatch.setitem(sys.modules, "backend.conflicts", None)
    with pytest.raises(HTTPException) as error:
        generate(main.engine, True)
    assert error.value.status_code == 503


def test_dashboard(client, tmp_path, monkeypatch):
    from . import bootstrap

    monkeypatch.setattr(bootstrap, "engine", main.engine)
    path = tmp_path / "admin"
    assert bootstrap.provision(path)
    assert not bootstrap.provision(path)
    assert path.stat().st_mode & 0o077 == 0
    email, password = path.read_text().splitlines()
    assert client.get("/api/admin/overview").status_code == 401
    client.post(
        "/api/login", json={"email": email, "password": password}
    ).raise_for_status()
    f = {
        "name": "GateFest",
        "first_day": "2027-03-01",
        "last_day": "2027-03-02",
        "opens": 540,
        "closes": 1200,
    }
    assert (
        client.put("/api/admin/festival", json=f | {"opens": 1300}).status_code == 422
    )
    client.put("/api/admin/festival", json=f).raise_for_status()
    assert client.get("/api/festival").json()["timezone"] == "Europe/Moscow"
    client.post(
        "/api/admin/venues",
        json={"name": "Зал", "capacity": 30, "windows": [[540, 720]]},
    ).raise_for_status()
    assert client.get("/api/admin/overview").json()["venues"] == 1
    assert (
        client.put(
            "/api/admin/festival", json=f | {"first_day": "2027-02-28"}
        ).status_code
        == 409
    )
