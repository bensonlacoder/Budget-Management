"""Balance, days left, purchases, refunds, history and Plan tab settings.

Every function takes the account from the sign-in token, never from the request, and
each change locks the account's row first (db.lock_account) so two changes to one
balance can't overwrite each other.
"""

from datetime import date
from typing import List, Optional, Tuple

from sqlalchemy.engine import Connection

from . import db, rules, security
from .results import (INSUFFICIENT_POINTS, INVALID_AMOUNT, INVALID_PURCHASE, INVALID_SETTINGS,
                      PURCHASE_UNAVAILABLE, REFUND_BEFORE_PURCHASE, REFUND_TOO_LARGE,
                      REFUND_UNAVAILABLE, STORAGE_ERROR, SUCCESS)

SET, ADD, SUBTRACT = "Set", "Add", "Subtract"


# ---- Balance ----

def balance_of(conn: Connection, account: str) -> Optional[int]:
    row = db.one(conn, "SELECT balance_cents FROM accounts WHERE id = :id", id=account)
    return row.balance_cents if row is not None else None


def set_balance(conn: Connection, account: str, cents: int) -> bool:
    """Saves the balance and records now as the last-updated time. Every successful
    change to the balance or history ends here."""
    return db.run(conn, "UPDATE accounts SET balance_cents = :cents, last_updated = :now"
                        " WHERE id = :id",
                  cents=cents, now=security.iso(security.now_utc()), id=account) == 1


def change_balance(conn: Connection, account: str, change: int) -> Tuple[str, float]:
    """Adds `change` cents. InsufficientPoints if the balance would go negative."""
    cents = balance_of(conn, account)
    if cents is None:
        return STORAGE_ERROR, 0.0
    if cents + change < 0:
        return INSUFFICIENT_POINTS, 0.0
    if not set_balance(conn, account, cents + change):
        return STORAGE_ERROR, 0.0
    return SUCCESS, rules.from_cents(cents + change)


def next_sequence(conn: Connection, account: str) -> int:
    """The order history entries were recorded in, shared by purchases, refunds and
    corrections. Called while the account is locked, so no two entries share one."""
    row = db.one(conn, "SELECT MAX(seq) AS seq FROM ("
                       " SELECT MAX(seq) AS seq FROM purchases WHERE account_id = :a"
                       " UNION ALL SELECT MAX(seq) FROM refunds WHERE account_id = :a"
                       " UNION ALL SELECT MAX(seq) FROM corrections WHERE account_id = :a) s",
                 a=account)
    return (row.seq or 0) + 1


def locked(account: str, work):
    """Runs `work(conn)` in a transaction holding the account's lock."""
    def wrapped(conn: Connection):
        if not db.lock_account(conn, account):
            return STORAGE_ERROR, None
        return work(conn)

    return db.in_transaction(wrapped)


def save_balance(account: str, previous: Optional[float], next_: Optional[float]) -> bool:
    if not rules.valid_amount(next_, True) or previous is None:
        return False

    def work(conn: Connection):
        # Refuse if another window changed the balance since this one loaded it.
        if balance_of(conn, account) != rules.to_cents(previous):
            return STORAGE_ERROR, None
        return (SUCCESS if set_balance(conn, account, rules.to_cents(next_)) else STORAGE_ERROR,
                None)

    return locked(account, work)[0] == SUCCESS


def correct_balance(account: str, mode: Optional[str], amount: Optional[float],
                    today: date) -> Tuple[str, Optional[float]]:
    if mode not in (SET, ADD, SUBTRACT):
        return INVALID_AMOUNT, None
    if not rules.valid_amount(amount, mode == SET):
        return INVALID_AMOUNT, None
    cents = rules.to_cents(amount)

    def work(conn: Connection):
        balance = balance_of(conn, account)
        if balance is None:
            return STORAGE_ERROR, None
        change = cents - balance if mode == SET else cents if mode == ADD else -cents
        if change == 0:
            return SUCCESS, rules.from_cents(balance)
        result, updated = change_balance(conn, account, change)
        if result != SUCCESS:
            return result, None
        db.run(conn, "INSERT INTO corrections (id, account_id, date, change_cents, seq)"
                     " VALUES (:id, :account, :date, :change, :seq)",
               id=rules.new_id(), account=account, date=today.isoformat(), change=change,
               seq=next_sequence(conn, account))
        return SUCCESS, updated

    return locked(account, work)


