"""Limits and checks shared by every area. They match UI/localaccounts.h."""

import math
import re
import uuid
from datetime import date, datetime, timedelta, timezone
from typing import Optional

DEFAULT_REMAINING_DAYS = 77
MAX_REMAINING_DAYS = 90
MIN_PASSWORD_LENGTH = 8
MAX_DISPLAY_NAME_LENGTH = 32
MAX_EMAIL_LENGTH = 254
PURCHASE_TEXT_LIMIT = 100
MAX_PURCHASE_POINTS = 1_000_000.0
MAX_MEALS_PER_DAY = 10
FRIEND_ID_LENGTH = 12
# Longest password accepted, so one request can't make hashing slow on purpose.
MAX_PASSWORD_LENGTH = 1024

DINING_PLANS = {
    "basic": ("Basic Plan", 2237),
    "preferred": ("Preferred Plan", 2617),
    "junior-senior": ("Junior/Senior Plan", 1536),
    "apartment": ("Apartment Plan", 336),
    "grad": ("Graduate Plan", 336),
}

_EMAIL = re.compile(r"[^@\s]+@[^@\s]+\.[^@\s.]+")


def normalized_email(email: Optional[str]) -> str:
    return (email or "").strip().lower()


def is_valid_email(email: str) -> bool:
    return len(email) <= MAX_EMAIL_LENGTH and _EMAIL.fullmatch(email) is not None


def is_valid_display_name(name: str) -> bool:
    return 0 < len(name) <= MAX_DISPLAY_NAME_LENGTH


def normalized_friend_id(friend_id: Optional[str]) -> str:
    return (friend_id or "").strip().upper()


def new_id() -> str:
    return str(uuid.uuid4())


def new_friend_id() -> str:
    return uuid.uuid4().hex[:FRIEND_ID_LENGTH].upper()


# ---- Points are stored as whole cents so comparisons are exact. ----

def to_cents(points: float) -> int:
    """Rounds half away from zero, like std::llround in the desktop app."""
    scaled = points * 100.0
    return int(math.floor(scaled + 0.5)) if scaled >= 0 else -int(math.floor(-scaled + 0.5))


def from_cents(cents: int) -> float:
    return cents / 100.0


def valid_amount(points: Optional[float], allow_zero: bool) -> bool:
    """True for a finite amount from 0 (or above 0) up to MAX_PURCHASE_POINTS."""
    if points is None or isinstance(points, bool) or not math.isfinite(points) \
            or points > MAX_PURCHASE_POINTS:
        return False
    cents = to_cents(points)
    return cents >= 0 if allow_zero else cents > 0


# ---- Dates ----

def parse_date(value: Optional[str]) -> Optional[date]:
    if not value:
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def today_for(local_date: Optional[str]) -> date:
    """The user's date. The app sends its local date, which is used if it is within a
    day of the server's UTC date (every time zone is); otherwise the UTC date is."""
    utc_today = datetime.now(timezone.utc).date()
    claimed = parse_date(local_date)
    if claimed is not None and abs((claimed - utc_today).days) <= 1:
        return claimed
    return utc_today


def remaining_days_on(saved_days: int, saved_on: Optional[date], today: date) -> int:
    if saved_on is None:
        return saved_days
    passed = max(0, (today - saved_on).days)
    return max(0, saved_days - passed)


def valid_purchase_text(day: Optional[date], location: str, item: str, today: date) -> bool:
    return day is not None and day <= today and 0 < len(location) <= PURCHASE_TEXT_LIMIT \
        and len(item) <= PURCHASE_TEXT_LIMIT


def valid_refund_text(day: Optional[date], note: str, today: date) -> bool:
    return day is not None and day <= today and len(note) <= PURCHASE_TEXT_LIMIT


def habits_text(habits) -> str:
    return ",".join(str(int(meals)) for meals in habits)


def habits_from(text: str):
    habits = [0] * 7
    for day, part in enumerate((text or "").split(",")[:7]):
        try:
            meals = int(part)
        except ValueError:
            meals = 0
        habits[day] = min(max(meals, 0), MAX_MEALS_PER_DAY)
    return habits


def days_later(day: date, days: int) -> date:
    return day + timedelta(days=days)
