"""Password hashing, sign-in tokens and rate limits."""

import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone
from typing import Deque, Dict, Optional, Tuple

from sqlalchemy.engine import Connection

from . import config, db

SALT_BYTES = 16
HASH_BYTES = 32
# The same PBKDF2-SHA256 settings as the desktop app, so the hashes match.
# Tests lower this to keep them fast.
HASH_ITERATIONS = 600_000


def new_salt() -> bytes:
    return secrets.token_bytes(SALT_BYTES)


def derive_hash(password: str, salt: bytes) -> bytes:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, HASH_ITERATIONS,
                               HASH_BYTES)


def password_matches(password: str, salt_hex: str, hash_hex: str) -> bool:
    try:
        salt = bytes.fromhex(salt_hex)
        expected = bytes.fromhex(hash_hex)
    except ValueError:
        return False
    if len(salt) != SALT_BYTES or len(expected) != HASH_BYTES:
        return False
    # compare_digest takes the same time however much matches.
    return hmac.compare_digest(expected, derive_hash(password, salt))


def waste_hash_time(password: str) -> None:
    """Hashes for nothing, so an unknown email takes as long to refuse as a wrong
    password and the response time doesn't reveal which emails have accounts."""
    derive_hash(password, b"\0" * SALT_BYTES)


# ---- Time ----

def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def iso(moment: datetime) -> str:
    """UTC time with milliseconds, the format the desktop app saved."""
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + \
        f"{moment.microsecond // 1000:03d}Z"


def parse_iso(value: Optional[str]) -> Optional[datetime]:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


# ---- Sign-in tokens ----

def token_hash(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def start_session(conn: Connection, account: str) -> str:
    """Creates a sign-in token for `account`. The token itself is only ever sent to the
    app; the database keeps its hash."""
    db.run(conn, "DELETE FROM sessions WHERE expires_at < :now", now=iso(now_utc()))
    token = secrets.token_urlsafe(32)
    db.run(conn, "INSERT INTO sessions (token_hash, account_id, expires_at)"
                 " VALUES (:hash, :account, :expires)",
           hash=token_hash(token), account=account,
           expires=iso(now_utc() + timedelta(hours=config.SESSION_HOURS)))
    return token


def account_for_token(conn: Connection, token: str) -> Optional[str]:
    row = db.one(conn, "SELECT account_id, expires_at FROM sessions WHERE token_hash = :hash",
                 hash=token_hash(token))
    if row is None:
        return None
    expires = parse_iso(row.expires_at)
    if expires is None or expires <= now_utc():
        return None
    return row.account_id


def end_session(conn: Connection, token: str) -> None:
    db.run(conn, "DELETE FROM sessions WHERE token_hash = :hash", hash=token_hash(token))


def end_all_sessions(conn: Connection, account: str) -> None:
    """Signs the account out everywhere, after its password changes."""
    db.run(conn, "DELETE FROM sessions WHERE account_id = :account", account=account)


# ---- Rate limits ----

class RateLimiter:
    """Allows at most `limit` events per key in a sliding window of `seconds`.

    Kept in memory, which is enough for the single server instance on Render's free
    plan. Several instances would need a shared store such as Redis instead.
    """

    def __init__(self, limit: int, seconds: int):
        self.limit = limit
        self.seconds = seconds
        self._events: Dict[str, Deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str) -> bool:
        now = time.monotonic()
        with self._lock:
            events = self._events[key]
            while events and events[0] <= now - self.seconds:
                events.popleft()
            if len(events) >= self.limit:
                return False
            events.append(now)
            return True

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


# Password checks: guesses at one account, and guesses from one address.
PASSWORD_PER_EMAIL = RateLimiter(10, 15 * 60)
PASSWORD_PER_IP = RateLimiter(50, 15 * 60)
# Creating accounts and asking for emailed codes.
SIGNUPS_PER_IP = RateLimiter(10, 60 * 60)
CODES_PER_IP = RateLimiter(20, 60 * 60)
# Entering codes. Each code also allows only 5 wrong tries.
CODE_CHECKS_PER_IP = RateLimiter(30, 15 * 60)

ALL_LIMITERS: Tuple[RateLimiter, ...] = (PASSWORD_PER_EMAIL, PASSWORD_PER_IP, SIGNUPS_PER_IP,
                                         CODES_PER_IP, CODE_CHECKS_PER_IP)
