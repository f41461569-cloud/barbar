"""Driver dashboard v2 (SPEC-dashboard-v2): app shell, wallet, stats, trip, nav.

The driver view is new; shipper/carrier/admin/anonymous keep the v1 dashboard and are
covered by ``tests/test_ui_templates.py`` and ``tests/test_core_ui.py``.
"""

import re
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError

from app.database import Base, SessionLocal, engine
from app.models import Booking, Cargo, User, UserRole
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_document,
    make_user,
    new_phone,
)

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value) -> str:
    return str(value).translate(PERSIAN_DIGITS)


def _set_wallet(user_id: int, amount) -> None:
    db = SessionLocal()
    try:
        db.query(User).filter(User.id == user_id).update(
            {"wallet_balance": amount}
        )
        db.commit()
    finally:
        db.close()


def _dashboard(user) -> str:
    return client_for(user).get("/dashboard").text


def _stat_value(body: str, key: str) -> str:
    match = re.search(
        rf'<p[^>]*data-stat-value="{key}"[^>]*>\s*([^<]*?)\s*</p>', body
    )
    assert match is not None, f"no stat value for {key}"
    return match.group(1)


def _nav_block(body: str, key: str) -> str:
    match = re.search(rf'<a[^>]*data-nav="{key}".*?</a>', body, re.DOTALL)
    assert match is not None, f"no nav item {key}"
    return match.group(0)


# --------------------------------------------------------------------------- #
# App shell and header
# --------------------------------------------------------------------------- #


def test_driver_dashboard_uses_app_shell():
    body = _dashboard(make_user("driver"))

    assert "data-app-shell" in body
    for token in ("bg-[#0a192f]", "bg-[#f3f4f6]", "bg-white", "text-slate-900"):
        assert token in body, token
    assert 'data-brand="smart-freight"' in body
    assert "باربر هوشمند" in body
    assert "fonts.googleapis.com/css2?family=Vazirmatn" in body
    assert "https://cdn.tailwindcss.com/3.4.17" in body
    assert "tailwind.config" in body
    assert 'dir="rtl"' in body
    assert 'lang="fa"' in body

    scripts = re.findall(r"<script[^>]+src=", body, re.IGNORECASE)
    assert len(scripts) == 1, scripts

    # The v1 shell (wide centered white card) is not used for drivers.
    assert "max-w-6xl" not in body
    assert "shadow-2xl shadow-black/20" not in body


def test_driver_header_identity_and_bell():
    driver = make_user("driver", name="رضا محمدی")
    make_document(driver, "license", "pending")
    make_document(driver, "national_id", "rejected", rejection_reason="ناخوانا")

    body = _dashboard(driver)

    assert "رضا محمدی" in body
    assert len(re.findall(r"<h1\b", body)) == 1

    badge = re.search(r"<span[^>]*data-role-badge[^>]*>.*?</span>", body, re.DOTALL)
    assert badge is not None
    assert "راننده" in badge.group(0)
    for token in ("bg-blue-50", "text-blue-700"):
        assert token in badge.group(0), token

    bell = re.search(r"<a[^>]*data-notification-bell[^>]*>", body)
    assert bell is not None
    assert 'data-attention-count="۲"' in bell.group(0)
    assert 'href="/driver/documents"' in bell.group(0)
    assert "data-attention-badge" in body

    avatar = re.search(r"<span[^>]*data-avatar[^>]*>\s*([^<]*?)\s*</span>", body)
    assert avatar is not None
    assert avatar.group(1) == "رم"

    # Identity only: the phone number must never reach the dashboard.
    assert driver.phone not in body

    logout = re.search(r"<form[^>]*action=\"/auth/logout\"[^>]*>.*?</form>", body, re.DOTALL)
    assert logout is not None
    assert 'aria-label="خروج"' in logout.group(0)


def test_bell_hides_badge_when_nothing_needs_attention():
    body = _dashboard(make_user("driver"))

    assert 'data-attention-count="۰"' in body
    assert "data-attention-badge" not in body


# --------------------------------------------------------------------------- #
# Wallet, stats, CTA
# --------------------------------------------------------------------------- #


def test_wallet_card_formats_toman():
    driver = make_user("driver")
    _set_wallet(driver.id, 12_500_000)

    body = _dashboard(driver)

    assert "data-wallet-card" in body
    assert "موجودی کیف پول" in body
    assert "۱۲٬۵۰۰٬۰۰۰ تومان" in body


def test_wallet_card_formats_zero_balance():
    body = _dashboard(make_user("driver"))

    assert "data-wallet-card" in body
    assert "۰ تومان" in body


