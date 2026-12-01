"""Each test gets a fresh, empty database and a fake email sender, so tests never touch
Neon or send real email.

By default the database is SQLite in memory. Set TEST_DATABASE_URL to a throwaway
Postgres database (CI does) to run the same tests on Postgres. Every table in it is
emptied before each test, so never point it at real data.
"""

import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db, emails, security  # noqa: E402
from app.main import app  # noqa: E402

PASSWORD = "correct-horse"


class Mailbox:
    def __init__(self):
        self.codes = {}  # (email, purpose) -> last code
        self.fail = False

    def send(self, email, code, purpose):
        if self.fail:
            return False
        self.codes[(email, purpose)] = code
        return True

    def code(self, email, purpose="verify"):
        return self.codes[(email.lower(), purpose)]


@pytest.fixture()
def mailbox():
    box = Mailbox()
    emails.set_sender(box.send)
    yield box
    emails.set_sender(None)


@pytest.fixture()
def client(mailbox):
    security.HASH_ITERATIONS = 1000  # Fast tests; production uses 600,000.
    for limiter in security.ALL_LIMITERS:
        limiter.reset()
    db.init(os.environ.get("TEST_DATABASE_URL") or "sqlite:///:memory:")
    with db.engine().begin() as conn:
        for table in ("sessions", "email_codes", "friend_requests", "friendships",
                      "corrections", "refunds", "purchases", "accounts"):
            conn.execute(db.text(f"DELETE FROM {table}"))
    with TestClient(app) as test_client:
        yield test_client
    db._engine.dispose()
    db._engine = None


def sign_up(client, mailbox, email, name="Tester", plan="basic", password=PASSWORD):
    """Creates and verifies an account, then signs in. Returns (token headers, profile)."""
    created = client.post("/accounts", json={"email": email, "password": password,
                                             "displayName": name, "diningPlanId": plan}).json()
    assert created["result"] == "Success", created
    assert client.post("/codes/verify/send", json={"email": email}).json()["result"] == "Success"
    verified = client.post("/codes/verify", json={"email": email,
                                                  "code": mailbox.code(email)}).json()
    assert verified["result"] == "Success"
    signed = client.post("/sessions", json={"email": email, "password": password}).json()
    assert signed["result"] == "Success", signed
    return {"Authorization": "Bearer " + signed["token"]}, signed["profile"]


@pytest.fixture()
def alice(client, mailbox):
    return sign_up(client, mailbox, "alice@scu.edu", "Alice")


@pytest.fixture()
def bob(client, mailbox):
    return sign_up(client, mailbox, "bob@scu.edu", "Bob", plan="apartment")