# ---- Days left ----

def save_remaining_days(account: str, days: Optional[int], counted_on: Optional[str]) -> bool:
    day = rules.parse_date(counted_on)
    if days is None or isinstance(days, bool) or not 0 <= days <= rules.MAX_REMAINING_DAYS \
            or day is None:
        return False

    def work(conn: Connection):
        changed = db.run(conn, "UPDATE accounts SET remaining_days = :days,"
                               " days_counted_on = :on, days_corrected = :yes WHERE id = :id",
                         days=days, on=day.isoformat(), yes=True, id=account)
        return (SUCCESS if changed == 1 else STORAGE_ERROR), None

    return db.in_transaction(work)[0] == SUCCESS


def clear_days_correction(account: str, today: date) -> str:
    def work(conn: Connection):
        changed = db.run(conn, "UPDATE accounts SET remaining_days = :days,"
                               " days_counted_on = :on, days_corrected = :no WHERE id = :id",
                         days=rules.DEFAULT_REMAINING_DAYS, on=today.isoformat(), no=False,
                         id=account)
        return (SUCCESS if changed == 1 else STORAGE_ERROR), None

    return db.in_transaction(work)[0]


# ---- Purchases and refunds ----

def purchase_totals(conn: Connection, account: str, purchase_id: str,
                    exclude_refund: str = "") -> Optional[Tuple[int, int, date]]:
    """A purchase's points, how much has been refunded (leaving out one refund) and its
    date, or None if the account has no such purchase."""
    row = db.one(conn, "SELECT points_cents, date FROM purchases"
                       " WHERE id = :id AND account_id = :account",
                 id=purchase_id, account=account)
    if row is None:
        return None
    refunded = db.one(conn, "SELECT COALESCE(SUM(points_cents), 0) AS total FROM refunds"
                            " WHERE purchase_id = :id AND id != :exclude",
                      id=purchase_id, exclude=exclude_refund)
    return row.points_cents, int(refunded.total), rules.parse_date(row.date)


def check_refund_link(conn: Connection, account: str, purchase_id: str, cents: int, day: date,
                      exclude_refund: str = "") -> str:
    """The purchase must exist, be dated on or before the refund, and have enough left."""
    if not purchase_id:
        return SUCCESS
    totals = purchase_totals(conn, account, purchase_id, exclude_refund)
    if totals is None:
        return PURCHASE_UNAVAILABLE
    points, refunded, purchase_date = totals
    if purchase_date is None:
        return STORAGE_ERROR
    if day < purchase_date:
        return REFUND_BEFORE_PURCHASE
    return REFUND_TOO_LARGE if cents > points - refunded else SUCCESS


def record_purchase(account: str, day_text: Optional[str], location: Optional[str],
                    item: Optional[str], points: Optional[float],
                    today: date) -> Tuple[str, Optional[float]]:
    day = rules.parse_date(day_text)
    location = (location or "").strip()
    item = (item or "").strip()
    if not rules.valid_purchase_text(day, location, item, today) \
            or not rules.valid_amount(points, False):
        return INVALID_PURCHASE, None
    cents = rules.to_cents(points)

    def work(conn: Connection):
        result, updated = change_balance(conn, account, -cents)
        if result != SUCCESS:
            return result, None
        db.run(conn, "INSERT INTO purchases (id, account_id, date, location, item,"
                     " points_cents, seq) VALUES (:id, :account, :date, :location, :item,"
                     " :cents, :seq)",
               id=rules.new_id(), account=account, date=day.isoformat(), location=location,
               item=item, cents=cents, seq=next_sequence(conn, account))
        return SUCCESS, updated

    return locked(account, work)


