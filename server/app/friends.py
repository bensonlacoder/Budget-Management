"""Friends: requests, answers and the friends list.

A friend's balance is shared only with accounts that accepted a request, as before.
"""

from typing import Optional

from sqlalchemy.engine import Connection

from . import db, rules, security
from .results import (ALREADY_FRIENDS, FRIEND_UNAVAILABLE, INCOMING_REQUEST_EXISTS,
                      OWN_FRIEND_ID, REQUEST_ALREADY_SENT, REQUEST_UNAVAILABLE, STORAGE_ERROR,
                      SUCCESS, UNKNOWN_FRIEND_ID)


def account_by_friend_id(conn: Connection, friend_id: Optional[str]) -> Optional[str]:
    normalized = rules.normalized_friend_id(friend_id)
    if len(normalized) != rules.FRIEND_ID_LENGTH:
        return None
    row = db.one(conn, "SELECT id FROM accounts WHERE friend_id = :f", f=normalized)
    return row.id if row is not None else None


def load_friends(account: str) -> Optional[dict]:
    def read(conn: Connection):
        if not db.exists(conn, "SELECT 1 FROM accounts WHERE id = :id", id=account):
            return None
        accepted = conn.execute(db.text(
            "SELECT a.display_name, a.balance_cents, a.friend_id FROM friendships f"
            " JOIN accounts a ON a.id = f.friend_account_id WHERE f.account_id = :id"
            " ORDER BY LOWER(a.display_name)"), {"id": account}).all()
        incoming = conn.execute(db.text(
            "SELECT a.display_name, a.friend_id FROM friend_requests r"
            " JOIN accounts a ON a.id = r.sender_id WHERE r.recipient_id = :id"
            " ORDER BY r.created_at"), {"id": account}).all()
        outgoing = conn.execute(db.text(
            "SELECT a.display_name, a.friend_id FROM friend_requests r"
            " JOIN accounts a ON a.id = r.recipient_id WHERE r.sender_id = :id"
            " ORDER BY r.created_at"), {"id": account}).all()
        return {
            "accepted": [{"displayName": r.display_name,
                          "balance": rules.from_cents(r.balance_cents),
                          "friendId": r.friend_id} for r in accepted],
            "incoming": [{"displayName": r.display_name, "friendId": r.friend_id}
                         for r in incoming],
            "outgoing": [{"displayName": r.display_name, "friendId": r.friend_id}
                         for r in outgoing],
        }

    return db.reading(read)


def send_request(account: str, friend_id: Optional[str]) -> str:
    def work(conn: Connection):
        if not db.exists(conn, "SELECT 1 FROM accounts WHERE id = :id", id=account):
            return STORAGE_ERROR, None
        recipient = account_by_friend_id(conn, friend_id)
        if recipient is None:
            return UNKNOWN_FRIEND_ID, None
        if recipient == account:
            return OWN_FRIEND_ID, None
        if db.exists(conn, "SELECT 1 FROM friendships WHERE account_id = :a"
                           " AND friend_account_id = :b", a=account, b=recipient):
            return ALREADY_FRIENDS, None
        if db.exists(conn, "SELECT 1 FROM friend_requests WHERE sender_id = :a"
                           " AND recipient_id = :b", a=recipient, b=account):
            return INCOMING_REQUEST_EXISTS, None
        if db.exists(conn, "SELECT 1 FROM friend_requests WHERE sender_id = :a"
                           " AND recipient_id = :b", a=account, b=recipient):
            return REQUEST_ALREADY_SENT, None
        db.run(conn, "INSERT INTO friend_requests (sender_id, recipient_id, created_at)"
                     " VALUES (:a, :b, :now)",
               a=account, b=recipient, now=security.iso(security.now_utc()))
        return SUCCESS, None

    return db.in_transaction(work)[0]


def respond_to_request(account: str, friend_id: Optional[str], accept: bool) -> str:
    def work(conn: Connection):
        if not db.exists(conn, "SELECT 1 FROM accounts WHERE id = :id", id=account):
            return STORAGE_ERROR, None
        sender = account_by_friend_id(conn, friend_id)
        if sender is None or sender == account:
            return REQUEST_UNAVAILABLE, None
        removed = db.run(conn, "DELETE FROM friend_requests WHERE sender_id = :a"
                               " AND recipient_id = :b", a=sender, b=account)
        if removed != 1:
            return REQUEST_UNAVAILABLE, None
        if not accept:
            return SUCCESS, None
        for one, other in ((account, sender), (sender, account)):
            db.run(conn, "INSERT INTO friendships (account_id, friend_account_id)"
                         " VALUES (:a, :b) ON CONFLICT DO NOTHING", a=one, b=other)
        return SUCCESS, None

    return db.in_transaction(work)[0]


def remove_friend(account: str, friend_id: Optional[str]) -> str:
    def work(conn: Connection):
        other = account_by_friend_id(conn, friend_id)
        if other is None:
            return FRIEND_UNAVAILABLE, None
        removed = db.run(conn, "DELETE FROM friendships WHERE (account_id = :a"
                               " AND friend_account_id = :b) OR (account_id = :b"
                               " AND friend_account_id = :a)", a=account, b=other)
        return (SUCCESS if removed > 0 else FRIEND_UNAVAILABLE), None

    return db.in_transaction(work)[0]
