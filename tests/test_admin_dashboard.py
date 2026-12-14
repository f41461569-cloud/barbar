"""Admin dashboard v2 (SPEC-admin-dashboard-v2): shell, header, growth, months, donut, feed.

Written before the implementation (TDD). The selectors asserted here are the component
contracts of ``docs/SPEC-admin-dashboard-v2.md`` §9 and the test list of §16.

Global aggregates are tested as **deltas**: the PostgreSQL schema is session-scoped, so a
test reads the page, seeds a row, reads again and asserts the difference. No test asserts
an absolute total.

Window maths (growth, six-month buckets, relative times) is pinned through the injectable
``now``: each such test uses its own far-apart window so other tests cannot seed into it.
"""

import re
from datetime import datetime, timedelta
from decimal import Decimal

from fastapi.testclient import TestClient

from app.database import SessionLocal
from app.models import Complaint, SystemLog
from app.pages.dashboard import to_persian
from app.services.dashboard_service import (
    TEHRAN_TZ,
    AdminDashboardSummary,
    AdminStats,
    ActivityRow,
    Growth,
    MonthPoint,
    StatCard,
    StatusSplit,
    admin_dashboard,
)
from tests.support import (
    client_for,
    make_booking,
    make_cargo,
    make_complaint,
    make_document,
    make_system_log,
    make_user,
    make_verified_driver,
    new_license_number,
    new_national_id,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

# Pinned clocks. Every window below is unique so tests never seed into each other's window.
NOW_GROWTH_UP = datetime(2020, 2, 15, 12, 0, tzinfo=TEHRAN_TZ)
NOW_GROWTH_DOWN = datetime(2019, 8, 15, 12, 0, tzinfo=TEHRAN_TZ)
NOW_GROWTH_ZERO = datetime(2019, 3, 15, 12, 0, tzinfo=TEHRAN_TZ)
NOW_DRIVER_GROWTH = datetime(2021, 12, 10, 12, 0, tzinfo=TEHRAN_TZ)
NOW_MONTHS = datetime(2020, 2, 15, 12, 0, tzinfo=TEHRAN_TZ)
NOW_MONTHS_EMPTY = datetime(2023, 4, 10, 12, 0, tzinfo=TEHRAN_TZ)
NOW_RELATIVE = datetime(2022, 5, 20, 12, 0, tzinfo=TEHRAN_TZ)
NOW_FOOTER = datetime(2022, 9, 1, 9, 5, tzinfo=TEHRAN_TZ)

MONTH_LABELS = ("شهریور", "مهر", "آبان", "آذر", "دی", "بهمن")


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #


def _dashboard(user) -> str:
    return client_for(user).get("/dashboard").text


def _dashboard_at(user, now, monkeypatch) -> str:
    from app.pages import admin_dashboard as page

    monkeypatch.setattr(page, "_now_tehran", lambda: now)
    return _dashboard(user)


def _block(body: str, selector: str) -> str:
    """The outermost element that carries ``selector`` (attribute included)."""

    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat_text(body: str, key: str) -> str:
    match = re.search(
        rf'<p[^>]*data-stat-value="{key}"[^>]*>\s*([^<]*?)\s*</p>', body
    )
    assert match is not None, f"no stat value for {key}"
    return match.group(1)


def _stat_number(body: str, key: str) -> int:
    return int(_stat_text(body, key).translate(PERSIAN_DIGITS))


def _stat_amount(body: str, key: str) -> int:
    text = _stat_text(body, key).replace("تومان", "").replace("٬", "")
    return int(text.strip().translate(PERSIAN_DIGITS))


def _stat_card(body: str, key: str) -> str:
    return _block(body, f'data-stat="{key}"')


def _growth_attr(card: str, name: str):
    match = re.search(rf'data-growth-{name}="(\d+)"', card)
    return int(match.group(1)) if match else None


def _sparkline_heights(article: str) -> list:
    return [
        int(height)
        for height in re.findall(
            r"data-sparkline-bar[^>]*height:\s*(\d+)%", article
        )
    ]


def _nav_item(body: str, key: str) -> str:
    match = re.search(rf'<a[^>]*data-nav-key="{key}".*?</a>', body, re.DOTALL)
    assert match is not None, f"no nav item {key}"
    return match.group(0)


def _badge(body: str, kind: str) -> str:
    match = re.search(rf"<span[^>]*data-badge=\"{kind}\"[^>]*>[^<]*</span>", body)
    assert match is not None, f"no badge {kind}"
    return match.group(0)


def _badge_text(body: str, kind: str) -> str:
    return re.search(r">([^<]*)</span>", _badge(body, kind)).group(1).strip()


def _month_group(body: str, label: str) -> str:
    marker = f'data-month="{label}"'
    start = body.index(marker)
    following = body.find('data-month="', start + len(marker))
    if following == -1:
        following = body.find("data-months-table", start)
    assert following > start, f"no month group {label}"
    return body[start:following]


def _month_cell(body: str, label: str, which: str) -> int:
    row = re.search(
        rf'<tr[^>]*data-month-row="{label}"[^>]*>(.*?)</tr>', body, re.DOTALL
    )
    assert row is not None, f"no months table row {label}"
    match = re.search(
        rf"<td[^>]*data-month-row-{which}[^>]*>\s*([^<]*?)\s*</td>", row.group(1)
    )
    assert match is not None, f"no {which} cell for {label}"
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _months_total(body: str, which: str) -> int:
    match = re.search(
        rf"<span[^>]*data-months-total-{which}[^>]*>\s*([^<]*?)\s*</span>", body
    )
    assert match is not None, f"no months total {which}"
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _segment(body: str, key: str, attr: str) -> int:
    match = re.search(
        rf'<span[^>]*data-status-{attr}="{key}"[^>]*>\s*([^<]*?)\s*</span>', body
    )
    assert match is not None, f"no status {attr} for {key}"
    return int(match.group(1).translate(PERSIAN_DIGITS))


def _clear_complaints() -> None:
    """Complaints are a global read model; start from a known-empty table.

    Comments are deleted first: SQLite does not enforce the FK cascade by default,
    and a reused complaint id would otherwise expose an old conversation.
    """

    from app.models import ComplaintComment

    db = SessionLocal()
    try:
        db.query(ComplaintComment).delete()
        db.query(Complaint).delete()
        db.commit()
    finally:
        db.close()


def _clear_system_logs() -> None:
    """The activity log has no producer yet: tests own every row in the table."""

    db = SessionLocal()
    try:
        db.query(SystemLog).delete()
        db.commit()
    finally:
        db.close()


def _summary(
    *,
    pending_documents: int = 0,
    open_complaints: int = 0,
    activities=(),
    months=(),
    status_split: StatusSplit | None = None,
    cards=None,
) -> AdminDashboardSummary:
    """A zero-valued summary: exercises the empty branches honestly."""

    unavailable = Growth(current=0, previous=0, percent=None, direction="unavailable")
    if cards is None:
        cards = [
            StatCard(key="income", growth=unavailable, sparkline=None),
            StatCard(key="total_cargos", growth=unavailable, sparkline=None),
            StatCard(key="active_drivers", growth=unavailable, sparkline=None),
            StatCard(key="shippers", growth=unavailable, sparkline=None),
        ]
    return AdminDashboardSummary(
        stats=AdminStats(
            income=Decimal(0),
            total_cargos=0,
            active_drivers=0,
            shippers=0,
            users_by_role={},
        ),
        pending_documents=pending_documents,
        cards=cards,
        months=[
            MonthPoint(label=label, year=1398, month=index + 6, bookings=0, users=0)
            for index, label in enumerate(MONTH_LABELS)
        ],
        status_split=status_split or StatusSplit(active=0, inactive=0, pending=0, total=0),
        activities=list(activities),
        open_complaints=open_complaints,
        complaints=[],
        recent_cargos=[],
    )


def _summary_cards(summary: AdminDashboardSummary) -> dict:
    return {card.key: card for card in summary.cards}


def _service_summary(now=None) -> AdminDashboardSummary:
    db = SessionLocal()
    try:
        return admin_dashboard(db, now=now)
    finally:
        db.close()


# --------------------------------------------------------------------------- #
# Shell and sidebar
# --------------------------------------------------------------------------- #


def test_admin_dashboard_uses_sidebar_shell():
    body = _dashboard(make_user("admin"))

    assert "data-app-shell" in body
    assert "data-shell-grid" in body
    assert "data-sidebar" in body
    assert 'data-brand="smart-freight"' in body
    assert "باربر هوشمند" in body
    assert "data-panel-label" in body
    assert "پنل مدیریت" in body
    assert "data-admin-header" in body
    assert "data-admin-footer" in body

    sidebar = _block(body, "data-sidebar")
    assert "bg-[#0a192f]" in sidebar
    header = _block(body, "data-admin-header")
    assert "bg-[#0a192f]" in header
    footer = _block(body, "data-admin-footer")
    assert "bg-[#0a192f]" in footer

    assert "bg-[#f3f4f6]" in body
    assert "fonts.googleapis.com/css2?family=Vazirmatn" in body
    assert "https://cdn.tailwindcss.com/3.4.17" in body
    assert 'dir="rtl"' in body
    assert 'lang="fa"' in body

    scripts = re.findall(r"<script[^>]+src=", body, re.IGNORECASE)
    assert len(scripts) == 1, scripts

    # The v1 shell card is not used for admins.
    assert "shadow-2xl shadow-black/20" not in body


def test_admin_sidebar_nav_items_and_active_state():
    body = _dashboard(make_user("admin"))
    sidebar = _block(body, "data-sidebar")

    assert 'aria-label="ناوبری مدیریت"' in sidebar
    assert sidebar.count("data-nav-key=") == 10

    expected = [
        ("dashboard", "داشبورد"),
        ("users", "مدیریت کاربران"),
        ("cargos", "مدیریت بارها"),
        ("drivers", "مدیریت رانندگان"),
        ("companies", "مدیریت شرکت‌ها"),
        ("reports", "گزارش‌ها"),
        ("finance", "مدیریت مالی"),
        ("complaints_support", "شکایات و پشتیبانی"),
        ("settings", "تنظیمات سیستم"),
        ("activity_log", "لاگ فعالیت‌ها"),
    ]
    positions = []
    for key, label in expected:
        item = _nav_item(body, key)
        assert label in item, (key, label)
        positions.append(sidebar.index(item))
    assert positions == sorted(positions), "nav items are out of order"

    assert 'href="/dashboard"' in _nav_item(body, "dashboard")
    assert 'href="/cargos?status=all"' in _nav_item(body, "cargos")

    # Phase 2 of PLAN-professor-checklist: user management is a real page now.
    users_item = _nav_item(body, "users")
    assert 'href="/admin/users"' in users_item
    assert "data-future-route" not in users_item

    # Phase 3: drivers and companies are real pages now.
    for key, route in (("drivers", "/admin/drivers"), ("companies", "/admin/companies")):
        item = _nav_item(body, key)
        assert f'href="{route}"' in item, key
        assert "data-future-route" not in item, key

    # Phase 4: complaints and support is a real page now.
    complaints_item = _nav_item(body, "complaints_support")
    assert 'href="/admin/complaints"' in complaints_item
    assert "data-future-route" not in complaints_item

    # Phase 5: reports and finance are real pages now.
    for key, route in (("reports", "/admin/reports"), ("finance", "/admin/finance")):
        item = _nav_item(body, key)
        assert f'href="{route}"' in item, key
        assert "data-future-route" not in item, key

    # Phase 9: settings and the activity log are real pages now.
    for key, route in (("settings", "/admin/settings"), ("activity_log", "/admin/activity")):
        item = _nav_item(body, key)
        assert f'href="{route}"' in item, key
        assert "data-future-route" not in item, key

    dashboard = _nav_item(body, "dashboard")
    assert 'aria-current="page"' in dashboard
    assert "bg-[#fbbf24]" in dashboard
    for key, _ in expected[1:]:
        assert "aria-current" not in _nav_item(body, key), key

    # The retired v1 keys are gone.
    assert 'data-nav-key="complaints"' not in body
    assert 'data-nav-key="support"' not in body


def test_admin_sidebar_has_single_logout_form():
    body = _dashboard(make_user("admin"))
    sidebar = _block(body, "data-sidebar")

    assert body.count('action="/auth/logout"') == 1
    assert 'action="/auth/logout"' in sidebar

    button = re.search(r"<button[^>]*data-sidebar-logout[^>]*>.*?</button>", sidebar, re.DOTALL)
    assert button is not None
    assert 'type="submit"' in button.group(0)
    assert "خروج" in button.group(0)


def test_admin_sidebar_is_a_strip_below_lg():
    body = _dashboard(make_user("admin"))
    sidebar = _block(body, "data-sidebar")
    nav = _block(sidebar, 'aria-label="ناوبری مدیریت"')

    # Strip below lg, sticky full-height column from lg up (v1 behaviour kept).
    assert "overflow-x-auto" in nav
    assert "lg:overflow-visible" in nav
    assert "lg:flex-col" in nav
    assert "lg:sticky" in sidebar
    assert "lg:h-screen" in sidebar

    panel = re.search(r"<p[^>]*data-panel-label[^>]*>", sidebar)
    assert panel is not None
    assert "hidden" in panel.group(0) and "lg:block" in panel.group(0)


# --------------------------------------------------------------------------- #
# Header
# --------------------------------------------------------------------------- #


def test_admin_header_search_form_submits_to_cargos():
    header = _block(_dashboard(make_user("admin")), "data-admin-header")

    form = re.search(r"<form[^>]*data-admin-search[^>]*>.*?</form>", header, re.DOTALL)
    assert form is not None, "no search form"
    form_html = form.group(0)
    assert 'role="search"' in form_html
    assert 'method="get"' in form_html
    assert 'action="/cargos"' in form_html

    hidden = re.search(r"<input[^>]*type=\"hidden\"[^>]*>", form_html)
    assert hidden is not None
    assert 'name="status"' in hidden.group(0)
    assert 'value="all"' in hidden.group(0)

    field = re.search(r"<input[^>]*name=\"origin\"[^>]*>", form_html)
    assert field is not None
    assert 'type="search"' in field.group(0)
    assert 'maxlength="200"' in field.group(0)
    assert "مبدأ" in form_html

    submit = re.search(r"<button[^>]*type=\"submit\"[^>]*>.*?</button>", form_html, re.DOTALL)
    assert submit is not None
    assert "جستجو" in submit.group(0)


def test_admin_header_identity_role_and_avatar():
    admin = make_user("admin", name="مدیر کل")
    body = _dashboard(admin)
    header = _block(body, "data-admin-header")

    assert "سلام، مدیر کل" in body
    assert len(re.findall(r"<h1\b", body)) == 1
    assert "سلام، مدیر کل" in re.search(r"<h1[^>]*>.*?</h1>", header, re.DOTALL).group(0)

    badge = re.search(r"<span[^>]*data-role-badge[^>]*>.*?</span>", header, re.DOTALL)
    assert badge is not None
    assert "مدیر سیستم" in badge.group(0)
    for token in ("bg-orange-50", "text-orange-700"):
        assert token in badge.group(0), token

    avatar = re.search(r"<span[^>]*data-avatar[^>]*>\s*([^<]*?)\s*</span>", header)
    assert avatar is not None
    assert avatar.group(1) == "مک"

    assert re.search(r"<svg[^>]*aria-hidden=\"true\"", header), "no truck SVG"

    # The Jalali date moved to the footer (D12); the header carries no date or phone.
    assert not re.search(r"[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}", header)
    assert admin.phone not in body


def test_admin_header_messages_badge_counts_open_complaints():
    _clear_complaints()
    admin = make_user("admin")
    header = _block(_dashboard(admin), "data-admin-header")

    link = re.search(r"<a[^>]*data-header-messages[^>]*>.*?</a>", header, re.DOTALL)
    assert link is not None, "no messages link"
    assert 'href="/admin/complaints"' in link.group(0)
    assert _badge(header, "open-complaints").count("hidden") == 1
    assert _badge_text(header, "open-complaints") == ""

    make_complaint(status="open", subject="شکایت باز")
    make_complaint(status="resolved", subject="شکایت بسته")

    body = _dashboard(admin)
    header = _block(body, "data-admin-header")
    badge = _badge(header, "open-complaints")
    assert "hidden" not in badge
    assert _badge_text(header, "open-complaints").translate(PERSIAN_DIGITS) == "1"

    # The label names what is counted: open complaints, not unread messages.
    link = re.search(r"<a[^>]*data-header-messages[^>]*>", header)
    assert "شکایت باز" in link.group(0)
    assert "پیام خوانده" not in header


def test_admin_header_bell_badge_counts_pending_documents():
    admin = make_user("admin")
    header = _block(_dashboard(admin), "data-admin-header")

    bell = re.search(r"<a[^>]*data-notification-bell[^>]*>.*?</a>", header, re.DOTALL)
    assert bell is not None
    assert 'href="/admin/documents"' in bell.group(0)
    before = int(
        re.search(r'data-notification-count="(\d+)"', bell.group(0)).group(1)
    )
    # The badge is capped at «۹+» above nine; the exact count is in the attribute.
    expected_badge = "۹+" if before > 9 else (to_persian(before) if before else "")
    assert _badge_text(header, "pending-documents") == expected_badge

    driver = make_user("driver")
    make_document(driver, "license", "pending")

    body = _dashboard(admin)
    header = _block(body, "data-admin-header")
    bell = re.search(r"<a[^>]*data-notification-bell[^>]*>", header)
    assert int(re.search(r'data-notification-count="(\d+)"', bell.group(0)).group(1)) == before + 1
    expected_after = "۹+" if before + 1 > 9 else to_persian(before + 1)
    assert _badge_text(header, "pending-documents") == expected_after
    assert "مدرک در انتظار بررسی" in bell.group(0)


def test_admin_header_badges_hidden_at_zero(monkeypatch):
    from app.pages import admin_dashboard as page

    monkeypatch.setattr(
        page,
        "admin_dashboard",
        lambda db, *, now=None: _summary(pending_documents=0, open_complaints=0),
    )
    header = _block(_dashboard(make_user("admin")), "data-admin-header")

    for kind in ("open-complaints", "pending-documents"):
        badge = _badge(header, kind)
        assert "hidden" in badge, kind
        assert _badge_text(header, kind) == ""

    bell = re.search(r"<a[^>]*data-notification-bell[^>]*>", header)
    assert 'data-notification-count="0"' in bell.group(0)
    assert "aria-label=\"اعلان‌ها\"" in bell.group(0)


def test_header_badges_cap_at_nine_plus(monkeypatch):
    from app.pages import admin_dashboard as page

    monkeypatch.setattr(
        page,
        "admin_dashboard",
        lambda db, *, now=None: _summary(pending_documents=12, open_complaints=10),
    )
    header = _block(_dashboard(make_user("admin")), "data-admin-header")

    # SPEC §8: counts above nine render «۹+».
    assert _badge_text(header, "pending-documents") == "۹+"
    assert _badge_text(header, "open-complaints") == "۹+"


# --------------------------------------------------------------------------- #
# Stats, growth and sparklines
# --------------------------------------------------------------------------- #


def test_stats_row_has_four_cards_with_growth_and_sparkline():
    body = _dashboard(make_user("admin"))

    assert "data-stats-row" in body
    assert body.count('data-stat="') == 4
    for key in ("income", "total_cargos", "active_drivers", "shippers"):
        assert f'data-stat="{key}"' in body, key
        card = _stat_card(body, key)
        assert "data-growth=" in card, key
        assert "data-sparkline=" in card, key

    for label in ("درآمد کل", "کل بارها", "رانندگان فعال", "صاحبان بار"):
        assert label in body, label
    for caption in (
        "ارزش ناخالص بارهای تحویل‌شده",
        "همه وضعیت‌ها",
        "تأییدشده",
        "ثبت‌نام‌شده",
    ):
        assert caption in body, caption

    stats = _block(body, "data-stats-row")
    assert "grid-cols-2" in stats and "lg:grid-cols-4" in stats

    for key in ("income", "total_cargos"):
        card = _stat_card(body, key)
        assert 'data-growth="unavailable"' in card, key
        assert "بدون مقایسه" in card, key
        assert 'data-sparkline="unavailable"' in card, key
        assert "بدون داده تاریخی" in card, key

    # These two are the dated metrics: real growth (pinned in their own tests) or an
    # honest `unavailable` when the previous 30 days are empty — never a fake number.
    for key in ("active_drivers", "shippers"):
        card = _stat_card(body, key)
        assert re.search(r'data-growth="(up|down|flat|unavailable)"', card), key
        assert 'data-sparkline="series"' in card, key
        assert len(_sparkline_heights(card)) == 6, key


def test_income_is_delivered_sum_and_growth_unavailable():
    admin = make_user("admin")
    before = _stat_amount(_dashboard(admin), "income")

    driver = make_user("driver")
    cargo = make_cargo(price=4_000_000.0)
    make_booking(driver, cargo, status="completed")

    body = _dashboard(admin)
    assert _stat_amount(body, "income") == before + 4_000_000
    assert "٪" not in _stat_card(body, "income")

    # A cargo without a completed booking is not income.
    make_cargo(price=9_000_000.0)
    assert _stat_amount(_dashboard(admin), "income") == before + 4_000_000

    # A duplicated completed row must not double-count (correlated EXISTS).
    make_booking(driver, cargo, status="completed")
    body = _dashboard(admin)
    assert _stat_amount(body, "income") == before + 4_000_000


def test_total_cargos_and_role_counts_are_real():
    admin = make_user("admin")
    body = _dashboard(admin)
    cargos_before = _stat_number(body, "total_cargos")
    shippers_before = _stat_number(body, "shippers")
    assert 'data-growth="unavailable"' in _stat_card(body, "total_cargos")

    shipper = make_user("shipper")
    make_cargo(shipper)

    body = _dashboard(admin)
    assert _stat_number(body, "total_cargos") == cargos_before + 1
    assert _stat_number(body, "shippers") == shippers_before + 1

    for role in ("driver", "shipper", "carrier", "admin"):
        make_user(role)

    db = SessionLocal()
    try:
        summary = admin_dashboard(db)
    finally:
        db.close()
    roles = summary.stats.users_by_role
    assert {"driver", "shipper", "carrier", "admin"} <= set(roles)
    assert all(isinstance(count, int) and count >= 1 for count in roles.values())


def test_active_drivers_counts_only_verified():
    """The real growth maths of this card is pinned in test_driver_growth_uses_reviewed_at."""

    admin = make_user("admin")
    body = _dashboard(admin)
    before = _stat_number(body, "active_drivers")
    assert 'data-sparkline="series"' in _stat_card(body, "active_drivers")

    make_verified_driver()
    body = _dashboard(admin)
    assert _stat_number(body, "active_drivers") == before + 1

    # One approved document is not enough.
    unverified = make_user("driver")
    make_document(unverified, "license", "approved")
    assert _stat_number(_dashboard(admin), "active_drivers") == before + 1


def test_growth_maths_is_exact_and_never_divides_by_zero():
    from app.services.dashboard_service import _growth, _percent_change

    assert _percent_change(3, 2) == 50
    assert _percent_change(1, 2) == -50
    assert _percent_change(201, 200) == 1  # 0.5 rounds half up
    assert _percent_change(2, 2) == 0

    up = _growth(2, 1)
    assert (up.current, up.previous, up.percent, up.direction) == (2, 1, 100, "up")
    down = _growth(1, 2)
    assert (down.current, down.previous, down.percent, down.direction) == (
        1,
        2,
        -50,
        "down",
    )
    flat = _growth(4, 4)
    assert (flat.percent, flat.direction) == (0, "flat")

    # No history in the previous window: a neutral label, never "infinite growth".
    zero_previous = _growth(3, 0)
    assert (zero_previous.percent, zero_previous.direction) == (None, "unavailable")
    nothing = _growth(0, 0)
    assert (nothing.percent, nothing.direction) == (None, "flat")


def test_shipper_growth_counts_each_window_from_users_created_at():
    # Current window: 2020-01-16..2020-02-15; previous: 2019-12-17..2020-01-16.
    before = _summary_cards(_service_summary(NOW_GROWTH_UP))["shippers"].growth

    make_user("shipper", created_at=datetime(2020, 1, 20, 10, 0))
    make_user("shipper", created_at=datetime(2020, 1, 25, 10, 0))
    make_user("shipper", created_at=datetime(2019, 12, 20, 10, 0))
    # Outside both windows: it must not be counted anywhere.
    make_user("shipper", created_at=datetime(2020, 3, 20, 10, 0))

    after = _summary_cards(_service_summary(NOW_GROWTH_UP))["shippers"].growth
    assert (after.current, after.previous) == (
        before.current + 2,
        before.previous + 1,
    )
    if after.previous:
        from app.services.dashboard_service import _percent_change

        assert after.percent == _percent_change(after.current, after.previous)
        assert after.direction in ("up", "down", "flat")
    else:
        assert after.direction == "unavailable"


def test_shipper_growth_down_window_counts_previous_rows():
    # Current window: 2019-07-16..2019-08-15; previous: 2019-06-16..2019-07-16.
    before = _summary_cards(_service_summary(NOW_GROWTH_DOWN))["shippers"].growth

    make_user("shipper", created_at=datetime(2019, 7, 20, 10, 0))
    for day in (25, 28):
        make_user("shipper", created_at=datetime(2019, 6, day, 10, 0))

    after = _summary_cards(_service_summary(NOW_GROWTH_DOWN))["shippers"].growth
    assert (after.current, after.previous) == (
        before.current + 1,
        before.previous + 2,
    )


def test_shipper_growth_windows_move_with_the_clock():
    # The same rows land in the current window at one clock and in the previous
    # window 30 days later: the windows are half-open and anchored on ``now``.
    make_user("shipper", created_at=datetime(2019, 2, 20, 10, 0))

    early = _summary_cards(_service_summary(NOW_GROWTH_ZERO))["shippers"].growth
    assert early.current >= 1

    later = _summary_cards(_service_summary(datetime(2019, 3, 30, 12, 0, tzinfo=TEHRAN_TZ)))[
        "shippers"
    ].growth
    assert later.previous >= early.current


def test_driver_growth_uses_reviewed_at():
    # Current window: 2021-11-10..2021-12-10; previous: 2021-10-11..2021-11-10.
    before = _summary_cards(_service_summary(NOW_DRIVER_GROWTH))["active_drivers"].growth

    for reviewed_at in (datetime(2021, 11, 20, 10, 0), datetime(2021, 11, 25, 10, 0)):
        driver = make_user("driver")
        for doc_type in ("license", "national_id"):
            make_document(driver, doc_type, "approved", reviewed_at=reviewed_at)
    older = make_user("driver")
    for doc_type in ("license", "national_id"):
        make_document(older, doc_type, "approved", reviewed_at=datetime(2021, 10, 20, 10, 0))

    after = _summary_cards(_service_summary(NOW_DRIVER_GROWTH))["active_drivers"].growth
    assert (after.current, after.previous) == (
        before.current + 2,
        before.previous + 1,
    )
    # The verification instant is MAX(reviewed_at) over the two approved documents.
    assert after.previous > 0


def test_growth_chip_renders_percentage_and_screen_reader_text(monkeypatch):
    from app.pages import admin_dashboard as page

    summary = _summary(
        cards=[
            StatCard(key="income", growth=Growth(0, 0, None, "unavailable"), sparkline=None),
            StatCard(key="total_cargos", growth=Growth(0, 0, None, "unavailable"), sparkline=None),
            StatCard(key="active_drivers", growth=Growth(1, 2, -50, "down"), sparkline=(1,) * 6),
            StatCard(key="shippers", growth=Growth(2, 1, 100, "up"), sparkline=(1,) * 6),
        ]
    )
    monkeypatch.setattr(page, "admin_dashboard", lambda db, *, now=None: summary)
    body = _dashboard(make_user("admin"))

    up_card = _stat_card(body, "shippers")
    assert 'data-growth="up"' in up_card
    assert "۱۰۰٪+" in up_card
    assert "نسبت به ۳۰ روز قبل: ۱۰۰٪ افزایش" in up_card
    assert 'data-growth-current="2"' in up_card
    assert 'data-growth-previous="1"' in up_card
    assert "↗" in up_card
    assert "bg-emerald-50" in up_card

    down_card = _stat_card(body, "active_drivers")
    assert 'data-growth="down"' in down_card
    assert "۵۰٪−" in down_card
    assert "کاهش" in down_card
    assert "↘" in down_card
    assert "bg-red-50" in down_card
    assert "data-growth-current" not in _stat_card(body, "income")
    assert 'data-growth="unavailable"' in _stat_card(body, "income")

    # The mockup's literals never appear.
    for literal in ("۱۲٪", "۸٪", "۶٪", "۱۰٪"):
        assert literal not in body, literal


# --------------------------------------------------------------------------- #
# Six-month chart
# --------------------------------------------------------------------------- #


def test_months_chart_has_six_jalali_months(monkeypatch):
    body = _dashboard_at(make_user("admin"), NOW_MONTHS, monkeypatch)

    assert "data-months-chart" in body
    assert "روند فعالیت‌ها در ۶ ماه اخیر" in body
    assert body.count('data-month="') == 6

    positions = []
    for label in MONTH_LABELS:
        group = _month_group(body, label)
        assert label in group, label
        assert group.count("data-month-bookings") == 1
        assert group.count("data-month-users") == 1
        positions.append(body.index(f'data-month="{label}"'))
    assert positions == sorted(positions)

    legend = _block(body, "data-months-chart")
    assert "رزروها" in legend
    assert "کاربران جدید" in legend


def test_months_chart_counts_per_month(monkeypatch):
    admin = make_user("admin")
    body = _dashboard_at(admin, NOW_MONTHS, monkeypatch)
    before_bookings = _months_total(body, "bookings")
    before_users = _months_total(body, "users")
    aban_before = _month_cell(body, "آبان", "bookings")
    mehr_before = _month_cell(body, "مهر", "users")

    # 2019-11-06 → آبان (1398/08); 2019-10-07 → مهر (1398/07).
    make_booking(
        make_user("driver"), make_cargo(), created_at=datetime(2019, 11, 6, 10, 0)
    )
    make_user("shipper", created_at=datetime(2019, 10, 7, 10, 0))

    body = _dashboard_at(admin, NOW_MONTHS, monkeypatch)
    assert _months_total(body, "bookings") == before_bookings + 1
    assert _month_cell(body, "آبان", "bookings") == aban_before + 1
    assert _months_total(body, "users") == before_users + 1
    assert _month_cell(body, "مهر", "users") == mehr_before + 1


def test_months_chart_excludes_rows_outside_the_window(monkeypatch):
    admin = make_user("admin")
    body = _dashboard_at(admin, NOW_MONTHS, monkeypatch)
    bookings_before = _months_total(body, "bookings")
    users_before = _months_total(body, "users")

    # 2019-06-15 → خرداد (1398/03), one month before شهریور.
    make_booking(
        make_user("driver"), make_cargo(), created_at=datetime(2019, 6, 15, 10, 0)
    )
    make_user("shipper", created_at=datetime(2019, 6, 15, 10, 0))
    # A cargo has no created_at, so it cannot be charted at all.
    make_cargo()

    body = _dashboard_at(admin, NOW_MONTHS, monkeypatch)
    assert _months_total(body, "bookings") == bookings_before
    assert _months_total(body, "users") == users_before
    assert 'data-month="خرداد"' not in body


def test_months_chart_zero_state(monkeypatch):
    body = _dashboard_at(make_user("admin"), NOW_MONTHS_EMPTY, monkeypatch)

    assert "data-months-empty" in body
    assert "در شش ماه گذشته فعالیتی ثبت نشده است." in body
    assert "data-months-plot" not in body
    assert body.count('data-month-row="') == 6
    assert _months_total(body, "bookings") == 0
    assert _months_total(body, "users") == 0


def test_months_chart_is_css_only_and_accessible(monkeypatch):
    make_booking(make_user("driver"), make_cargo(), created_at=datetime(2019, 11, 6, 10, 0))
    body = _dashboard_at(make_user("admin"), NOW_MONTHS, monkeypatch)

    assert "<canvas" not in body
    assert "chart.js" not in body.lower()
    assert "chart.min.js" not in body.lower()

    plot = re.search(r"<div[^>]*data-months-plot[^>]*>", body)
    assert plot is not None
    assert 'tabindex="0"' in plot.group(0)
    assert "aria-label" in plot.group(0)

    group = _month_group(body, "آبان")
    assert 'aria-hidden="true"' in group
    assert "data-months-table" in body
    assert "data-months-total" in body


# --------------------------------------------------------------------------- #
# System-status donut
# --------------------------------------------------------------------------- #


def test_status_donut_splits_users_with_precedence():
    db = SessionLocal()
    try:
        before = admin_dashboard(db).status_split
    finally:
        db.close()

    make_user("carrier", is_active=False)
    pending_driver = make_user("driver")
    make_document(pending_driver, "license", "pending")

    db = SessionLocal()
    try:
        after = admin_dashboard(db).status_split
    finally:
        db.close()

    assert after.inactive == before.inactive + 1
    assert after.pending == before.pending + 1
    assert after.active == before.active
    assert after.total == before.total + 2
    assert after.active + after.inactive + after.pending == after.total


def test_status_donut_percentages_sum_to_total():
    make_user("carrier", is_active=False)
    pending_driver = make_user("driver")
    make_document(pending_driver, "national_id", "pending")

    body = _dashboard(make_user("admin"))
    total = int(
        re.search(r"<span[^>]*data-donut-total[^>]*>\s*([^<]*?)\s*</span>", body)
        .group(1)
        .translate(PERSIAN_DIGITS)
    )
    counts = {
        key: _segment(body, key, "count")
        for key in ("active", "inactive", "pending")
    }
    percents = {
        key: _segment(body, key, "percent")
        for key in ("active", "inactive", "pending")
    }

    assert sum(counts.values()) == total
    assert abs(sum(percents.values()) - 100) <= 1
    assert counts["inactive"] >= 1

    for label, key in (("فعال", "active"), ("غیرفعال", "inactive"), ("در انتظار", "pending")):
        row = _block(body, f'data-status-segment="{key}"')
        assert label in row, key

    donut = re.search(r"<svg[^>]*data-donut[^>]*>", body)
    assert donut is not None
    assert 'aria-hidden="true"' in donut.group(0)
    assert body.count('data-donut-arc="') == 3
    assert "کاربر" in body


def test_status_donut_empty_state(monkeypatch):
    from app.pages import admin_dashboard as page

    monkeypatch.setattr(
        page,
        "admin_dashboard",
        lambda db, *, now=None: _summary(status_split=StatusSplit(0, 0, 0, 0)),
    )
    body = _dashboard(make_user("admin"))

    assert "data-users-empty" in body
    assert "کاربری ثبت نشده است." in body
    assert body.count('data-donut-arc="') == 0


# --------------------------------------------------------------------------- #
# Activity feed
# --------------------------------------------------------------------------- #


def test_activity_feed_shows_five_newest_with_labels():
    _clear_system_logs()
    actor = make_user("admin", name="مدیر کل")
    logs = [
        make_system_log(
            action=action,
            entity_type=entity,
            entity_id=index + 1,
            message=message,
            created_at=datetime(2027, 6, 1, 10, index),
            actor=None if index == 5 else actor,
        )
        for index, (action, entity, message) in enumerate(
            (
                ("document.approved", "driver", None),
                ("document.rejected", "driver", "مدرک ناخوانا بود"),
                ("user.registered", "user", None),
                ("cargo.created", "cargo", None),
                ("booking.completed", "booking", None),
                ("complaint.created", "complaint", "<b>ورودی خطرناک</b>"),
            )
        )
    ]

    body = _dashboard(make_user("admin"))
    assert "data-recent-activities" in body
    assert "آخرین فعالیت‌ها" in body
    assert body.count("data-activity-row=") == 5

    newest = logs[-5:]
    positions = []
    for log in reversed(newest):
        assert f'data-activity-row="{log.id}"' in body, log.id
        positions.append(body.index(f'data-activity-row="{log.id}"'))
    assert positions == sorted(positions), "activities are not newest-first"
    assert f'data-activity-row="{logs[0].id}"' not in body

    row = _block(body, f'data-activity-row="{logs[-1].id}"')
    assert "ثبت شکایت" in row
    assert "شکایت" in row  # entity label
    assert "سامانه" in row  # actor_id is NULL for the last row
    assert "&lt;b&gt;ورودی خطرناک&lt;/b&gt;" in row
    assert "<b>ورودی خطرناک</b>" not in row
    assert re.search(r"<time[^>]*datetime=", row)
    assert "همین حالا" in row

    rejected_row = _block(body, f'data-activity-row="{logs[1].id}"')
    assert "رد مدرک" in rejected_row
    assert "مدیر کل" in rejected_row
    assert "مدرک ناخوانا بود" in rejected_row


def test_relative_time_buckets():
    from app.pages.admin_dashboard import relative_time

    now = NOW_RELATIVE
    assert relative_time(datetime(2022, 5, 20, 8, 29, 30), now) == "همین حالا"
    assert relative_time(datetime(2022, 5, 20, 8, 25), now) == "۵ دقیقه پیش"
    assert relative_time(datetime(2022, 5, 20, 4, 30), now) == "۴ ساعت پیش"
    assert relative_time(datetime(2022, 5, 18, 8, 30), now) == "۲ روز پیش"
    assert relative_time(datetime(2022, 6, 1, 8, 30), now) == "همین حالا"  # future clamps
    older = relative_time(datetime(2022, 4, 1, 8, 30), now)
    assert re.fullmatch(r"[۰-۹]{4}/[۰-۹]{2}/[۰-۹]{2}", older), older


def test_activity_feed_relative_time_and_empty_state(monkeypatch):
    from app.pages import admin_dashboard as page

    _clear_system_logs()
    make_system_log(
        action="cargo.created",
        created_at=datetime(2022, 5, 20, 8, 25),
    )

    body = _dashboard_at(make_user("admin"), NOW_RELATIVE, monkeypatch)
    row = _block(body, "data-activity-row=")
    assert "۵ دقیقه پیش" in row
    assert "ثبت بار" in row
    assert 'datetime="2022-05-20T08:25:00"' in row

    monkeypatch.setattr(
        page, "admin_dashboard", lambda db, *, now=None: _summary(activities=[])
    )
    body = _dashboard(make_user("admin"))
    assert "data-activities-empty" in body
    assert "فعالیتی ثبت نشده است." in body
    assert "data-activity-row=" not in body
    assert 'href="/admin/activity"' in body
    assert 'data-future-route="/admin/activity"' not in body


# --------------------------------------------------------------------------- #
# Quick management
# --------------------------------------------------------------------------- #


def test_quick_management_has_six_tiles_two_real():
    body = _dashboard(make_user("admin"))
    section = _block(body, "data-quick-management")

    assert "مدیریت سریع" in section
    assert section.count('data-quick-action="') == 6

    expected = [
        ("documents", "بررسی مدارک", "/admin/documents"),
        ("cargos", "مدیریت بارها", "/cargos?status=all"),
        ("users", "مدیریت کاربران", "/admin/users"),
        ("drivers", "مدیریت رانندگان", "/admin/drivers"),
        ("companies", "مدیریت شرکت‌ها", "/admin/companies"),
        ("reports", "گزارش‌ها", "/admin/reports"),
    ]
    for key, label, href in expected:
        tile = re.search(rf"<a[^>]*data-quick-action=\"{key}\"[^>]*>.*?</a>", section, re.DOTALL)
        assert tile is not None, key
        assert label in tile.group(0), key
        assert f'href="{href}"' in tile.group(0), key
        assert "data-future-route" not in tile.group(0), key


def test_quick_management_documents_badge():
    admin = make_user("admin")
    body = _dashboard(admin)
    section = _block(body, "data-quick-management")
    tile = re.search(r"<a[^>]*data-quick-action=\"documents\"[^>]*>", section).group(0)
    before = int(re.search(r'data-quick-count="(\d+)"', tile).group(1))

    driver = make_user("driver")
    make_document(driver, "license", "pending")

    section = _block(_dashboard(admin), "data-quick-management")
    tile = re.search(r"<a[^>]*data-quick-action=\"documents\"[^>]*>", section).group(0)
    assert int(re.search(r'data-quick-count="(\d+)"', tile).group(1)) == before + 1
    assert "data-quick-badge" in section
    assert "بارهای در انتظار تایید" not in section


# --------------------------------------------------------------------------- #
# Footer
# --------------------------------------------------------------------------- #


def test_footer_shows_version_date_time_health_and_support(monkeypatch):
    from app.config import settings
    from app.pages.dashboard import format_jalali, to_persian

    body = _dashboard_at(make_user("admin"), NOW_FOOTER, monkeypatch)
    footer = _block(body, "data-admin-footer")

    assert "data-admin-status-bar" not in body

    version = re.search(r"<span[^>]*data-app-version[^>]*>\s*([^<]*?)\s*</span>", footer)
    assert version is not None
    assert version.group(1) == to_persian(settings.APP_VERSION)
    assert "نسخه برنامه" in footer

    date = re.search(r"<span[^>]*data-footer-date[^>]*>\s*([^<]*?)\s*</span>", footer)
    assert date is not None
    assert date.group(1) == format_jalali(datetime(2022, 9, 1, 9, 5))

    time = re.search(r"<span[^>]*data-footer-time[^>]*>\s*([^<]*?)\s*</span>", footer)
    assert time is not None
    assert time.group(1) == "۰۹:۰۵"
    assert "زمان نمایش صفحه" in footer

    assert 'data-system-status="online"' in footer
    assert "وضعیت سامانه: آنلاین" in footer
    assert 'href="/health"' in footer
    assert "بررسی سلامت" in footer

    support = re.search(r"<a[^>]*data-cta=\"support\"[^>]*>", footer)
    assert support is not None
    assert 'href="#"' in support.group(0)
    assert 'data-future-route="/support/live"' in support.group(0)
    assert "پشتیبانی آنلاین" in footer

    # No live clock: the page carries no inline script of its own.
    scripts = re.findall(r"<script[^>]+src=", body, re.IGNORECASE)
    assert len(scripts) == 1, scripts


# --------------------------------------------------------------------------- #
# v1 read models (SPEC Q1 = A: data kept, not rendered)
# --------------------------------------------------------------------------- #


def test_complaints_read_model_kept_but_not_rendered():
    _clear_complaints()
    reporter = make_user("shipper", name="گزارش‌دهنده")
    rows = [
        make_complaint(
            subject=f"شکایت {index}",
            severity=("low", "medium", "high")[index % 3],
            created_at=datetime(2026, 1, 5 + index, 10, 0),
            user=reporter,
        )
        for index in range(6)
    ]

    summary = _service_summary()
    assert len(summary.complaints) == 5
    assert [row.id for row in summary.complaints] == [row.id for row in reversed(rows[1:])]
    assert summary.complaints[0].severity == "high"
    assert summary.complaints[0].complainant == "گزارش‌دهنده"
    assert summary.open_complaints == 6

    body = _dashboard(make_user("admin"))
    assert "data-recent-complaints" not in body
    assert "data-complaint-row=" not in body
    assert reporter.phone not in body


def test_recent_cargos_read_model_kept_but_not_rendered():
    shipper = make_user("shipper", name="صاحب بار")
    driver = make_user("driver")

    in_transit = make_cargo(shipper, title="بار در راه", status="booked")
    make_booking(driver, in_transit, status="confirmed")
    delivered = make_cargo(shipper, title="بار تحویل‌شده", status="booked")
    make_booking(driver, delivered, status="completed")
    sixth = make_cargo(shipper, title="بار ششم")

    summary = _service_summary()
    assert len(summary.recent_cargos) == 5
    buckets = {cargo.id: cargo.bucket for cargo in summary.recent_cargos}
    assert buckets[sixth.id] == "waiting"
    assert buckets[delivered.id] == "delivered"

    body = _dashboard(make_user("admin"))
    assert "data-recent-cargos" not in body
    assert "data-cargo-row=" not in body


# --------------------------------------------------------------------------- #
# Isolation and privacy
# --------------------------------------------------------------------------- #


def test_admin_dashboard_isolated_from_other_roles():
    admin = _dashboard(make_user("admin"))
    assert "data-sidebar" in admin
    assert "data-stats-row" in admin
    assert "data-admin-header" in admin
    assert "data-admin-footer" in admin
    assert "data-months-chart" in admin
    assert "data-status-donut" in admin
    assert "data-wallet-card" not in admin
    assert "data-bottom-nav" not in admin
    assert "data-quick-link" not in admin
    assert "data-quick-links" not in admin
    assert "مدیریت ناوگان" not in admin

    # Phase 6: the carrier has its own company panel (SPEC-carrier-panel C1).
    carrier = _dashboard(make_user("carrier"))
    assert "data-sidebar" in carrier
    assert "data-carrier-header" in carrier
    assert "data-stats-row" not in carrier
    assert "data-month-chart" not in carrier
    assert "data-admin-footer" not in carrier
    assert "ترکیب ناوگان" in carrier

    driver = _dashboard(make_user("driver"))
    assert "data-wallet-card" in driver
    assert "data-admin-header" not in driver

    shipper = _dashboard(make_user("shipper"))
    assert "data-shipper-header" in shipper
    assert "data-admin-header" not in shipper

    from app.main import app

    anonymous = TestClient(app, follow_redirects=True).get("/dashboard")
    assert anonymous.status_code == 200
    assert "به باربر هوشمند خوش آمدید." in anonymous.text
    assert "data-sidebar" not in anonymous.text
    assert "data-stats-row" not in anonymous.text


def test_admin_dashboard_has_no_pii_or_secrets():
    admin = make_user("admin")
    driver = make_user(
        "driver",
        name="راننده محرمانه",
        national_id=new_national_id(),
        license_number=new_license_number(),
        plate_number="۱۲ ب ۳۴۵ ایران ۶۷",
    )
    make_system_log(action="document.approved", actor=admin)

    body = _dashboard(admin)

    assert admin.phone not in body
    assert driver.phone not in body
    assert driver.national_id not in body
    assert driver.license_number not in body
    assert driver.plate_number not in body
    assert "dev-admin-code" not in body
    assert "test-admin-code" not in body
    assert 'data-quick-link="admin-documents"' not in body
    assert "مدیریت ناوگان" not in body
    assert "|safe" not in body
