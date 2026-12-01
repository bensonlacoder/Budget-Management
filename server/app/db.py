"""Database connection, tables and transactions.

The SQL here runs on both Postgres (Neon, in production) and SQLite (the tests), so it
avoids features only one of them has.
"""

import ssl
from typing import Callable, Optional, Tuple, TypeVar
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Connection, Engine
from sqlalchemy.pool import StaticPool

from .results import SUCCESS

SCHEMA = [
    """CREATE TABLE IF NOT EXISTS accounts (
        id TEXT PRIMARY KEY,
        email TEXT NOT NULL UNIQUE,
        salt TEXT NOT NULL,
        hash TEXT NOT NULL,
        display_name TEXT NOT NULL,
        friend_id TEXT NOT NULL UNIQUE,
        dining_plan TEXT NOT NULL,
        balance_cents BIGINT NOT NULL CHECK (balance_cents >= 0),
        remaining_days INTEGER NOT NULL,
        days_counted_on TEXT NOT NULL,
        days_corrected BOOLEAN NOT NULL DEFAULT FALSE,
        email_verified BOOLEAN NOT NULL DEFAULT FALSE,
        last_updated TEXT,
        reserve_cents BIGINT NOT NULL DEFAULT 0,
        habits TEXT NOT NULL DEFAULT '0,0,0,0,0,0,0',
        alert_over_daily BOOLEAN NOT NULL DEFAULT FALSE,
        alert_run_out BOOLEAN NOT NULL DEFAULT FALSE,
        two_step BOOLEAN NOT NULL DEFAULT FALSE)""",
    """CREATE TABLE IF NOT EXISTS purchases (
        id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        date TEXT NOT NULL,
        location TEXT NOT NULL,
        item TEXT NOT NULL,
        points_cents BIGINT NOT NULL CHECK (points_cents > 0),
        seq BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS refunds (
        id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        purchase_id TEXT REFERENCES purchases(id) ON DELETE CASCADE,
        date TEXT NOT NULL,
        points_cents BIGINT NOT NULL CHECK (points_cents > 0),
        note TEXT NOT NULL,
        seq BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS corrections (
        id TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        date TEXT NOT NULL,
        change_cents BIGINT NOT NULL,
        seq BIGINT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS friendships (
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        friend_account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        PRIMARY KEY (account_id, friend_account_id))""",
    """CREATE TABLE IF NOT EXISTS friend_requests (
        sender_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        recipient_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        PRIMARY KEY (sender_id, recipient_id))""",
    """CREATE TABLE IF NOT EXISTS email_codes (
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        purpose TEXT NOT NULL,
        salt TEXT NOT NULL,
        hash TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        attempts INTEGER NOT NULL DEFAULT 0,
        PRIMARY KEY (account_id, purpose))""",
    # Only a SHA-256 hash of each sign-in token is stored, so a leaked copy of this
    # table can't be used to sign in.
    """CREATE TABLE IF NOT EXISTS sessions (
        token_hash TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        expires_at TEXT NOT NULL)""",
    "CREATE INDEX IF NOT EXISTS purchases_by_account ON purchases(account_id)",
    "CREATE INDEX IF NOT EXISTS refunds_by_account ON refunds(account_id)",
    "CREATE INDEX IF NOT EXISTS refunds_by_purchase ON refunds(purchase_id)",
    "CREATE INDEX IF NOT EXISTS corrections_by_account ON corrections(account_id)",
    "CREATE INDEX IF NOT EXISTS requests_by_recipient ON friend_requests(recipient_id)",
    "CREATE INDEX IF NOT EXISTS sessions_by_account ON sessions(account_id)",
]

_engine: Optional[Engine] = None


def _postgres_url(url: str) -> Tuple[str, dict]:
    """Turns a Neon-style URL into one for the pg8000 driver, which takes TLS settings
    as an ssl_context instead of URL options."""
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query))
    sslmode = query.pop("sslmode", "require")
    query.pop("channel_binding", None)
    connect_args = {}
    if sslmode != "disable":
        # Verifies the server's certificate and host name.
        connect_args["ssl_context"] = ssl.create_default_context()
    driver_url = urlunsplit(("postgresql+pg8000", parts.netloc, parts.path, urlencode(query), ""))
    return driver_url, connect_args


def make_engine(url: str) -> Engine:
    if not url:
        raise RuntimeError("DATABASE_URL is not set. Put it in server/.env or the environment.")
    if url.startswith("sqlite"):
        in_memory = ":memory:" in url or url in ("sqlite://", "sqlite:///")
        engine = create_engine(
            url,
            connect_args={"check_same_thread": False},
            poolclass=StaticPool if in_memory else None,
        )

        @event.listens_for(engine, "connect")
        def _foreign_keys(dbapi_connection, _record):
            dbapi_connection.execute("PRAGMA foreign_keys = ON")

        return engine
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    driver_url, connect_args = _postgres_url(url)
    return create_engine(driver_url, connect_args=connect_args, pool_pre_ping=True,
                         pool_size=5, max_overflow=5)


def init(url: str) -> Engine:
    """Connects and creates any missing tables."""
    global _engine
    _engine = make_engine(url)
    with _engine.begin() as conn:
        for statement in SCHEMA:
            conn.execute(text(statement))
    return _engine


def engine() -> Engine:
    if _engine is None:
        raise RuntimeError("db.init() has not been called")
    return _engine


T = TypeVar("T")


def in_transaction(work: Callable[[Connection], Tuple[str, T]]) -> Tuple[str, T]:
    """Runs `work` in one transaction: it commits only when `work` returns Success,
    so a refused change saves nothing. `work` returns (result, payload)."""
    with engine().connect() as conn:
        transaction = conn.begin()
        try:
            result, payload = work(conn)
        except BaseException:
            transaction.rollback()
            raise
        if result == SUCCESS:
            transaction.commit()
        else:
            transaction.rollback()
        return result, payload


def reading(work: Callable[[Connection], T]) -> T:
    with engine().connect() as conn:
        return work(conn)


def lock_account(conn: Connection, account: str) -> bool:
    """Locks the account's row until the transaction ends, so two requests for the same
    account (two open windows, or a retried request) change its balance one at a time.
    Returns False if the account doesn't exist."""
    changed = conn.execute(
        text("UPDATE accounts SET balance_cents = balance_cents WHERE id = :id"), {"id": account})
    return changed.rowcount == 1


def one(conn: Connection, sql: str, **params):
    """The first row of a query, or None."""
    return conn.execute(text(sql), params).first()


def exists(conn: Connection, sql: str, **params) -> bool:
    return one(conn, sql, **params) is not None


def run(conn: Connection, sql: str, **params) -> int:
    """Runs a change and returns the number of rows it affected."""
    return conn.execute(text(sql), params).rowcount
