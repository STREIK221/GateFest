import os
from sqlalchemy import (
    create_engine,
    event,
    MetaData,
    Table,
    Column,
    Integer,
    String,
    ForeignKey,
    CheckConstraint,
    UniqueConstraint,
    JSON,
)
from contextlib import contextmanager

metadata = MetaData()


def table(name, *args):
    return Table(name, metadata, Column("id", Integer, primary_key=True), *args)


def field(name, t=String, **opts):
    return Column(name, t, nullable=False, **opts)


def ref(name, target, optional=False):
    return Column(name, Integer, ForeignKey(target + ".id"), nullable=optional)


users = table(
    "users",
    field("name"),
    field("email", unique=True),
    field("password_hash"),
    field("role"),
    CheckConstraint("role in ('VISITOR','ORGANIZER')"),
)
sessions = table(
    "sessions",
    ref("user_id", "users"),
    field("digest", unique=True),
    field("expires", Integer),
)
festival = table(
    "festival",
    field("name"),
    field("first_day"),
    field("last_day"),
    field("timezone"),
    field("opens", Integer),
    field("closes", Integer),
    CheckConstraint(
        "id=1 and first_day<=last_day and 0<=opens and opens<closes and closes<=1440"
    ),
)


def entity(name, *cols):
    return table(name, field("name"), field("windows", JSON), *cols)


venues = entity("venues", field("capacity", Integer), CheckConstraint("capacity>0"))
speakers = entity("speakers", field("specialty"))
resources = entity("resources")
events = entity(
    "events",
    field("description"),
    field("kind"),
    field("category"),
    field("duration", Integer),
    field("audience", Integer),
    field("equipment", Integer),
    ref("speaker_id", "speakers"),
    field("status"),
    CheckConstraint(
        "duration>0 and audience>0 and equipment in (0,1) and status in ('DRAFT','ACTIVE','CANCELLED')"
    ),
)
slots = table(
    "slots",
    ref("event_id", "events"),
    ref("venue_id", "venues"),
    ref("resource_id", "resources", True),
    field("start", Integer),
    field("end", Integer),
    field("version", Integer),
    UniqueConstraint("event_id"),
    CheckConstraint("start<end"),
)
registrations = table(
    "registrations",
    ref("user_id", "users"),
    ref("event_id", "events"),
    field("status"),
    field("created", Integer),
    UniqueConstraint("user_id", "event_id"),
    CheckConstraint("status in ('BOOKED','WITHDRAWN','CANCELLED')"),
)


def database(url):
    engine = create_engine(url, connect_args={"timeout": 4})

    @event.listens_for(engine, "connect")
    def setup(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")

    return engine


engine = database(os.getenv("DATABASE_URL", "sqlite:///gatefest.db"))


@contextmanager
def write(db):
    with db.connect() as c:
        with c.begin():
            c.exec_driver_sql("BEGIN IMMEDIATE")
            yield c
