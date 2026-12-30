import hashlib
import os
import secrets
import time
from datetime import date
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.exc import IntegrityError, OperationalError

from .booking import book, cancel_event, program
from .db import (
    engine,
    events,
    festival,
    registrations,
    resources,
    sessions,
    slots,
    speakers,
    users,
    venues,
    write,
)
from .scheduling import generate, move, plain, snapshot, verify

app = FastAPI()
hasher = PasswordHasher()
dummy = hasher.hash(secrets.token_hex())
attempts = {}
lock = Lock()


@app.middleware("http")
async def guard(request: Request, call_next):
    if (
        request.method not in ("GET", "HEAD")
        and request.headers.get("x-gatefest") != "1"
    ):
        return JSONResponse({"detail": "Отсутствует защитный заголовок"}, 403)
    return await call_next(request)


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    return JSONResponse({"detail": "Проверьте поля формы"}, 422)


@app.exception_handler(IntegrityError)
async def duplicate(request, exc):
    return JSONResponse({"detail": "Дубликат или зависимая запись"}, 409)


@app.exception_handler(OperationalError)
async def busy(request, exc):
    if "locked" not in str(exc.orig):
        raise exc
    return JSONResponse({"detail": "База занята, повторите запрос"}, 503)


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=10, max_length=128)

    @field_validator("email", mode="before")
    @classmethod
    def normalize(cls, v):
        return v.strip().casefold() if isinstance(v, str) else v


class Signup(Credentials):
    name: str = Field(min_length=1, max_length=80, pattern=r"\S")


def create_user(data, role="VISITOR"):
    digest = hasher.hash(data.password)
    with write(engine) as c:
        return c.execute(
            users.insert().values(
                name=data.name.strip(),
                email=data.email,
                password_hash=digest,
                role=role,
            )
        ).inserted_primary_key[0]


@app.post("/api/register", status_code=201)
def register(data: Signup):
    return {"id": create_user(data)}


def digest(token):
    return hashlib.sha256(token.encode()).hexdigest()


@app.post("/api/login")
def login(data: Credentials, request: Request, response: Response):
    ip = request.client.host
    now = int(time.time())
    with lock:
        recent = [t for t in attempts.get(ip, []) if now - t < 60]
        if len(recent) >= 10:
            raise HTTPException(429, "Повторите через минуту")
        attempts[ip] = recent + [now]
    with engine.connect() as c:
        row = c.execute(select(users).where(users.c.email == data.email)).first()
    try:
        hasher.verify(row.password_hash if row else dummy, data.password)
    except VerifyMismatchError:
        raise HTTPException(401, "Неверная почта или пароль")
    if not row:
        raise HTTPException(401, "Неверная почта или пароль")
    token = secrets.token_urlsafe(32)
    with write(engine) as c:
        c.execute(sessions.delete().where(sessions.c.expires <= now))
        c.execute(
            sessions.insert().values(
                user_id=row.id, digest=digest(token), expires=now + 28800
            )
        )
    response.set_cookie(
        "sid",
        token,
        httponly=True,
        samesite="strict",
        secure=os.getenv("COOKIE_SECURE") == "1",
        max_age=28800,
    )
    return {"role": row.role}


@app.get("/api/me")
def current(request: Request):
    with engine.connect() as c:
        user = (
            c.execute(
                select(users.c.id, users.c.name, users.c.role)
                .join(sessions)
                .where(
                    sessions.c.digest == digest(request.cookies.get("sid", "")),
                    sessions.c.expires > time.time(),
                )
            )
            .mappings()
            .first()
        )
    if not user:
        raise HTTPException(401, "Войдите в систему")
    return dict(user)


def organizer(user: Annotated[dict, Depends(current)]):
    if user["role"] != "ORGANIZER":
        raise HTTPException(403, "Только для организатора")
    return user


@app.post("/api/logout")
def logout(
    request: Request, response: Response, user: Annotated[dict, Depends(current)]
):
    with write(engine) as c:
        c.execute(
            sessions.delete().where(sessions.c.digest == digest(request.cookies["sid"]))
        )
    response.delete_cookie("sid")
    return {"ok": True}


@app.get("/api/health")
def health():
    with engine.connect() as c:
        c.execute(select(users.c.id).limit(1))
    return {"ok": True}


class Item(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)
    name: str = Field(min_length=1, max_length=120)
    windows: list[list[int]] = Field(min_length=1, max_length=64)

    @field_validator("windows")
    @classmethod
    def valid(cls, v):
        last = 0
        for pair in v:
            if len(pair) != 2 or not last <= pair[0] < pair[1] <= 525600:
                raise ValueError("Некорректное окно")
            last = pair[1]
        return v


class Venue(Item):
    capacity: int = Field(gt=0, le=100000)


class Speaker(Item):
    specialty: str = Field(min_length=1, max_length=120)


class Event(Item):
    description: str = Field(max_length=4000)
    category: str = Field(min_length=1, max_length=80)
    kind: Literal["Доклад", "Демонстрация", "Практикум", "Соревнование"]
    duration: int = Field(gt=0, le=1440)
    audience: int = Field(gt=0, le=100000)
    equipment: int = Field(ge=0, le=1)
    speaker_id: int = Field(gt=0)
    status: Literal["DRAFT", "ACTIVE"]


