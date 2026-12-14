"""Shipper dashboard v2 (SPEC-shipper-dashboard): sidebar shell, stats, chart.

The shipper view is new; the driver view (``tests/test_dashboard_v2.py``) and the
carrier/admin/anonymous v1 views are covered elsewhere and must keep passing.

Written before the implementation (TDD); the names and class attributes asserted here
are the component contracts of ``docs/SPEC-shipper-dashboard.md`` §9.
"""

import re

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Cargo, User
from tests.support import client_for, make_booking, make_cargo, make_user

PERSIAN_DIGITS = str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹")


def _fa(value) -> str:
    return str(value).translate(PERSIAN_DIGITS)


def _set_wallet(user_id: int, amount) -> None:
    db = SessionLocal()
    try:
        db.query(User).filter(User.id == user_id).update({"wallet_balance": amount})
        db.commit()
    finally:
        db.close()


def _dashboard(user) -> str:
    return client_for(user).get("/dashboard").text


def _block(body: str, selector: str) -> str:
    """The outermost element that carries ``selector`` (data-* attribute included)."""

    match = re.search(rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL)
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat_value(body: str, key: str) -> str:
    match = re.search(
        rf'<p[^>]*data-stat-value="{key}"[^>]*>\s*([^<]*?)\s*</p>', body
    )
    assert match is not None, f"no stat value for {key}"
    return match.group(1)


def _legend_count(body: str, key: str) -> str:
    match = re.search(
        rf'<span[^>]*data-legend-count="{key}"[^>]*>\s*([^<]*?)\s*</span>', body
    )
    assert match is not None, f"no legend count for {key}"
    return match.group(1)


def _nav_item(body: str, key: str) -> str:
    match = re.search(rf'<a[^>]*data-nav-key="{key}".*?</a>', body, re.DOTALL)
    assert match is not None, f"no nav item {key}"
    return match.group(0)


# --------------------------------------------------------------------------- #
# Shell and sidebar
# --------------------------------------------------------------------------- #


def test_shipper_dashboard_uses_sidebar_shell():
    body = _dashboard(make_user("shipper"))

    assert "data-app-shell" in body
    assert "data-shell-grid" in body
    assert "data-sidebar" in body
    assert 'data-brand="smart-freight"' in body
    assert "باربر هوشمند" in body

    sidebar = _block(body, "data-sidebar")
    assert "bg-[#0a192f]" in sidebar

    header = _block(body, "data-shipper-header")
    assert "bg-[#0a192f]" in header

    assert "bg-[#f3f4f6]" in body
    assert "fonts.googleapis.com/css2?family=Vazirmatn" in body
    assert "https://cdn.tailwindcss.com/3.4.17" in body
    assert 'dir="rtl"' in body
    assert 'lang="fa"' in body

    scripts = re.findall(r"<script[^>]+src=", body, re.IGNORECASE)
    assert len(scripts) == 1, scripts

    # The v1 shell (centered white card) is not used for shippers.
    assert "shadow-2xl shadow-black/20" not in body


def test_sidebar_nav_items_and_active_state():
    body = _dashboard(make_user("shipper"))
    sidebar = _block(body, "data-sidebar")

    assert 'aria-label="ناوبری اصلی"' in sidebar
    assert sidebar.count("data-nav-key=") == 9

    expected = [
        ("home", "خانه"),
        ("new", "ثبت بار جدید"),
        ("list", "بارهای من"),
        ("track", "پیگیری بار"),
        ("drivers", "رانندگان پیشنهادی"),
        ("orders", "سوابق سفارش‌ها"),
        ("payments", "پرداخت‌ها و فاکتورها"),
        ("support", "پشتیبانی"),
        ("settings", "تنظیمات"),
    ]
    positions = []
    for key, label in expected:
        item = _nav_item(body, key)
        assert label in item, (key, label)
        positions.append(sidebar.index(item))
    assert positions == sorted(positions), "nav items are out of order"

    for key, href in (("home", "/dashboard"), ("new", "/shipper/cargos/new"), ("list", "/shipper/cargos")):
        assert f'href="{href}"' in _nav_item(body, key), key

    # Phase 8: these five routes are real pages now.
    for key, href in (
        ("track", "/shipper/track"),
        ("drivers", "/shipper/suggested-drivers"),
        ("orders", "/shipper/orders"),
        ("payments", "/shipper/payments"),
        ("settings", "/shipper/settings"),
    ):
        item = _nav_item(body, key)
        assert f'href="{href}"' in item, key
        assert "data-future-route" not in item, key

    # Phase 4: support is a real page now.
    support_item = _nav_item(body, "support")
    assert 'href="/support"' in support_item
    assert "data-future-route" not in support_item

    home = _nav_item(body, "home")
    assert 'aria-current="page"' in home
    assert "bg-[#fbbf24]" in home
    for key in ("new", "list", "track", "drivers", "orders", "payments", "support", "settings"):
        assert "aria-current" not in _nav_item(body, key), key


