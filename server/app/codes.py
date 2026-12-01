"""Emailed codes: sign-up verification, password reset and two-step sign-in.

Codes are 6 digits, stored only as a salted SHA-256 hash, expire after 15 minutes and
are cancelled after 5 wrong tries, as in the desktop app.
"""

import hashlib
import hmac
import secrets
from datetime import timedelta
from typing import Callable, Optional, Tuple

from sqlalchemy.engine import Connection

from . import accounts, db, emails, rules, security
from .results import (CODE_EXPIRED, CODE_NOT_SENT, EMAIL_NOT_VERIFIED, INVALID_CODE,
                      INVALID_EMAIL, SHORT_PASSWORD, STORAGE_ERROR, SUCCESS)

CODE_LIFETIME_MINUTES = 15
MAX_CODE_ATTEMPTS = 5
VERIFY = "verify"
RESET = "reset"
SIGN_IN = "signin"


def code_hash(code: str, salt: bytes) -> bytes:
    return hashlib.sha256(salt + code.encode("utf-8")).digest()


def account_by_email(conn: Connection, email: Optional[str]):
    return db.one(conn, "SELECT id, email_verified FROM accounts WHERE email = :email",
                  email=rules.normalized_email(email))


def issue_code(email: Optional[str], purpose: str) -> str:
    """Stores a new code for `purpose`, replacing any earlier one, then emails it.
    The code is removed again if the email can't be sent.
      verify: for unverified accounts; an already verified one needs nothing (Success).
      reset, signin: for verified accounts; an unverified one gives EmailNotVerified."""
    code = f"{secrets.randbelow(1_000_000):06d}"
    salt = security.new_salt()
    found = {}

    def work(conn: Connection):
        row = account_by_email(conn, email)
        if row is None:
            return INVALID_EMAIL, None
        found["account"] = row.id
        if purpose == VERIFY and row.email_verified:
            found["nothing_to_do"] = True
            return SUCCESS, None
        if purpose != VERIFY and not row.email_verified:
            return EMAIL_NOT_VERIFIED, None
        expires = security.iso(security.now_utc() + timedelta(minutes=CODE_LIFETIME_MINUTES))
        db.run(conn, "DELETE FROM email_codes WHERE account_id = :account AND purpose = :purpose",
               account=row.id, purpose=purpose)
        db.run(conn, "INSERT INTO email_codes (account_id, purpose, salt, hash, expires_at,"
                     " attempts) VALUES (:account, :purpose, :salt, :hash, :expires, 0)",
               account=row.id, purpose=purpose, salt=salt.hex(),
               hash=code_hash(code, salt).hex(), expires=expires)
        return SUCCESS, None

    stored, _ = db.in_transaction(work)
    if stored != SUCCESS or found.get("nothing_to_do"):
        return stored
    if emails.send(rules.normalized_email(email), code, purpose):
        return SUCCESS

    def forget(conn: Connection):
        db.run(conn, "DELETE FROM email_codes WHERE account_id = :account AND purpose = :purpose",
               account=found["account"], purpose=purpose)
        return SUCCESS, None

    db.in_transaction(forget)
    return CODE_NOT_SENT


def check_code(conn: Connection, account: str, purpose: str, code: Optional[str]) -> str:
    """On success the code is used up; a wrong code counts an attempt, and the last
    allowed attempt cancels the code."""
    row = db.one(conn, "SELECT salt, hash, expires_at, attempts FROM email_codes"
                       " WHERE account_id = :account AND purpose = :purpose",
                 account=account, purpose=purpose)
    if row is None:
        return INVALID_CODE
    expires = security.parse_iso(row.expires_at)
    if expires is None or security.now_utc() > expires:
        return CODE_EXPIRED
    try:
        salt = bytes.fromhex(row.salt)
        expected = bytes.fromhex(row.hash)
    except ValueError:
        return STORAGE_ERROR
    entered = (code or "").strip()[:32]
    if not hmac.compare_digest(expected, code_hash(entered, salt)):
        if row.attempts + 1 >= MAX_CODE_ATTEMPTS:
            db.run(conn, "DELETE FROM email_codes WHERE account_id = :account"
                         " AND purpose = :purpose", account=account, purpose=purpose)
        else:
            db.run(conn, "UPDATE email_codes SET attempts = attempts + 1"
                         " WHERE account_id = :account AND purpose = :purpose",
                   account=account, purpose=purpose)
        return INVALID_CODE
    db.run(conn, "DELETE FROM email_codes WHERE account_id = :account AND purpose = :purpose",
           account=account, purpose=purpose)
    return SUCCESS


