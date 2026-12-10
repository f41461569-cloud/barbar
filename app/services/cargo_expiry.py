"""Cargo expiry rules and countdown text (ADR 014).

Pure functions: the caller passes ``now`` so tests do not depend on the clock.
"""

from __future__ import annotations

from datetime import datetime, timedelta

CARGO_TTL_HOURS = 48

_PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value: int) -> str:
    return str(value).translate(_PERSIAN_DIGITS)


def default_expiry(now: datetime) -> datetime:
    """New cargos stay available for ``CARGO_TTL_HOURS`` hours."""

    return now + timedelta(hours=CARGO_TTL_HOURS)


def is_expired(expires_at: datetime | None, now: datetime) -> bool:
    """A cargo without a stated expiry never expires."""

    if expires_at is None:
        return False
    return expires_at <= now


def remaining_text(expires_at: datetime | None, now: datetime) -> str:
    """Persian countdown, e.g. «۲ ساعت دیگر» or «۱ ساعت و ۳۰ دقیقه دیگر»."""

    if expires_at is None:
        return "بدون مهلت اعلام‌شده"
    if expires_at <= now:
        return "منقضی شده"

    # Round to the nearest minute so "2 hours from now" reads «۲ ساعت دیگر»
    # even a moment after the row was written.
    minutes = max(1, round((expires_at - now).total_seconds() / 60))
    if minutes < 1:
        return "کمتر از یک دقیقه دیگر"
    if minutes < 60:
        return f"{_fa(minutes)} دقیقه دیگر"

    hours, rest = divmod(minutes, 60)
    if rest == 0:
        return f"{_fa(hours)} ساعت دیگر"
    return f"{_fa(hours)} ساعت و {_fa(rest)} دقیقه دیگر"