def test_sidebar_has_single_logout_form():
    body = _dashboard(make_user("shipper"))
    sidebar = _block(body, "data-sidebar")

    assert body.count('action="/auth/logout"') == 1
    assert 'action="/auth/logout"' in sidebar

    button = re.search(r"<button[^>]*data-sidebar-logout[^>]*>.*?</button>", sidebar, re.DOTALL)
    assert button is not None
    assert 'type="submit"' in button.group(0)
    assert "خروج" in button.group(0)


# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #


def test_header_identity_and_bell():
    shipper = make_user("shipper", name="سارا احمدی")
    body = _dashboard(shipper)

    assert "سارا احمدی" in body
    assert len(re.findall(r"<h1\b", body)) == 1

    badge = re.search(r"<span[^>]*data-role-badge[^>]*>.*?</span>", body, re.DOTALL)
    assert badge is not None
    assert "صاحب کالا / انبار" in badge.group(0)
    for token in ("bg-emerald-50", "text-emerald-700"):
        assert token in badge.group(0), token

    avatar = re.search(r"<span[^>]*data-avatar[^>]*>\s*([^<]*?)\s*</span>", body)
    assert avatar is not None
    assert avatar.group(1) == "سا"

    bell = re.search(r"<a[^>]*data-notification-bell[^>]*>.*?</a>", body, re.DOTALL)
    assert bell is not None
    assert 'aria-label="اعلان‌ها"' in bell.group(0)
    assert 'data-future-route="/notifications"' in bell.group(0)
    # No attention source exists for shippers: no count, no badge.
    assert "data-attention-count" not in body
    assert "data-attention-badge" not in body
    # No count is rendered next to the icon: rendered counts use Persian digits, so
    # one anywhere in the anchor would mean a badge crept back in.
    bell_text = re.sub(r"<svg.*?</svg>", "", bell.group(0), flags=re.DOTALL)
    assert not re.search(r"[۰-۹]", bell_text)

    # Identity only: the phone number must never reach the dashboard.
    assert shipper.phone not in body


# --------------------------------------------------------------------------- #
# Stats, CTA
# --------------------------------------------------------------------------- #


def test_stats_row_is_four_real_cards():
    shipper = make_user("shipper")
    _set_wallet(shipper.id, 12_500_000)

    for _ in range(2):
        make_cargo(shipper)
    driver = make_user("driver")
    make_booking(driver, make_cargo(shipper, status="booked"), status="confirmed")
    make_booking(driver, make_cargo(shipper, status="booked"), status="completed")

    body = _dashboard(shipper)

    assert "data-stats-row" in body
    assert body.count("data-stat=") == 4
    for key in ("wallet", "in_transit", "delivered", "total"):
        assert f'data-stat="{key}"' in body, key

    assert _stat_value(body, "wallet") == "۱۲٬۵۰۰٬۰۰۰ تومان"
    assert _stat_value(body, "in_transit") == "۱"
    assert _stat_value(body, "delivered") == "۱"
    assert _stat_value(body, "total") == "۴"

    for label in (
        "موجودی کیف پول",
        "بارهای در حال حمل",
        "بارهای تحویل شده",
        "کل بارهای ثبت شده",
    ):
        assert label in body, label

    stats = _block(body, "data-stats-row")
    assert "grid-cols-2" in stats and "lg:grid-cols-4" in stats


