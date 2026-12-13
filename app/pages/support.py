"""Support page for every role (SPEC A.7, PLAN-professor phase 4)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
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


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    values: dict | None = None,
    error: str | None = None,
    flash: str | None = None,
    status_code: int = 200,
):
    return render(
        request,
        "support/index.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        values=values or {"subject": "", "description": "", "severity": "medium"},
        severity_options=support_service.SEVERITY_OPTIONS,
        tickets=[
            {
                "id": row["complaint"].id,
                "subject": row["complaint"].subject,
                "description": row["complaint"].description or "",
                "severity_label": row["severity_label"],
                "severity": row["complaint"].severity,
                "status": row["complaint"].status,
                "status_label": row["status_label"],
                "created": format_jalali(row["complaint"].created_at)
                if row["complaint"].created_at
                else "—",
                "comments": [
                    {
                        "body": comment.body,
                        "created": format_jalali(comment.created_at)
                        if comment.created_at
                        else "—",
                    }
                    for comment in row["comments"]
                ],
            }
            for row in support_service.my_complaints(db, user=user)
        ],
    )


@router.get("/support")
def support_page(
    request: Request,
    ok: str | None = None,
    user: User = Depends(require_permission("support:create")),
    db: Session = Depends(get_db),
):
    return _render(request, user, db, flash=flash_for(ok))


@router.post("/support")
def support_create(
    request: Request,
    subject: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    severity: Annotated[str, Form()] = "medium",
    user: User = Depends(require_permission("support:create")),
    db: Session = Depends(get_db),
):
    try:
        support_service.create_complaint(
            db,
            user=user,
            subject=subject,
            description=description,
            severity=severity,
        )
    except DomainError as exc:
        return _render(
            request,
            user,
            db,
            values={
                "subject": subject,
                "description": description,
                "severity": severity,
            },
            error=exc.message,
            status_code=exc.status_code,
        )
    return RedirectResponse(url="/support?ok=ticket_created", status_code=303)
