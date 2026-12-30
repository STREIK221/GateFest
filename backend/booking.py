import time

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.dialects.sqlite import insert

from .db import events, slots, speakers, venues, write
from .db import registrations as reg


def program(c, visitor=None):
    count = (
        select(func.count())
        .where(reg.c.event_id == events.c.id, reg.c.status == "BOOKED")
        .correlate(events)
        .scalar_subquery()
    )
    query = select(
        events,
        slots.c.start,
        slots.c.end,
        slots.c.version,
        venues.c.name.label("venue"),
        slots.c.venue_id,
        speakers.c.name.label("speaker"),
        (venues.c.capacity - count).label("free"),
    ).select_from(events.join(speakers).outerjoin(slots).outerjoin(venues))
    if visitor is None:
        query = query.where(events.c.status == "ACTIVE", slots.c.id.is_not(None))
    else:
        query = query.join(reg, reg.c.event_id == events.c.id).where(
            reg.c.user_id == visitor, reg.c.status != "WITHDRAWN"
        )
    return [
        dict(row)
        for row in c.execute(query.order_by(slots.c.start, events.c.id)).mappings()
    ]


def book(engine, user, key, cancel=False):
    if user["role"] != "VISITOR":
        raise HTTPException(403, "Только для посетителей")
    uid = user["id"]
    mine = (reg.c.user_id == uid) & (reg.c.status == "BOOKED")
    with write(engine) as c:
        if cancel:
            if not c.execute(
                reg.update()
                .where(mine, reg.c.event_id == key)
                .values(status="WITHDRAWN")
            ).rowcount:
                raise HTTPException(409, "Нет активной записи")
            return {"status": "WITHDRAWN"}
        slot = c.execute(
            select(slots, venues.c.capacity)
            .join(venues)
            .join(events)
            .where(events.c.id == key, events.c.status == "ACTIVE")
        ).first()
        if not slot:
            raise HTTPException(409, "Мероприятие недоступно")
        if c.scalar(select(reg.c.id).where(mine, reg.c.event_id == key)):
            raise HTTPException(409, "Вы уже записаны")
        if (
            c.scalar(
                select(func.count()).where(
                    reg.c.event_id == key, reg.c.status == "BOOKED"
                )
            )
            >= slot.capacity
        ):
            raise HTTPException(409, "Свободных мест нет")
        if c.scalar(
            select(reg.c.id)
            .join(slots, reg.c.event_id == slots.c.event_id)
            .where(mine, slots.c.start < slot.end, slots.c.end > slot.start)
        ):
            raise HTTPException(409, "В это время у вас другое мероприятие")
        values = {"status": "BOOKED", "created": int(time.time())}
        c.execute(
            insert(reg)
            .values(user_id=uid, event_id=key, **values)
            .on_conflict_do_update(index_elements=["user_id", "event_id"], set_=values)
        )
        return {"status": "BOOKED"}


def cancel_event(c, key):
    if not c.execute(
        events.update()
        .where(events.c.id == key, events.c.status != "CANCELLED")
        .values(status="CANCELLED")
    ).rowcount:
        raise HTTPException(409, "Событие отсутствует или уже отменено")
    c.execute(
        reg.update()
        .where(reg.c.event_id == key, reg.c.status == "BOOKED")
        .values(status="CANCELLED")
    )
    c.execute(slots.delete().where(slots.c.event_id == key))