def test_wallet_balance_formats_zero():
    body = _dashboard(make_user("shipper"))

    assert _stat_value(body, "wallet") == "۰ تومان"


def test_primary_cta_targets_new_cargo():
    body = _dashboard(make_user("shipper"))

    cta = re.search(r"<a[^>]*data-cta=\"new-cargo\"[^>]*>", body)
    assert cta is not None
    assert 'href="/shipper/cargos/new"' in cta.group(0)
    assert "h-14" in cta.group(0)
    assert "bg-[#fbbf24]" in cta.group(0)

    block = re.search(r"<a[^>]*data-cta=\"new-cargo\".*?</a>", body, re.DOTALL)
    assert "ثبت بار جدید" in block.group(0)


# --------------------------------------------------------------------------- #
# Recent cargos
# --------------------------------------------------------------------------- #


def test_recent_cargos_are_scoped_and_ordered():
    shipper = make_user("shipper")
    other = make_user("shipper")

    cargos = [
        make_cargo(
            shipper,
            title=f"بار {index}",
            origin="تهران",
            destination="شیراز",
            weight_kg=1200.0,
            price=3_000_000.0,
        )
        for index in range(1, 7)
    ]
    make_cargo(other, title="بار غریبه")

    body = _dashboard(shipper)

    assert "data-recent-cargos" in body
    assert "data-recent-cargos-empty" not in body
    assert body.count("data-cargo-row=") == 5

    for cargo in cargos[-5:]:
        assert f'data-cargo-row="{cargo.id}"' in body, cargo.id
    assert f'data-cargo-row="{cargos[0].id}"' not in body
    assert "بار غریبه" not in body

    row = _block(body, f'data-cargo-row="{cargos[-1].id}"')
    assert "بار 6" in row
    assert "تهران" in row
    assert "شیراز" in row
    assert "۱٬۲۰۰ کیلوگرم" in row
    assert "۳٬۰۰۰٬۰۰۰ تومان" in row
    assert "در انتظار راننده" in row


def test_recent_cargos_empty_state():
    body = _dashboard(make_user("shipper"))

    assert "data-recent-cargos-empty" in body
    assert "data-cargo-row=" not in body
    assert "هنوز باری ثبت نکرده‌اید." in body
    empty = _block(body, "data-recent-cargos-empty")
    assert 'href="/shipper/cargos/new"' in empty


# --------------------------------------------------------------------------- #
# Status chart
# --------------------------------------------------------------------------- #


def _chart_shipper():
    shipper = make_user("shipper")
    driver = make_user("driver")

    for _ in range(2):
        make_cargo(shipper)
    make_booking(driver, make_cargo(shipper, status="booked"), status="confirmed")
    make_booking(driver, make_cargo(shipper, status="booked"), status="completed")
    make_cargo(shipper, status="in_review")
    return shipper


def test_status_chart_buckets():
    body = _dashboard(_chart_shipper())

    assert "data-status-chart" in body
    assert "وضعیت سفارش‌ها" in body

    assert _legend_count(body, "waiting") == "۲"
    assert _legend_count(body, "in_transit") == "۱"
    assert _legend_count(body, "delivered") == "۱"
    assert _legend_count(body, "cancelled") == "۱"

    for label in ("در انتظار راننده", "در حال حمل", "تحویل شده", "لغو شده"):
        assert label in body, label

    donut = re.search(r'<div[^>]*data-donut[^>]*>', body)
    assert donut is not None
    assert "conic-gradient" in donut.group(0)
    assert donut.group(0).count("deg") == 8  # four stop pairs

    # Totals are available as text, and the chart is CSS-only.
    assert "۵" in _block(body, "data-status-chart")
    assert "<canvas" not in body
    assert "chart.js" not in body.lower()

    label = re.search(r'aria-label="([^"]*)"', _block(body, "data-donut"))
    assert label is not None
    assert "۲" in label.group(1)


def test_status_chart_zero_state():
    body = _dashboard(make_user("shipper"))

    donut = re.search(r'<div[^>]*data-donut[^>]*>', body)
    assert donut is not None
    assert "#e2e8f0 0deg 360deg" in donut.group(0).replace("&quot;", '"')
    assert "بدون بار" in _block(body, "data-status-chart")
    for key in ("waiting", "in_transit", "delivered", "cancelled"):
        assert _legend_count(body, key) == "۰", key


