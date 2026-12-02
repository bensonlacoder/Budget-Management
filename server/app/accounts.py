"""Accounts: sign-up, sign-in, profile, password and two-step setting.

Each function mirrors the one of the same name in UI/localaccounts.cpp and returns the
same results.
"""

from dataclasses import dataclass
from datetime import date
from typing import Optional, Tuple

from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError

from . import db, rules, security
from .results import (EMAIL_NOT_VERIFIED, EMAIL_TAKEN, INCORRECT_CREDENTIALS,
                      INVALID_DINING_PLAN, INVALID_DISPLAY_NAME, INVALID_EMAIL, CODE_REQUIRED,
                      SHORT_PASSWORD, STORAGE_ERROR, SUCCESS)

PROFILE_COLUMNS = ("id, email, display_name, friend_id, dining_plan, balance_cents,"
                   " remaining_days, days_counted_on, days_corrected, last_updated, two_step")


def profile_json(row) -> dict:
    """The saved profile. The app works out days left from remainingDays and
    daysCountedOn with its own date, as it did before."""
    return {
        "accountId": row.id,
        "email": row.email,
        "displayName": row.display_name,
        "friendId": row.friend_id,
        "diningPlanId": row.dining_plan,
        "balance": rules.from_cents(row.balance_cents),
        "remainingDays": row.remaining_days,
        "daysCountedOn": row.days_counted_on,
        "daysCorrected": bool(row.days_corrected),
        "lastUpdated": row.last_updated or "",
        "twoStepSignIn": bool(row.two_step),
    }


def select_profile(conn: Connection, account: str) -> Optional[dict]:
    row = db.one(conn, f"SELECT {PROFILE_COLUMNS} FROM accounts WHERE id = :id", id=account)
    return profile_json(row) if row is not None else None


def password_ok_length(password: Optional[str]) -> bool:
    return password is not None and rules.MIN_PASSWORD_LENGTH <= len(password) \
        <= rules.MAX_PASSWORD_LENGTH


def create(email: Optional[str], password: Optional[str], display_name: Optional[str],
           dining_plan_id: Optional[str], today: date) -> Tuple[str, Optional[dict]]:
    address = rules.normalized_email(email)
    if not rules.is_valid_email(address):
        return INVALID_EMAIL, None
    name = (display_name or "").strip()
    if not rules.is_valid_display_name(name):
        return INVALID_DISPLAY_NAME, None
    if not password_ok_length(password):
        return SHORT_PASSWORD, None
    plan = rules.DINING_PLANS.get(dining_plan_id or "")
    if plan is None:
        return INVALID_DINING_PLAN, None

    # Hash outside the transaction so the database isn't locked while it runs.
    salt = security.new_salt()
    hashed = security.derive_hash(password, salt)

    def work(conn: Connection):
        if db.exists(conn, "SELECT 1 FROM accounts WHERE email = :email AND email_verified = :yes",
                     email=address, yes=True):
            return EMAIL_TAKEN, None
        # An earlier sign-up that was never verified gives way to this one.
        db.run(conn, "DELETE FROM accounts WHERE email = :email AND email_verified = :no",
               email=address, no=False)
        account = rules.new_id()
        friend_id = rules.new_friend_id()
        while db.exists(conn, "SELECT 1 FROM accounts WHERE friend_id = :f", f=friend_id):
            friend_id = rules.new_friend_id()
        db.run(conn, "INSERT INTO accounts (id, email, salt, hash, display_name, friend_id,"
                     " dining_plan, balance_cents, remaining_days, days_counted_on)"
                     " VALUES (:id, :email, :salt, :hash, :name, :friend, :plan, :cents, :days,"
                     " :counted)",
               id=account, email=address, salt=salt.hex(), hash=hashed.hex(), name=name,
               friend=friend_id, plan=dining_plan_id, cents=plan[1] * 100,
               days=rules.DEFAULT_REMAINING_DAYS, counted=today.isoformat())
        profile = select_profile(conn, account)
        return (SUCCESS, profile) if profile else (STORAGE_ERROR, None)

    try:
        return db.in_transaction(work)
    except IntegrityError:
        # Someone else signed up with the email at the same moment.
        return EMAIL_TAKEN, None


@dataclass
class PasswordCheck:
    account: str
    verified: bool
    two_step: bool


