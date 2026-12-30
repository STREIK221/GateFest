"""Integration suite runs explicitly in an assembled distribution."""

from sqlalchemy import select

from . import db, main
from .booking import book
from .scheduling import generate
from .test_planner import problem


def test_agent(client):
    from .demo import load

    with db.write(main.engine) as c:
        load(c)
        load(c)
        for t in (db.users, db.venues, db.speakers, db.resources, db.events):
            assert c.scalar(select(t.c.id))
    result = generate(main.engine, True)
    assert not result["best"]["violations"]
    assert result["best"]["assignments"]


def test_audit():
    from .conflicts import audit, explain

    p = problem()
    a = {"event_id": 1, "start": 0, "end": 30, "venue_id": 1, "resource_id": 1}
    b = dict(a, event_id=2, start=30, end=60)
    assert not audit(p, [a, b])

    def codes(*plan):
        return {x["code"] for x in audit(p, plan)}

    assert "duplicate" in codes(a, a)
    assert "duration" in codes(dict(a, end=31))
    assert "equipment" in codes(dict(a, resource_id=None))
    assert "calendar" in codes(dict(b, start=31, end=61))
    p["booked"] = {1: [7], 2: [7]}
    assert {"resource", "venue", "speaker", "visitor"} <= codes(a, dict(a, event_id=2))
    p["venues"][1]["capacity"] = 1
    assert "capacity" in codes(a)
    for key, code in [
        ("resources", "resource_window"),
        ("speakers", "speaker_window"),
        ("venues", "venue_window"),
    ]:
        p[key][1] = {"windows": [[30, 60]], "capacity": 50}
        assert code in codes(a)
    p["events"][0]["windows"] = [[30, 60]]
    assert "event_window" in codes(a)
    assert explain(p, [b], [1])[0]["event_id"] == 1


def test_move(client):
    creds = {"email": "org@example.test", "password": "only-for-test"}
    main.create_user(main.Signup(name="Организатор", **creds), "ORGANIZER")
    client.post("/api/login", json=creds).raise_for_status()
    client.put(
        "/api/admin/festival",
        json={
            "name": "Тест",
            "first_day": "2027-01-01",
            "last_day": "2027-01-01",
            "opens": 0,
            "closes": 120,
        },
    ).raise_for_status()
    with db.write(main.engine) as c:
        base = {"name": "Тест", "windows": [[0, 120]]}
        for i in [1, 2]:
            c.execute(db.venues.insert().values(**base, capacity=i))
            c.execute(
                db.speakers.insert().values(
                    name="ИТ", specialty="ИТ", windows=[[0, 90]]
                )
            )
            c.execute(
                db.events.insert().values(
                    **base,
                    kind="Доклад",
                    category="ИТ",
                    description="",
                    audience=1,
                    speaker_id=i,
                    duration=30,
                    equipment=0,
                    status="ACTIVE",
                )
            )
    for key, room, start in [(1, 2, 0), (2, 1, 30)]:
        client.put(
            f"/api/admin/slots/{key}", json={"venue_id": room, "start": start}
        ).raise_for_status()
    for i in range(2):
        uid = main.create_user(
            main.Signup(
                name="Гость", email=f"v{i}@example.test", password="only-for-test"
            )
        )
        user = {"id": uid, "role": "VISITOR"}
        book(main.engine, user, 1)
    book(main.engine, user, 2)
    url = "/api/admin/slots/1"
    for room, start in [(1, 0), (2, 30), (2, 90)]:
        assert (
            client.put(url, json={"venue_id": room, "start": start}).status_code == 409
        )
        assert client.get("/api/program").json()[0]["start"] == 0
    client.put(url, json={"venue_id": 2, "start": 60}).raise_for_status()
    row = client.get("/api/program").json()[1]
    assert row["version"] == 2 and row["free"] == 0
    assert (
        client.put(
            "/api/admin/speakers/1",
            json={"name": "Тест", "specialty": "ИТ", "windows": [[0, 60]]},
        ).status_code
        == 409
    )
    assert client.get("/api/admin/speakers").json()[0]["windows"] == [[0, 90]]
    client.post("/api/admin/events/1/cancel").raise_for_status()
    assert client.get("/api/admin/overview").json()["booked"] == 1


pytest_plugins = ["backend.test_main"]