def edit_purchase(account: str, purchase_id: Optional[str], day_text: Optional[str],
                  location: Optional[str], item: Optional[str], points: Optional[float],
                  today: date) -> Tuple[str, Optional[float]]:
    day = rules.parse_date(day_text)
    location = (location or "").strip()
    item = (item or "").strip()
    if not rules.valid_purchase_text(day, location, item, today) \
            or not rules.valid_amount(points, False):
        return INVALID_PURCHASE, None
    cents = rules.to_cents(points)

    def work(conn: Connection):
        totals = purchase_totals(conn, account, purchase_id or "")
        if totals is None:
            return PURCHASE_UNAVAILABLE, None
        old_cents, refunded, _ = totals
        if cents < refunded:
            return REFUND_TOO_LARGE, None
        first = db.one(conn, "SELECT MIN(date) AS first FROM refunds WHERE purchase_id = :id",
                       id=purchase_id)
        first_refund = rules.parse_date(first.first) if first is not None else None
        if first_refund is not None and day > first_refund:
            return REFUND_BEFORE_PURCHASE, None
        result, updated = change_balance(conn, account, old_cents - cents)
        if result != SUCCESS:
            return result, None
        db.run(conn, "UPDATE purchases SET date = :date, location = :location, item = :item,"
                     " points_cents = :cents WHERE id = :id AND account_id = :account",
               date=day.isoformat(), location=location, item=item, cents=cents,
               id=purchase_id, account=account)
        return SUCCESS, updated

    return locked(account, work)


def remove_purchase(account: str, purchase_id: Optional[str]) -> Tuple[str, Optional[float]]:
    def work(conn: Connection):
        totals = purchase_totals(conn, account, purchase_id or "")
        if totals is None:
            return PURCHASE_UNAVAILABLE, None
        points, refunded, _ = totals
        # Its refunds are deleted with it, so return only the points not refunded yet.
        result, updated = change_balance(conn, account, points - refunded)
        if result != SUCCESS:
            return result, None
        db.run(conn, "DELETE FROM purchases WHERE id = :id AND account_id = :account",
               id=purchase_id, account=account)
        return SUCCESS, updated

    return locked(account, work)


def load_purchases(account: str) -> List[dict]:
    rows = db.reading(lambda conn: conn.execute(db.text(
        "SELECT date, location, item, points_cents, id FROM purchases"
        " WHERE account_id = :account ORDER BY date DESC, seq DESC"), {"account": account}).all())
    return [{"date": r.date, "location": r.location, "item": r.item,
             "points": rules.from_cents(r.points_cents), "id": r.id} for r in rows]


def record_refund(account: str, day_text: Optional[str], points: Optional[float],
                  purchase_id: Optional[str], note: Optional[str],
                  today: date) -> Tuple[str, Optional[float]]:
    day = rules.parse_date(day_text)
    note = (note or "").strip()
    purchase_id = purchase_id or ""
    if not rules.valid_refund_text(day, note, today):
        return INVALID_PURCHASE, None
    if not rules.valid_amount(points, False):
        return INVALID_AMOUNT, None
    cents = rules.to_cents(points)

    def work(conn: Connection):
        linked = check_refund_link(conn, account, purchase_id, cents, day)
        if linked != SUCCESS:
            return linked, None
        result, updated = change_balance(conn, account, cents)
        if result != SUCCESS:
            return result, None
        db.run(conn, "INSERT INTO refunds (id, account_id, purchase_id, date, points_cents,"
                     " note, seq) VALUES (:id, :account, :purchase, :date, :cents, :note, :seq)",
               id=rules.new_id(), account=account, purchase=purchase_id or None,
               date=day.isoformat(), cents=cents, note=note, seq=next_sequence(conn, account))
        return SUCCESS, updated

    return locked(account, work)


def edit_refund(account: str, refund_id: Optional[str], day_text: Optional[str],
                points: Optional[float], purchase_id: Optional[str], note: Optional[str],
                today: date) -> Tuple[str, Optional[float]]:
    day = rules.parse_date(day_text)
    note = (note or "").strip()
    purchase_id = purchase_id or ""
    if not rules.valid_refund_text(day, note, today):
        return INVALID_PURCHASE, None
    if not rules.valid_amount(points, False):
        return INVALID_AMOUNT, None
    cents = rules.to_cents(points)

    def work(conn: Connection):
        row = db.one(conn, "SELECT points_cents FROM refunds WHERE id = :id"
                           " AND account_id = :account", id=refund_id or "", account=account)
        if row is None:
            return REFUND_UNAVAILABLE, None
        linked = check_refund_link(conn, account, purchase_id, cents, day, refund_id)
        if linked != SUCCESS:
            return linked, None
        result, updated = change_balance(conn, account, cents - row.points_cents)
        if result != SUCCESS:
            return result, None
        db.run(conn, "UPDATE refunds SET purchase_id = :purchase, date = :date,"
                     " points_cents = :cents, note = :note WHERE id = :id"
                     " AND account_id = :account",
               purchase=purchase_id or None, date=day.isoformat(), cents=cents, note=note,
               id=refund_id, account=account)
        return SUCCESS, updated

    return locked(account, work)


