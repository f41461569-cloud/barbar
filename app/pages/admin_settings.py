"""Admin system settings page (SPEC A.8)."""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.permissions import require_permission
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, to_persian
from app.services import settings_service
from app.services.errors import DomainError

router = APIRouter(tags=["pages"])


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    rows = settings_service.list_settings(db)
    return render(
        request,
        "admin/settings.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="settings",
        settings_rows=[
            {
                **row,
                "updated_at": (
                    format_jalali(row["updated_at"]) if row["updated_at"] else "—"
                ),
                "minimum_fa": (
                    to_persian(f"{row['minimum']:,}").replace(",", "٬")
                    if row["minimum"] is not None
                    else ""
                ),
                "maximum_fa": (
                    to_persian(f"{row['maximum']:,}").replace(",", "٬")
                    if row["maximum"] is not None
                    else ""
                ),
            }
            for row in rows
        ],
        # Only the purpose is shown; the variable names and values stay off the page.
        secrets=[purpose for _, purpose in settings_service.SECRET_KEYS],
    )


@router.get("/admin/settings")
def admin_settings_page(
    request: Request,
    ok: str | None = None,
    user: User = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    return _render(request, user, db, flash=flash_for(ok))


@router.post("/admin/settings")
def admin_settings_save(
    request: Request,
    min_withdraw_toman: Annotated[str | None, Form()] = None,
    max_doc_bytes: Annotated[str | None, Form()] = None,
    max_cargo_weight_kg: Annotated[str | None, Form()] = None,
    admin_registration_enabled: Annotated[str | None, Form()] = None,
    user: User = Depends(require_permission("settings:manage")),
    db: Session = Depends(get_db),
):
    values = {
        "min_withdraw_toman": min_withdraw_toman,
        "max_doc_bytes": max_doc_bytes,
        "max_cargo_weight_kg": max_cargo_weight_kg,
        "admin_registration_enabled": admin_registration_enabled,
    }
    try:
        settings_service.update_settings(db, actor=user, values=values)
    except DomainError as exc:
        return _render(request, user, db, status_code=exc.status_code, error=exc.message)

    return RedirectResponse(url="/admin/settings?ok=settings_saved", status_code=303)