def check_password(email: Optional[str], password: Optional[str]
                   ) -> Tuple[str, Optional[PasswordCheck]]:
    """Success, IncorrectCredentials or StorageError."""
    password = password or ""
    if len(password) > rules.MAX_PASSWORD_LENGTH:
        return INCORRECT_CREDENTIALS, None
    row = db.reading(lambda conn: db.one(
        conn, "SELECT id, salt, hash, balance_cents, email_verified, two_step"
              " FROM accounts WHERE email = :email", email=rules.normalized_email(email)))
    if row is None:
        security.waste_hash_time(password)
        return INCORRECT_CREDENTIALS, None
    if not security.password_matches(password, row.salt, row.hash):
        return INCORRECT_CREDENTIALS, None
    if row.balance_cents < 0:
        return STORAGE_ERROR, None
    return SUCCESS, PasswordCheck(row.id, bool(row.email_verified), bool(row.two_step))


def sign_in(email: Optional[str], password: Optional[str]) -> Tuple[str, Optional[dict]]:
    """On Success the payload holds the profile and a new sign-in token."""
    result, checked = check_password(email, password)
    if result != SUCCESS:
        return result, None
    if not checked.verified:
        return EMAIL_NOT_VERIFIED, None
    if checked.two_step:
        return CODE_REQUIRED, None
    return start_session(checked.account)


def start_session(account: str) -> Tuple[str, Optional[dict]]:
    def work(conn: Connection):
        profile = select_profile(conn, account)
        if profile is None:
            return STORAGE_ERROR, None
        return SUCCESS, {"token": security.start_session(conn, account), "profile": profile}

    return db.in_transaction(work)


def load_profile(account: str) -> Optional[dict]:
    return db.reading(lambda conn: select_profile(conn, account))


def update_profile(account: str, display_name: Optional[str], email: Optional[str]) -> str:
    name = (display_name or "").strip()
    if not rules.is_valid_display_name(name):
        return INVALID_DISPLAY_NAME
    address = rules.normalized_email(email)
    if not rules.is_valid_email(address):
        return INVALID_EMAIL

    def work(conn: Connection):
        if db.exists(conn, "SELECT 1 FROM accounts WHERE email = :email AND id != :id",
                     email=address, id=account):
            return EMAIL_TAKEN, None
        changed = db.run(conn, "UPDATE accounts SET display_name = :name, email = :email"
                               " WHERE id = :id", name=name, email=address, id=account)
        return (SUCCESS if changed == 1 else STORAGE_ERROR), None

    try:
        return db.in_transaction(work)[0]
    except IntegrityError:
        return EMAIL_TAKEN


def change_password(account: str, current_password: Optional[str], new_password: Optional[str],
                    keep_token: str) -> str:
    if not password_ok_length(new_password):
        return SHORT_PASSWORD
    row = db.reading(lambda conn: db.one(conn, "SELECT salt, hash FROM accounts WHERE id = :id",
                                         id=account))
    if row is None:
        return STORAGE_ERROR
    if not security.password_matches(current_password or "", row.salt, row.hash):
        return INCORRECT_CREDENTIALS
    salt = security.new_salt()
    hashed = security.derive_hash(new_password, salt)

    def work(conn: Connection):
        # Only replace the hash that was checked, in case another window changed it.
        changed = db.run(conn, "UPDATE accounts SET salt = :salt, hash = :hash"
                               " WHERE id = :id AND hash = :old",
                         salt=salt.hex(), hash=hashed.hex(), id=account, old=row.hash)
        if changed != 1:
            return INCORRECT_CREDENTIALS, None
        # Sign out every other device that knew the old password.
        db.run(conn, "DELETE FROM sessions WHERE account_id = :account AND token_hash != :keep",
               account=account, keep=security.token_hash(keep_token))
        return SUCCESS, None

    return db.in_transaction(work)[0]


def delete_account(account: str, password: Optional[str]) -> str:
    """Deletes the account and everything saved with it, after checking its password.
    Every table refers to accounts with ON DELETE CASCADE, so one DELETE also removes
    its purchases, refunds, corrections, friendships, friend requests, email codes and
    sessions (signing it out everywhere)."""
    row = db.reading(lambda conn: db.one(conn, "SELECT salt, hash FROM accounts WHERE id = :id",
                                         id=account))
    if row is None:
        return STORAGE_ERROR
    if not security.password_matches(password or "", row.salt, row.hash):
        return INCORRECT_CREDENTIALS

    def work(conn: Connection):
        # Only delete the account whose password was checked, in case it just changed.
        deleted = db.run(conn, "DELETE FROM accounts WHERE id = :id AND hash = :hash",
                         id=account, hash=row.hash)
        return (SUCCESS if deleted == 1 else INCORRECT_CREDENTIALS), None

    return db.in_transaction(work)[0]


def set_two_step(account: str, enabled: bool) -> str:
    def work(conn: Connection):
        changed = db.run(conn, "UPDATE accounts SET two_step = :on WHERE id = :id",
                         on=bool(enabled), id=account)
        return (SUCCESS if changed == 1 else STORAGE_ERROR), None

    return db.in_transaction(work)[0]