def remove_refund(account: str, refund_id: Optional[str]) -> Tuple[str, Optional[float]]:
    def work(conn: Connection):
        row = db.one(conn, "SELECT points_cents FROM refunds WHERE id = :id"
                           " AND account_id = :account", id=refund_id or "", account=account)
        if row is None:
            return REFUND_UNAVAILABLE, None
        # The refunded points leave the balance again; refused if they've been spent.
        result, updated = change_balance(conn, account, -row.points_cents)
        if result != SUCCESS:
            return result, None
        db.run(conn, "DELETE FROM refunds WHERE id = :id AND account_id = :account",
               id=refund_id, account=account)
        return SUCCESS, updated

    return locked(account, work)


def load_history(account: str) -> List[dict]:
    """Purchases, refunds and corrections: newest date first, and within a day the most
    recently recorded first."""
    def read(conn: Connection):
        params = {"account": account}
        rows = []
        for r in conn.execute(db.text("SELECT date, location, item, points_cents, id, seq"
                                      " FROM purchases WHERE account_id = :account"), params):
            rows.append((r.seq, {"kind": "Purchase", "date": r.date, "location": r.location,
                                 "item": r.item, "balanceChange": -rules.from_cents(r.points_cents),
                                 "id": r.id, "purchaseId": ""}))
        for r in conn.execute(db.text("SELECT date, note, points_cents, id, purchase_id, seq"
                                      " FROM refunds WHERE account_id = :account"), params):
            rows.append((r.seq, {"kind": "Refund", "date": r.date, "location": "",
                                 "item": r.note, "balanceChange": rules.from_cents(r.points_cents),
                                 "id": r.id, "purchaseId": r.purchase_id or ""}))
        for r in conn.execute(db.text("SELECT date, change_cents, id, seq FROM corrections"
                                      " WHERE account_id = :account"), params):
            rows.append((r.seq, {"kind": "Correction", "date": r.date, "location": "",
                                 "item": "", "balanceChange": rules.from_cents(r.change_cents),
                                 "id": r.id, "purchaseId": ""}))
        return rows

    rows = db.reading(read)
    rows.sort(key=lambda row: (row[1]["date"], row[0]), reverse=True)
    return [entry for _, entry in rows]


def load_last_updated(account: str) -> Optional[str]:
    row = db.reading(lambda conn: db.one(conn, "SELECT last_updated FROM accounts WHERE id = :id",
                                         id=account))
    return None if row is None else (row.last_updated or "")


# ---- Plan tab ----

def load_plan_settings(account: str) -> Optional[dict]:
    row = db.reading(lambda conn: db.one(
        conn, "SELECT reserve_cents, habits, alert_over_daily, alert_run_out FROM accounts"
              " WHERE id = :id", id=account))
    if row is None:
        return None
    return {"reserveGoal": rules.from_cents(row.reserve_cents),
            "habits": rules.habits_from(row.habits),
            "alertOverDailyBudget": bool(row.alert_over_daily),
            "alertRunOutBeforeQuarterEnd": bool(row.alert_run_out)}


def save_plan_settings(account: str, reserve_goal: Optional[float], habits,
                       alert_over_daily: bool, alert_run_out: bool) -> str:
    valid_habits = isinstance(habits, list) and len(habits) == 7 and all(
        isinstance(meals, int) and not isinstance(meals, bool)
        and 0 <= meals <= rules.MAX_MEALS_PER_DAY for meals in habits)
    if not rules.valid_amount(reserve_goal, True) or not valid_habits:
        return INVALID_SETTINGS

    def work(conn: Connection):
        changed = db.run(conn, "UPDATE accounts SET reserve_cents = :reserve, habits = :habits,"
                               " alert_over_daily = :daily, alert_run_out = :run_out"
                               " WHERE id = :id",
                         reserve=rules.to_cents(reserve_goal), habits=rules.habits_text(habits),
                         daily=bool(alert_over_daily), run_out=bool(alert_run_out), id=account)
        return (SUCCESS if changed == 1 else STORAGE_ERROR), None

    return db.in_transaction(work)[0]
