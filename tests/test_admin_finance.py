"""Admin finance and reports (SPEC A.6; PLAN phase 5).

Written before the implementation (TDD). The page contract is
``docs/SPEC-finance-reports.md`` §4.
"""

from __future__ import annotations

import csv
import io
import re
from datetime import datetime

import pytest
from sqlalchemy import func

from app.database import SessionLocal
from app.models import (
    Booking,
    Cargo,
    Invoice,
    SystemLog,
    User,
    WalletTransaction,
)
from tests.support import (
    client_for,
    make_cargo,
    make_invoice,
    make_user,
    make_wallet_transaction,
    new_phone,
)

PERSIAN_DIGITS = str.maketrans("۰۱۲۳۴۵۶۷۸۹", "0123456789")

_OPEN_SESSIONS: list = []


@pytest.fixture(autouse=True)
def _close_open_sessions():
    yield
    for session in _OPEN_SESSIONS:
        session.close()
    _OPEN_SESSIONS.clear()


def _session():
    session = SessionLocal()
    _OPEN_SESSIONS.append(session)
    return session


def _block(body: str, selector: str) -> str:
    match = re.search(
        rf"<(\w+)[^>]*{re.escape(selector)}[^>]*>.*?</\1>", body, re.DOTALL
    )
    assert match is not None, f"no element for {selector}"
    return match.group(0)


def _stat(body: str, key: str) -> int:
    match = re.search(
        rf'data-finance-stat="{key}"[^>]*>\s*([^<]*?)\s*<', body
    )
    assert match is not None, key
    text = match.group(1).replace("تومان", "").replace("٬", "").replace(",", "")
    return int(text.strip().translate(PERSIAN_DIGITS))


def _row_ids(body: str, kind: str) -> list[int]:
    return [int(v) for v in re.findall(rf'data-{kind}-row="(\d+)"', body)]


def _finance(admin: User, **params) -> str:
    response = client_for(admin).get("/admin/finance", params=params)
    assert response.status_code == 200, response.status_code
    return response.text


# --------------------------------------------------------------------------- #
# Access
# --------------------------------------------------------------------------- #


def test_finance_page_forbidden_for_driver_and_login_for_guest():
    driver = make_user("driver")
    assert (
        client_for(driver).get("/admin/finance", follow_redirects=False).status_code
        == 403
    )
    assert (
        client_for().get("/admin/finance", follow_redirects=False).status_code == 303
    )


def test_reports_page_forbidden_for_shipper():
    shipper = make_user("shipper")
    assert (
        client_for(shipper).get("/admin/reports", follow_redirects=False).status_code
        == 403
    )


# --------------------------------------------------------------------------- #
# Finance page and KPIs
# --------------------------------------------------------------------------- #


def test_finance_page_renders_kpis_from_the_database():
    admin = make_user("admin")
    body = _finance(admin)
    assert "data-admin-finance" in body
    assert "مدیریت مالی" in body
    assert "data-finance-chart" in body
    assert body.count("data-finance-month=") == 6

    driver = make_user("driver")
    shipper = make_user("shipper")
    cargo = make_cargo(shipper, price=3_000_000.0, status="booked")
    from tests.support import make_booking

    make_booking(driver, cargo, status="completed")
    make_wallet_transaction(driver, tx_type="withdraw", amount=400_000, status="pending")
    make_invoice(shipper, cargo, amount=3_000_000, status="paid")

    body = _finance(admin)
    db = SessionLocal()
    try:
        freight = (
            db.query(func.coalesce(func.sum(Cargo.price), 0))
            .join(Booking, Booking.cargo_id == Cargo.id)
            .filter(Booking.status == "completed")
            .scalar()
            or 0
        )
        settled = (
            db.query(func.coalesce(func.sum(WalletTransaction.amount), 0))
            .filter(
                WalletTransaction.tx_type == "withdraw",
                WalletTransaction.status == "completed",
            )
            .scalar()
            or 0
        )
        pending = (
            db.query(func.coalesce(func.sum(WalletTransaction.amount), 0))
            .filter(
                WalletTransaction.tx_type == "withdraw",
                WalletTransaction.status == "pending",
            )
            .scalar()
            or 0
        )
        balance = (
            db.query(func.coalesce(func.sum(User.wallet_balance), 0)).scalar() or 0
        )
    finally:
        db.close()

    assert _stat(body, "freight") == int(freight)
    assert _stat(body, "settled") == int(settled)
    assert _stat(body, "pending") == int(pending)
    assert _stat(body, "balance") == int(balance)