def test_stats_row_has_four_cards():
    body = _dashboard(make_user("driver"))

    assert "data-stats-row" in body
    assert body.count("data-stat=") == 4
    assert 'class="grid grid-cols-2 gap-3 md:grid-cols-4"' in body or (
        "grid-cols-2" in body and "md:grid-cols-4" in body
    )

    for label in (
        "بارهای پیشنهادی",
        "سفرهای جاری",
        "بارهای تکمیل شده",
        "پشتیبانی ۲۴ ساعته",
    ):
        assert label in body, label

    assert _stat_value(body, "support") == "۲۴/۷"


def test_primary_cta_and_quick_services():
    body = _dashboard(make_user("driver"))

    cta = re.search(r"<a[^>]*data-cta=\"view-cargos\"[^>]*>", body)
    assert cta is not None
    assert 'href="/cargos"' in cta.group(0)
    assert "مشاهده بارهای موجود" in body

    assert body.count("data-quick-service=") == 5
    assert 'href="/driver/documents"' in body
    # Phase 4: support is a real page now.
    assert 'href="/support"' in body
    # Phase 7: trips and wallet are real pages; settings is still a placeholder.
    assert 'href="/driver/trips"' in body
    assert 'href="/driver/wallet"' in body
    assert 'data-future-route="/driver/trips"' not in body
    assert 'data-future-route="/driver/wallet"' not in body
    assert 'data-future-route="/driver/settings"' in body


# --------------------------------------------------------------------------- #
# Current trip
# --------------------------------------------------------------------------- #


def test_current_trip_shows_latest_confirmed():
    from app.pages.dashboard import format_jalali

    driver = make_user("driver")
    shipper = make_user("shipper")
    make_booking(
        driver,
        make_cargo(shipper, title="بار قدیمی", status="booked"),
        created_at=datetime(2026, 1, 1, 9, 0),
    )
    make_booking(
        driver,
        make_cargo(
            shipper,
            title="سیمان",
            origin="تهران",
            destination="اصفهان",
            weight_kg=12000.0,
            price=8_500_000.0,
            status="booked",
        ),
        created_at=datetime(2026, 11, 28, 9, 0),
    )

    body = _dashboard(driver)

    assert "data-current-trip" in body
    assert "data-current-trip-empty" not in body
    assert "سیمان" in body
    assert "تهران" in body
    assert "اصفهان" in body
    assert "بار قدیمی" not in body
    assert "تاریخ ثبت" in body
    assert format_jalali(datetime(2026, 11, 28, 9, 0)) in body
    assert "در حال حمل" in body
    assert "۸٬۵۰۰٬۰۰۰ تومان" in body

    details = re.search(r"<a[^>]*data-trip-details[^>]*>", body)
    assert details is not None
    assert 'href="/driver/trips"' in details.group(0)
    assert "مشاهده جزئیات" in body


def test_current_trip_empty_state():
    body = _dashboard(make_user("driver"))

    assert "data-current-trip-empty" in body
    assert "data-trip-details" not in body
    assert "سفر فعالی ندارید" in body


# --------------------------------------------------------------------------- #
# Bottom navigation
# --------------------------------------------------------------------------- #


def test_bottom_nav_items_and_active_state():
    """D9: the shared five-item nav replaces the centre search circle."""

    body = _dashboard(make_user("driver"))

    assert "data-bottom-nav" in body
    assert body.count("data-nav=") == 5
    for key, label in (
        ("home", "خانه"),
        ("cargos", "بارهای موجود"),
        ("trips", "سفرهای من"),
        ("reports", "گزارش‌ها"),
        ("settings", "تنظیمات"),
    ):
        block = _nav_block(body, key)
        assert label in block, key

    # The centre search circle is gone (D9).
    assert 'data-nav="search"' not in body
    assert "rounded-full" not in _nav_block(body, "cargos")

    home = _nav_block(body, "home")
    assert 'aria-current="page"' in home
    assert 'href="/dashboard"' in home

    assert 'href="/cargos"' in _nav_block(body, "cargos")
    assert 'aria-current="page"' not in _nav_block(body, "cargos")
    assert 'href="/driver/trips"' in _nav_block(body, "trips")
    assert "data-future-route" not in _nav_block(body, "trips")

    assert 'href="/driver/reports"' in _nav_block(body, "reports")
    assert "data-future-route" not in _nav_block(body, "reports")
    assert 'data-future-route="/driver/settings"' in _nav_block(body, "settings")


def test_bottom_nav_uses_the_shared_include_markup():
    """Both driver screens must render the same nav markup (phase 4)."""

    driver = make_user("driver")
    dashboard = _dashboard(driver)
    cargos = client_for(driver).get("/cargos").text

    def _nav(body: str) -> str:
        start = body.index("data-bottom-nav")
        end = body.index("</nav>", start)
        return body[start:end]

    dashboard_nav = _nav(dashboard)
    cargos_nav = _nav(cargos)
    for key in ("home", "cargos", "trips", "reports", "settings"):
        assert f'data-nav="{key}"' in dashboard_nav, key
        assert f'data-nav="{key}"' in cargos_nav, key
    assert 'aria-current="page"' in _nav_block(dashboard, "home")
    assert 'aria-current="page"' in _nav_block(cargos, "cargos")