def crud(table, schema, link):
    path = "/api/admin/" + table.name
    auth = [Depends(organizer)]

    @app.get(path, dependencies=auth)
    def listing():
        with engine.connect() as c:
            return [
                dict(row)
                for row in c.execute(select(table).order_by(table.c.id)).mappings()
            ]

    @app.post(path, dependencies=auth, status_code=201)
    def create(data: schema):
        with write(engine) as c:
            return {
                "id": c.execute(
                    table.insert().values(**data.model_dump())
                ).inserted_primary_key[0]
            }

    @app.put(path + "/{key}", dependencies=auth)
    def change(key: int, data: schema):
        with write(engine) as c:
            linked = c.scalar(
                select(slots.c.id).join(events).where(link == key).limit(1)
            )
            if (
                table is events
                and c.scalar(select(events.c.status).where(events.c.id == key))
                == "CANCELLED"
            ):
                raise HTTPException(409, "Отменённое событие нельзя открыть повторно")
            if not c.execute(
                table.update().where(table.c.id == key).values(**data.model_dump())
            ).rowcount:
                raise HTTPException(404, "Запись не найдена")
            if linked:
                p, old = snapshot(c)
                verify(p, [plain(x) for x in old])
            return {"id": key}

    @app.delete(path + "/{key}", dependencies=auth)
    def remove(key: int):
        with write(engine) as c:
            if not c.execute(table.delete().where(table.c.id == key)).rowcount:
                raise HTTPException(404, "Запись не найдена")
            return {"id": key}


crud(venues, Venue, slots.c.venue_id)
crud(speakers, Speaker, events.c.speaker_id)
crud(resources, Item, slots.c.resource_id)
crud(events, Event, slots.c.event_id)

User = Annotated[dict, Depends(current)]


@app.get("/api/program")
def public_program():
    with engine.connect() as c:
        return program(c)


@app.get("/api/mine")
def mine(user: User):
    with engine.connect() as c:
        return program(c, user["id"])


@app.post("/api/book/{key}")
def register_event(key: int, user: User):
    return book(engine, user, key)


@app.delete("/api/book/{key}")
def withdraw(key: int, user: User):
    return book(engine, user, key, True)


@app.post("/api/admin/events/{key}/cancel", dependencies=[Depends(organizer)])
def cancel(key: int):
    with write(engine) as c:
        cancel_event(c, key)
    return {"status": "CANCELLED"}


class Move(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    start: int = Field(ge=0)
    venue_id: int = Field(gt=0)
    resource_id: int | None = None


@app.post("/api/admin/generate", dependencies=[Depends(organizer)])
def build(publish: bool = False):
    return generate(engine, publish)


@app.put("/api/admin/slots/{key}", dependencies=[Depends(organizer)])
def reschedule(key: int, data: Move):
    with write(engine) as c:
        move(c, key, data.model_dump())
    return {"id": key}


class Festival(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    first_day: date
    last_day: date
    opens: int = Field(ge=0, lt=1440)
    closes: int = Field(gt=0, le=1440)


@app.get("/api/festival")
def settings():
    with engine.connect() as c:
        return dict(c.execute(select(festival)).mappings().first() or {})


@app.put("/api/admin/festival", dependencies=[Depends(organizer)])
def configure(data: Festival):
    if (
        data.opens >= data.closes
        or not 0 <= (data.last_day - data.first_day).days < 365
    ):
        raise HTTPException(422, "Проверьте часы работы и даты (до 365 дней)")
    values = data.model_dump(mode="json")
    with write(engine) as c:
        old = c.scalar(select(festival.c.first_day))
        if (
            old
            and old != values["first_day"]
            and any(
                c.scalar(select(t.c.id).limit(1))
                for t in (events, speakers, resources, venues)
            )
        ):
            raise HTTPException(
                409,
                "Начальная дата определяет все окна доступности. Измените её до заполнения справочников.",
            )
        c.execute(
            insert(festival)
            .values(id=1, timezone="Europe/Moscow", **values)
            .on_conflict_do_update(index_elements=["id"], set_=values)
        )
        if c.scalar(select(slots.c.id).limit(1)):
            p, existing = snapshot(c)
            verify(p, [plain(x) for x in existing])
    return values


@app.get("/api/admin/overview", dependencies=[Depends(organizer)])
def overview():
    with engine.connect() as c:
        c.exec_driver_sql("BEGIN")
        published = program(c)
        active = list(c.scalars(select(events.c.id).where(events.c.status == "ACTIVE")))
        people = [
            dict(x)
            for x in c.execute(
                select(
                    users.c.name,
                    events.c.name.label("event"),
                    registrations.c.created,
                    registrations.c.event_id,
                )
                .select_from(registrations.join(users).join(events))
                .where(registrations.c.status == "BOOKED")
                .order_by(registrations.c.created.desc())
            ).mappings()
        ]
        missing = len(active) - len(published)
        return {
            "events": len(active),
            "venues": len(list(c.scalars(select(venues.c.id)))),
            "booked": len(people),
            "free": sum(x["free"] for x in published),
            "missing": missing,
            "people": people,
            "slots": [dict(s) for s in c.execute(select(slots)).mappings()],
            "state": "Нет активных событий"
            if not active
            else "Не опубликовано"
            if not published
            else "Частичное расписание"
            if missing
            else "Полное расписание",
        }


dist = Path(__file__).resolve().parents[1] / "frontend" / "dist"
if dist.is_dir():
    app.mount("/", StaticFiles(directory=dist, html=True))