def test_transaction_filters_and_search():
    admin = make_user("admin")
    driver = make_user("driver", name="رانندهٔ کیف پول")
    credit = make_wallet_transaction(
        driver, tx_type="credit", amount=900_000, reference="TRP-FILTER-1"
    )
    withdraw = make_wallet_transaction(
        driver, tx_type="withdraw", amount=500_000, status="pending", reference="WD-FILTER-2"
    )

    body = _finance(admin, q="TRP-FILTER-1")
    assert credit.id in _row_ids(body, "tx")
    assert withdraw.id not in _row_ids(body, "tx")

    body = _finance(admin, q=driver.phone)
    assert credit.id in _row_ids(body, "tx")

    body = _finance(admin, tx_type="withdraw")
    assert withdraw.id in _row_ids(body, "tx")
    assert credit.id not in _row_ids(body, "tx")

    body = _finance(admin, status="pending")
    assert withdraw.id in _row_ids(body, "tx")
    assert credit.id not in _row_ids(body, "tx")

    body = _finance(admin, date_from="2000-01-01", date_to="2000-01-02")
    assert credit.id not in _row_ids(body, "tx")


def test_reversed_date_range_is_422():
    admin = make_user("admin")
    response = client_for(admin).get(
        "/admin/finance", params={"date_from": "2026-05-01", "date_to": "2026-04-01"}
    )
    assert response.status_code == 422
    assert "بازهٔ تاریخ" in response.text


def test_bad_date_format_is_422():
    admin = make_user("admin")
    response = client_for(admin).get("/admin/finance", params={"date_from": "not-a-date"})
    assert response.status_code == 422


def test_empty_state_and_no_fake_rows():
    admin = make_user("admin")
    response = client_for(admin).get(
        "/admin/finance",
        params={"date_from": "1990-01-01", "date_to": "1990-01-02"},
    )
    assert response.status_code == 200
    assert 'data-finance-empty="1"' in response.text
    assert "تراکنش مالی ثبت نشده است" in response.text
    assert 'data-tx-row="' not in response.text


# --------------------------------------------------------------------------- #
# Payout settlement
# --------------------------------------------------------------------------- #


def test_settle_payout_updates_row_and_writes_audit():
    admin = make_user("admin")
    driver = make_user("driver")
    row = make_wallet_transaction(
        driver, tx_type="withdraw", amount=700_000, status="pending"
    )

    response = client_for(admin).post(
        f"/admin/finance/payouts/{row.id}/settle",
        data={"reference": "PAYA-TEST-123456"},
        follow_redirects=False,
    )
    assert response.status_code == 303

    db = SessionLocal()
    try:
        settled = db.get(WalletTransaction, row.id)
        assert settled.status == "completed"
        assert settled.reference == "PAYA-TEST-123456"
        logs = db.query(SystemLog).filter(SystemLog.action == "finance.payout_settled").all()
    finally:
        db.close()
    assert any(log.entity_id == row.id for log in logs)


def test_settle_twice_is_409_and_unknown_is_404():
    admin = make_user("admin")
    driver = make_user("driver")
    row = make_wallet_transaction(driver, tx_type="withdraw", status="pending")

    first = client_for(admin).post(
        f"/admin/finance/payouts/{row.id}/settle",
        data={"reference": "PAYA-DUP-000001"},
        follow_redirects=False,
    )
    assert first.status_code == 303

    second = client_for(admin).post(
        f"/admin/finance/payouts/{row.id}/settle",
        data={"reference": "PAYA-DUP-000002"},
        follow_redirects=False,
    )
    assert second.status_code == 409

    missing = client_for(admin).post(
        "/admin/finance/payouts/999999/settle",
        data={"reference": "PAYA-NONE-00003"},
        follow_redirects=False,
    )
    assert missing.status_code == 404


