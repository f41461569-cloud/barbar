"""Admin complaints queue and replies (SPEC A.7, PLAN-professor phase 4)."""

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
from app.pages.dashboard import format_jalali
from app.services import support_service
from app.services.errors import DomainError

router = APIRouter(tags=["pages"])

STATUS_FILTERS = (("", "همه وضعیت‌ها"),) + tuple(
    (value, label) for value, label in support_service.STATUS_OPTIONS
)
SEVERITY_FILTERS = (("", "همه اولویت‌ها"),) + tuple(
    (value, label) for value, label in support_service.SEVERITY_OPTIONS
)


def _render_list(
    request: Request,
    user: User,
    db: Session,
    *,
    q: str = "",
    status: str = "",
    severity: str = "",
    page: int = 1,
    page_size: int = 20,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    page_size = min(max(page_size, 1), 100)
    rows, total = support_service.list_complaints(
        db, q=q, status=status, severity=severity, page=page, page_size=page_size
    )
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)
    counts = support_service.stats(db)

    return render(
        request,
        "admin/complaints.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="complaints_support",
        rows=[
            {
                "id": row["complaint"].id,
                "subject": row["complaint"].subject,
                "user_name": row["user_name"],
                "severity": row["complaint"].severity,
                "severity_label": row["severity_label"],
                "status": row["complaint"].status,
                "status_label": row["status_label"],
                "created": format_jalali(row["complaint"].created_at)
                if row["complaint"].created_at
                else "—",
            }
            for row in rows
        ],
        stats=counts,
        stats_fa={
            key: str(counts[key]).translate(str.maketrans("0123456789", "۰۱۲۳۴۵۶۷۸۹"))
            for key in ("total", "open", "in_progress", "resolved", "high")
        },
        filters={"q": q, "status": status, "severity": severity},
        status_filters=STATUS_FILTERS,
        severity_filters=SEVERITY_FILTERS,
        page=page,
        page_size=page_size,
        pages=pages,
        total=total,
    )


@router.get("/admin/complaints")
def admin_complaints(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    severity: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    user: User = Depends(require_permission("complaint:resolve")),
    db: Session = Depends(get_db),
):
    return _render_list(
        request,
        user,
        db,
        q=q or "",
        status=status or "",
        severity=severity or "",
        page=page,
        page_size=page_size,
        flash=flash_for(ok),
    )


def _render_detail(
    request: Request,
    user: User,
    db: Session,
    complaint_id: int,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    complaint = support_service.get_complaint(db, complaint_id)
    return render(
        request,
        "admin/complaint_detail.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="complaints_support",
        complaint={
            "id": complaint.id,
            "subject": complaint.subject,
            "description": complaint.description or "—",
            "severity": complaint.severity,
            "severity_label": support_service.SEVERITY_LABELS.get(
                complaint.severity, complaint.severity
            ),
            "status": complaint.status,
            "status_label": support_service.STATUS_LABELS.get(
                complaint.status, complaint.status
            ),
            "created": format_jalali(complaint.created_at)
            if complaint.created_at
            else "—",
            "resolved": format_jalali(complaint.resolved_at)
            if complaint.resolved_at
            else None,
        },
        comments=[
            {
                "body": row["comment"].body,
                "author": row["author"] or "—",
                "created": format_jalali(row["comment"].created_at)
                if row["comment"].created_at
                else "—",
            }
            for row in support_service.complaint_thread(db, complaint_id)
        ],
        reply_statuses=tuple(
            (value, support_service.STATUS_LABELS[value])
            for value in support_service.REPLY_STATUSES
        ),
    )


@router.get("/admin/complaints/{complaint_id}")
def admin_complaint_detail(
    request: Request,
    complaint_id: int,
    ok: str | None = None,
    user: User = Depends(require_permission("complaint:resolve")),
    db: Session = Depends(get_db),
):
    return _render_detail(
        request, user, db, complaint_id, flash=flash_for(ok)
    )


@router.post("/admin/complaints/{complaint_id}/reply")
def admin_complaint_reply(
    request: Request,
    complaint_id: int,
    body: Annotated[str, Form()] = "",
    status: Annotated[str, Form()] = "in_progress",
    user: User = Depends(require_permission("complaint:resolve")),
    db: Session = Depends(get_db),
):
    try:
        support_service.reply(
            db, complaint_id=complaint_id, body=body, status=status, author=user
        )
    except DomainError as exc:
        if getattr(exc, "code", "") == "complaint_not_found":
            return _render_list(
                request, user, db, status_code=exc.status_code, error=exc.message
            )
        return _render_detail(
            request,
            user,
            db,
            complaint_id,
            status_code=exc.status_code,
            error=exc.message,
        )
    return RedirectResponse(
        url=f"/admin/complaints/{complaint_id}?ok=ticket_replied", status_code=303
    )
