"""Admin finance page: ledger, invoices and payout settlement (SPEC A.6)."""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.permissions import require_permission
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, format_toman, to_persian
from app.services import finance_service
from app.services.errors import DomainError

router = APIRouter(tags=["pages"])

TYPE_OPTIONS = (
    ("", "همه انواع"),
    ("credit", finance_service.TX_TYPE_LABELS["credit"]),
    ("withdraw", finance_service.TX_TYPE_LABELS["withdraw"]),
)
STATUS_OPTIONS = (("", "همه وضعیت‌ها"),) + tuple(
    (code, finance_service.TX_STATUS_LABELS[code])
    for code in finance_service.TX_STATUSES
)
INVOICE_STATUS_OPTIONS = (("", "همه وضعیت‌ها"),) + tuple(
    (code, finance_service.INVOICE_STATUS_LABELS[code])
    for code in finance_service.INVOICE_STATUSES
)


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    q: str = "",
    tx_type: str = "",
    status: str = "",
    date_from: str = "",
    date_to: str = "",
    invoice_status: str = "",
    page: int = 1,
    page_size: int = 20,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    page_size = min(max(page_size, 1), finance_service.PAGE_SIZE_MAX)
    try:
        tx_rows, tx_total = finance_service.list_transactions(
            db,
            q=q,
            tx_type=tx_type,
            status=status,
            date_from=date_from,
            date_to=date_to,
            page=page,
            page_size=page_size,
        )
        invoices, invoice_total = finance_service.list_invoices(
            db,
            q=q,
            status=invoice_status,
            page=1,
            page_size=page_size,
        )
    except DomainError as exc:
        return _render(
            request,
            user,
            db,
            q=q,
            tx_type=tx_type,
            status=status,
            invoice_status=invoice_status,
            page=page,
            page_size=page_size,
            status_code=exc.status_code,
            error=exc.message,
        )

    pages = max(math.ceil(tx_total / page_size), 1)
    page = min(max(page, 1), pages)

    counts = finance_service.stats(db)
    return render(
        request,
        "admin/finance.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="finance",
        stats=counts,
        stats_fa={
            "freight": format_toman(counts["freight"]),
            "balance": format_toman(counts["balance"]),
            "settled": format_toman(counts["settled"]),
            "pending": format_toman(counts["pending"]),
        },
        transactions=[
            {
                "id": tx.id,
                "user": member.name,
                "phone": member.phone or "—",
                "role": member.role.value,
                "type": tx.tx_type,
                "type_label": finance_service.TX_TYPE_LABELS.get(tx.tx_type, tx.tx_type),
                "amount": format_toman(tx.amount),
                "reference": tx.reference or "—",
                "status": tx.status,
                "status_label": finance_service.TX_STATUS_LABELS.get(tx.status, tx.status),
                "date": format_jalali(tx.created_at) if tx.created_at else "—",
                "settleable": tx.tx_type == "withdraw" and tx.status == "pending",
            }
            for tx, member in tx_rows
        ],
        invoices=[
            {
                "id": invoice.id,
                "number": invoice.invoice_number,
                "shipper": shipper.name,
                "cargo": cargo.title,
                "amount": format_toman(invoice.amount),
                "status": invoice.status,
                "status_label": finance_service.INVOICE_STATUS_LABELS.get(
                    invoice.status, invoice.status
                ),
                "issued": format_jalali(invoice.issued_at) if invoice.issued_at else "—",
                "paid": format_jalali(invoice.paid_at) if invoice.paid_at else "—",
            }
            for invoice, shipper, cargo in invoices
        ],
        series=finance_service.monthly_series(db),
        filters={
            "q": q or "",
            "tx_type": tx_type or "",
            "status": status or "",
            "date_from": date_from or "",
            "date_to": date_to or "",
            "invoice_status": invoice_status or "",
        },
        type_options=TYPE_OPTIONS,
        status_options=STATUS_OPTIONS,
        invoice_status_options=INVOICE_STATUS_OPTIONS,
        page=page,
        page_size=page_size,
        pages=pages,
        total=tx_total,
        invoice_total=to_persian(invoice_total),
    )


@router.get("/admin/finance")
def admin_finance_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    tx_type: Annotated[str | None, Query(max_length=20)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    date_from: Annotated[str | None, Query(max_length=10)] = None,
    date_to: Annotated[str | None, Query(max_length=10)] = None,
    invoice_status: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    user: User = Depends(require_permission("finance:manage")),
    db: Session = Depends(get_db),
):
    return _render(
        request,
        user,
        db,
        q=q or "",
        tx_type=tx_type or "",
        status=status or "",
        date_from=date_from or "",
        date_to=date_to or "",
        invoice_status=invoice_status or "",
        page=page,
        page_size=page_size,
        flash=flash_for(ok),
    )


@router.post("/admin/finance/payouts/{transaction_id}/settle")
def settle_payout_page(
    request: Request,
    transaction_id: int,
    reference: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("finance:manage")),
    db: Session = Depends(get_db),
):
    try:
        finance_service.settle_payout(
            db, transaction_id=transaction_id, reference=reference, actor=user
        )
    except DomainError as exc:
        return _render(
            request, user, db, status_code=exc.status_code, error=exc.message
        )
    return RedirectResponse(url="/admin/finance?ok=payout_settled", status_code=303)