def use_code(email: Optional[str], purpose: str, code: Optional[str],
             on_success: Callable[[Connection, str], Tuple[str, object]]) -> Tuple[str, object]:
    """Runs `on_success` in the same transaction as a successful code check. A wrong
    code's attempt count must be saved even though the check failed, so it commits."""
    checked = {"result": STORAGE_ERROR, "payload": None}

    def work(conn: Connection):
        row = account_by_email(conn, email)
        if row is None:
            checked["result"] = INVALID_EMAIL
            return SUCCESS, None
        checked["result"] = check_code(conn, row.id, purpose, code)
        if checked["result"] != SUCCESS:
            return SUCCESS, None  # Keep the attempt count.
        result, payload = on_success(conn, row.id)
        checked["payload"] = payload
        return result, payload

    result, _ = db.in_transaction(work)
    if result != SUCCESS:
        return result, None
    return checked["result"], checked["payload"]


def send_verification_code(email: Optional[str]) -> str:
    return issue_code(email, VERIFY)


def verify_email(email: Optional[str], code: Optional[str]) -> str:
    def mark_verified(conn: Connection, account: str):
        db.run(conn, "UPDATE accounts SET email_verified = :yes WHERE id = :id",
               yes=True, id=account)
        return SUCCESS, None

    return use_code(email, VERIFY, code, mark_verified)[0]


def cancel_sign_up(email: Optional[str]) -> None:
    def work(conn: Connection):
        db.run(conn, "DELETE FROM accounts WHERE email = :email AND email_verified = :no",
               email=rules.normalized_email(email), no=False)
        return SUCCESS, None

    db.in_transaction(work)


def send_password_reset_code(email: Optional[str]) -> str:
    return issue_code(email, RESET)


def reset_password(email: Optional[str], code: Optional[str],
                   new_password: Optional[str]) -> str:
    if not accounts.password_ok_length(new_password):
        return SHORT_PASSWORD
    salt = security.new_salt()
    hashed = security.derive_hash(new_password, salt)

    def save(conn: Connection, account: str):
        db.run(conn, "UPDATE accounts SET salt = :salt, hash = :hash WHERE id = :id",
               salt=salt.hex(), hash=hashed.hex(), id=account)
        # Anyone signed in with the old password is signed out.
        security.end_all_sessions(conn, account)
        return SUCCESS, None

    return use_code(email, RESET, code, save)[0]


def send_sign_in_code(email: Optional[str], password: Optional[str]) -> str:
    """The password is checked first, so the email alone can't be used to send codes."""
    result, _ = accounts.check_password(email, password)
    return issue_code(email, SIGN_IN) if result == SUCCESS else result


def finish_sign_in(email: Optional[str], password: Optional[str],
                   code: Optional[str]) -> Tuple[str, Optional[dict]]:
    # The password is checked first so a wrong one doesn't use up a code attempt.
    result, _ = accounts.check_password(email, password)
    if result != SUCCESS:
        return result, None

    def start(conn: Connection, account: str):
        profile = accounts.select_profile(conn, account)
        if profile is None:
            return STORAGE_ERROR, None
        return SUCCESS, {"token": security.start_session(conn, account), "profile": profile}

    return use_code(email, SIGN_IN, code, start)