def test_settle_rejects_short_reference_and_credit_transaction():
    admin = make_user("admin")
    driver = make_user("driver")
    row = make_wallet_transaction(driver, tx_type="withdraw", status="pending")
    credit = make_wallet_transaction(driver, tx_type="credit", status="pending")

    short = client_for(admin).post(
        f"/admin/finance/payouts/{row.id}/settle",
        data={"reference": "123"},
        follow_redirects=False,
    )
    assert short.status_code == 422

    not_withdraw = client_for(admin).post(
        f"/admin/finance/payouts/{credit.id}/settle",
        data={"reference": "PAYA-WRONG-0001"},
        follow_redirects=False,
    )
    assert not_withdraw.status_code == 409


def test_invoices_table_and_status_filter():
    admin = make_user("admin")
    shipper = make_user("shipper", name="صاحب فاکتور")
    cargo = make_cargo(shipper, title="بار فاکتور")
    invoice = make_invoice(shipper, cargo, amount=4_200_000, status="unpaid")
    paid_cargo = make_cargo(shipper, title="بار پرداخت‌شده")
    paid = make_invoice(shipper, paid_cargo, amount=1_000_000, status="paid")

    body = _finance(admin)
    assert invoice.id in _row_ids(body, "invoice")
    assert paid.id in _row_ids(body, "invoice")
    assert invoice.invoice_number in body

    body = _finance(admin, invoice_status="paid")
    assert paid.id in _row_ids(body, "invoice")
    assert invoice.id not in _row_ids(body, "invoice")


# --------------------------------------------------------------------------- #
# Reports and CSV
# --------------------------------------------------------------------------- #


def test_reports_page_lists_downloads():
    admin = make_user("admin")
    body = client_for(admin).get("/admin/reports").text
    assert "data-admin-reports" in body
    for path in (
        "/admin/reports/transactions.csv",
        "/admin/reports/cargos.csv",
        "/admin/reports/activity.csv",
    ):
        assert f'href="{path}"' in body, path
    assert "گزارش‌ها" in body


def _csv_rows(response) -> list[list[str]]:
    assert "text/csv" in response.headers["content-type"]
    assert "attachment" in response.headers.get("content-disposition", "")
    text = response.content.decode("utf-8-sig")
    assert response.content.startswith(b"\xef\xbb\xbf"), "no BOM for Excel"
    return list(csv.reader(io.StringIO(text)))


def test_transactions_csv_matches_the_ledger():
    admin = make_user("admin")
    driver = make_user("driver")
    make_wallet_transaction(driver, amount=250_000, reference="TRP-CSV-000001")

    rows = _csv_rows(client_for(admin).get("/admin/reports/transactions.csv"))
    db = SessionLocal()
    try:
        count = db.query(WalletTransaction).count()
    finally:
        db.close()
    assert len(rows) == count + 1
    assert "شناسه" in rows[0]
    assert any("TRP-CSV-000001" in cell for row in rows for cell in row)


def test_cargos_and_activity_csv_match_the_database():
    admin = make_user("admin")
    make_cargo(make_user("shipper"), title="بار CSV")

    db = SessionLocal()
    try:
        cargos = db.query(Cargo).count()
        logs = db.query(SystemLog).count()
    finally:
        db.close()

    cargos_rows = _csv_rows(client_for(admin).get("/admin/reports/cargos.csv"))
    assert len(cargos_rows) == cargos + 1

    activity_rows = _csv_rows(client_for(admin).get("/admin/reports/activity.csv"))
    assert len(activity_rows) == logs + 1


def test_csv_requires_permission():
    driver = make_user("driver")
    response = client_for(driver).get(
        "/admin/reports/transactions.csv", follow_redirects=False
    )
    assert response.status_code == 403


# --------------------------------------------------------------------------- #
# Navigation
# --------------------------------------------------------------------------- #


def test_sidebar_finance_and_reports_links_are_real():
    body = client_for(make_user("admin")).get("/dashboard").text
    for key, route in (("finance", "/admin/finance"), ("reports", "/admin/reports")):
        item = re.search(rf'<a[^>]*data-nav-key="{key}".*?</a>', body, re.DOTALL).group(0)
        assert f'href="{route}"' in item, key
        assert "data-future-route" not in item, key


def test_quick_management_reports_tile_is_real():
    section = _block(
        client_for(make_user("admin")).get("/dashboard").text, "data-quick-management"
    )
    tile = re.search(
        r'<a[^>]*data-quick-action="reports"[^>]*>.*?</a>', section, re.DOTALL
    ).group(0)
    assert 'href="/admin/reports"' in tile
    assert "data-future-route" not in tile