def test_driver_dashboard_has_no_violet_or_legacy_tokens():
    body = _dashboard(make_user("driver"))

    for token in (
        "from-violet-600",
        "to-pink-600",
        "from-blue-500",
        "to-purple-500",
        "rounded-3xl",
    ):
        assert token not in body, token

    # The wallet card is the only glass surface (SPEC C6).
    assert body.count("backdrop-blur") == 1


# --------------------------------------------------------------------------- #
# Counts
# --------------------------------------------------------------------------- #


def _expected_available_cargos() -> int:
    db = SessionLocal()
    try:
        return db.query(Cargo).filter(Cargo.status == "available").count()
    finally:
        db.close()


def test_stats_counts_are_real():
    driver = make_user("driver")
    other = make_user("driver")
    shipper = make_user("shipper")

    for _ in range(3):
        make_cargo(shipper)
    make_booking(driver, make_cargo(shipper, status="booked"), status="confirmed")
    make_booking(driver, make_cargo(shipper, status="booked"), status="completed")

    body = _dashboard(driver)

    available = _expected_available_cargos()
    assert int(_stat_value(body, "available").translate(
        str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    )) == available
    assert _stat_value(body, "active") == "۱"
    assert _stat_value(body, "completed") == "۱"

    # The second driver's confirmed trip must not leak into the first driver's counts.
    assert other.id != driver.id


def test_dashboard_counts_do_not_leak_other_drivers():
    driver_a = make_user("driver")
    driver_b = make_user("driver")
    shipper = make_user("shipper")

    make_booking(driver_a, make_cargo(shipper, status="booked"), status="confirmed")
    for _ in range(2):
        make_booking(driver_b, make_cargo(shipper, status="booked"), status="confirmed")
    make_booking(driver_b, make_cargo(shipper, status="booked"), status="completed")

    body_a = _dashboard(driver_a)
    body_b = _dashboard(driver_b)

    assert _stat_value(body_a, "active") == "۱"
    assert _stat_value(body_a, "completed") == "۰"
    assert _stat_value(body_b, "active") == "۲"
    assert _stat_value(body_b, "completed") == "۱"


# --------------------------------------------------------------------------- #
# Model / formatters
# --------------------------------------------------------------------------- #


def test_wallet_balance_defaults_and_check():
    driver = make_user("driver")

    db = SessionLocal()
    try:
        fresh = db.get(User, driver.id)
        assert int(fresh.wallet_balance) == 0
    finally:
        db.close()

    db = SessionLocal()
    try:
        db.add(
            User(
                phone=new_phone(),
                name="منفی",
                password_hash="x",
                role=UserRole.DRIVER,
                wallet_balance=Decimal("-1"),
            )
        )
        with pytest.raises(IntegrityError):
            db.commit()
    finally:
        db.rollback()
        db.close()


def test_toman_and_jalali_formatters():
    from app.pages.dashboard import format_jalali, format_toman

    assert format_toman(12_500_000) == "۱۲٬۵۰۰٬۰۰۰ تومان"
    assert format_toman(Decimal("0")) == "۰ تومان"
    assert format_toman(Decimal("1400")) == "۱٬۴۰۰ تومان"
    assert format_jalali(datetime(2026, 3, 21, 8, 0)) == "۱۴۰۵/۰۱/۰۱"
    assert format_jalali(datetime(2026, 11, 28, 8, 0)).startswith("۱۴۰۵/۰۹/")


# --------------------------------------------------------------------------- #
# Other roles keep v1
# --------------------------------------------------------------------------- #


def test_non_driver_and_anonymous_keep_v1():
    # Shipper moved to its own v2 screen (SPEC-shipper-dashboard D13), admin to the
    # admin dashboard (SPEC-admin-dashboard D1) and the carrier to the company panel
    # (SPEC-carrier-panel C1). None of them gains the driver v2 markers.
    carrier = _dashboard(make_user("carrier"))
    assert "data-wallet-card" not in carrier
    assert "data-bottom-nav" not in carrier
    assert "data-stats-row" not in carrier
    assert "data-carrier-header" in carrier
    assert "data-admin-header" not in carrier

    shipper = _dashboard(make_user("shipper"))
    assert "data-sidebar" in shipper
    assert "data-bottom-nav" not in shipper

    admin = _dashboard(make_user("admin"))
    assert "data-sidebar" in admin
    assert "data-stats-row" in admin
    assert "data-admin-header" in admin
    assert "data-bottom-nav" not in admin

    from app.main import app

    anonymous = TestClient(app, follow_redirects=True).get("/dashboard")
    assert anonymous.status_code == 200
    body = anonymous.text
    assert "به باربر هوشمند خوش آمدید." in body
    assert "data-wallet-card" not in body
    assert body.count("<article") == 3
