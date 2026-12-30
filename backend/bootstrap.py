"""Local administrative provisioning. Never print the password."""

import os
import secrets
from pathlib import Path

from sqlalchemy import select

from .main import Signup, create_user, engine, users


def provision(path):
    with engine.connect() as c:
        if c.scalar(select(users.c.id).where(users.c.role == "ORGANIZER")):
            return False
    secret = secrets.token_urlsafe(20)
    email = "organizer@gatefest.test"
    with open(path, "x", opener=lambda name, flags: os.open(name, flags, 0o600)) as f:
        f.write(email + "\n" + secret + "\n")
    create_user(Signup(name="Организатор", email=email, password=secret), "ORGANIZER")
    return True


if __name__ == "__main__":
    provision(Path(".organizer"))
