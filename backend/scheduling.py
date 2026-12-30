from importlib import import_module

from fastapi import HTTPException
from sqlalchemy import select

from .db import (
    events,
    festival,
    registrations,
    resources,
    slots,
    speakers,
    venues,
    write,
)
from .planner import compare


def snapshot(c):
    def rows(table):
        return [
            dict(x) for x in c.execute(select(table).order_by(table.c.id)).mappings()
        ]

    f = rows(festival)
    if not f:
        raise HTTPException(409, "Сначала настройте фестиваль")
    p = {
        "festival": f[0],
        "events": [e for e in rows(events) if e["status"] == "ACTIVE"],
        "booked": {},
    }
    for t in (venues, speakers, resources):
        p[t.name] = {x["id"]: x for x in rows(t)}
    for row in rows(registrations):
        if row["status"] == "BOOKED":
            p["booked"].setdefault(row["event_id"], []).append(row["user_id"])
    return p, rows(slots)


def verify(p, plan):
    try:
        agent = import_module("backend.conflicts")
    except ModuleNotFoundError as e:
        raise HTTPException(503, "Требуется установка модуля OpenCode B") from e
    errors = agent.audit(p, plan)
    if errors != []:
        raise HTTPException(409, errors)
    if set(p["booked"]) - {x["event_id"] for x in plan}:
        raise HTTPException(409, "Нельзя снять событие с активными записями")


def plain(slot):
    return {k: v for k, v in slot.items() if k not in ("id", "version")}


def save(c, old, plan):
    previous = {x["event_id"]: x for x in old}
    c.execute(slots.delete())
    for row in plan:
        before = previous.get(row["event_id"])
        version = 1 if before is None else before["version"] + int(plain(before) != row)
        c.execute(slots.insert().values(**row, version=version))


def generate(engine, publish):
    with engine.connect() as c:
        c.exec_driver_sql("BEGIN")
        p, old = snapshot(c)
    result = compare(p)
    try:
        agent = import_module("backend.conflicts")
    except ModuleNotFoundError as e:
        if e.name != "backend.conflicts":
            raise
        agent = None
    if agent:
        for run in result["runs"]:
            run["violations"] = agent.audit(p, run["assignments"])
        best = result["best"]
        best["reasons"] = agent.explain(p, best["assignments"], best["unplaced_events"])
    if publish:
        verify(p, result["best"]["assignments"])
        with write(engine) as c:
            if snapshot(c) != (p, old):
                raise HTTPException(409, "Данные изменились, повторите расчёт")
            save(c, old, result["best"]["assignments"])
    result["published"] = publish
    return result


def move(c, key, change):
    p, old = snapshot(c)
    event = next((x for x in p["events"] if x["id"] == key), None)
    if not event:
        raise HTTPException(404, "Нет активного события")
    plan = [plain(x) for x in old if x["event_id"] != key]
    plan.append(dict(change, event_id=key, end=change["start"] + event["duration"]))
    verify(p, plan)
    save(c, old, plan)