def test_status_bucket_sum_equals_total():
    body = _dashboard(_chart_shipper())

    total = _stat_value(body, "total")
    buckets = [
        _legend_count(body, key)
        for key in ("waiting", "in_transit", "delivered", "cancelled")
    ]
    digits = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")
    assert sum(int(value.translate(digits)) for value in buckets) == int(
        total.translate(digits)
    )


# --------------------------------------------------------------------------- #
# Income and support
# --------------------------------------------------------------------------- #


def test_income_card_has_no_fabricated_growth():
    shipper = make_user("shipper")
    driver = make_user("driver")
    make_booking(
        driver,
        make_cargo(shipper, status="booked", price=7_000_000.0),
        status="completed",
    )
    make_cargo(shipper, price=9_000_000.0)  # still available: not income

    body = _dashboard(shipper)
    assert "data-income-card" in body

    income = _block(body, "data-income-card")
    assert "درآمد کل" in income
    assert "۷٬۰۰۰٬۰۰۰ تومان" in income
    assert "۹٬۰۰۰٬۰۰۰" not in income
    # No growth number: there is no payment history to compute one from.
    assert "%" not in income
    assert "رشد درآمد" in income
    # Phase 8: the payments page exists, so the link is real.
    assert 'href="/shipper/payments"' in income
    assert "data-future-route" not in income


def test_support_card_and_cta():
    body = _dashboard(make_user("shipper"))
    support = _block(body, "data-support-card")

    assert "پشتیبانی" in support
    assert "<svg" in support
    assert 'href="/support"' in support
    assert "data-future-route" not in support

    cta = re.search(r"<a[^>]*data-cta=\"support\"[^>]*>", support)
    assert cta is not None
    assert "bg-[#fbbf24]" in cta.group(0)
    assert "تماس با پشتیبانی" in support


# --------------------------------------------------------------------------- #
# Scoping, other roles, schema
# --------------------------------------------------------------------------- #


def test_counts_do_not_leak_other_shippers():
    shipper_a = make_user("shipper")
    shipper_b = make_user("shipper")

    make_cargo(shipper_a)
    for _ in range(3):
        make_cargo(shipper_b)

    body_a = _dashboard(shipper_a)
    body_b = _dashboard(shipper_b)

    assert _stat_value(body_a, "total") == "۱"
    assert _stat_value(body_b, "total") == "۳"


def test_driver_carrier_admin_anonymous_unchanged():
    driver = _dashboard(make_user("driver"))
    assert "data-app-shell" in driver
    assert "data-wallet-card" in driver
    assert "data-sidebar" not in driver

    # Phase 6: the carrier left v1 for the company panel.
    carrier = _dashboard(make_user("carrier"))
    assert "data-sidebar" in carrier
    assert "data-carrier-header" in carrier
    assert "data-wallet-card" not in carrier
    assert "data-stats-row" not in carrier

    # Admin left v1 for the admin dashboard (SPEC-admin-dashboard D1).
    admin = _dashboard(make_user("admin"))
    assert "data-sidebar" in admin
    assert "data-stats-row" in admin
    assert "data-admin-header" in admin
    assert "data-wallet-card" not in admin

    from app.main import app

    anonymous = TestClient(app, follow_redirects=True).get("/dashboard")
    assert anonymous.status_code == 200
    assert "به باربر هوشمند خوش آمدید." in anonymous.text
    assert "data-sidebar" not in anonymous.text


def test_shipper_dashboard_marks_placeholders():
    body = _dashboard(make_user("shipper"))

    # Phase 4 and phase 8 made the shipper routes real; only notifications
    # (out of scope) is still a placeholder.
    placeholders = ["/notifications"]
    for route in placeholders:
        assert f'data-future-route="{route}"' in body, route

    for match in re.finditer(r'<a[^>]*data-future-route="[^"]*"[^>]*>', body):
        assert 'href="#"' in match.group(0)


def test_cargo_indexes_present():
    names = {index.name for index in Cargo.__table__.indexes}
    assert "ix_cargos_shipper_status" in names
    assert "ix_cargos_status" in names
