"""Admin reports page and CSV downloads (SPEC A.6, D7)."""

from __future__ import annotations

import csv
import io

from fastapi import APIRouter, Depends, Request
from fastapi.responses import Response
from sqlalchemy.orm import Session

from app.auth.permissions import require_permission
from app.database import get_db
from app.models import Cargo, Invoice, SystemLog, User, WalletTransaction
from app.pages import render
from app.pages.dashboard import format_toman, to_persian
from app.services import finance_service

router = APIRouter(tags=["pages"])

TRANSACTION_HEADER = [
    "شناسه",
    "کاربر",
    "نقش",
    "نوع",
    "مبلغ (تومان)",
    "مرجع",
    "وضعیت",
    "تاریخ",
]
CARGO_HEADER = [
    "شناسه",
    "عنوان بار",
    "مبدأ",
    "مقصد",
    "وزن (کیلوگرم)",
    "کرایه (تومان)",
    "وضعیت",
    "صاحب بار",
    "تاریخ ثبت",
]
ACTIVITY_HEADER = [
    "شناسه",
    "زمان",
    "کاربر",
    "عملیات",
    "نوع موجودیت",
    "شناسهٔ موجودیت",
    "پیام",
]


def _csv_response(filename: str, header: list[str], rows: list[list[str]]) -> Response:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(header)
    writer.writerows(rows)
    # BOM so Excel opens Persian columns correctly (SPEC D7).
    payload = b"\xef\xbb\xbf" + buffer.getvalue().encode("utf-8")
    return Response(
        content=payload,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/admin/reports")
def admin_reports_page(
    request: Request,
    user: User = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
):
    money = finance_service.stats(db)
    return render(
        request,
        "admin/reports.html",
        user,
        active_key="reports",
        counts={
            "transactions": to_persian(db.query(WalletTransaction).count()),
            "invoices": to_persian(db.query(Invoice).count()),
            "cargos": to_persian(db.query(Cargo).count()),
            "activity": to_persian(db.query(SystemLog).count()),
            "users": to_persian(db.query(User).count()),
        },
        money={
            "freight": format_toman(money["freight"]),
            "settled": format_toman(money["settled"]),
            "pending": format_toman(money["pending"]),
        },
    )


@router.get("/admin/reports/transactions.csv")
def transactions_csv(
    user: User = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
):
    return _csv_response(
        "wallet-transactions.csv",
        TRANSACTION_HEADER,
        finance_service.transaction_csv_rows(db),
    )


@router.get("/admin/reports/cargos.csv")
def cargos_csv(
    user: User = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
):
    return _csv_response(
        "cargos.csv", CARGO_HEADER, finance_service.cargo_csv_rows(db)
    )


@router.get("/admin/reports/activity.csv")
def activity_csv(
    user: User = Depends(require_permission("report:read")),
    db: Session = Depends(get_db),
):
    return _csv_response(
        "activity-log.csv", ACTIVITY_HEADER, finance_service.activity_csv_rows(db)
    )
