"""Admin user management page (SPEC A.2)."""

from __future__ import annotations

import math
from typing import Annotated

from fastapi import APIRouter, Depends, Form, Query, Request
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from app.auth.permissions import ROLE_TITLES, require_permission
from app.database import get_db
from app.models import User
from app.pages import flash_for, render
from app.pages.dashboard import format_jalali, to_persian
from app.services.errors import DomainError
from app.services.user_admin_service import (
    all_roles,
    change_user_roles,
    list_users,
    set_user_status,
    user_stats,
)

router = APIRouter(tags=["pages"])

STATUS_OPTIONS = (
    ("", "همه وضعیت‌ها"),
    ("active", "فعال"),
    ("inactive", "مسدود"),
)
ROLE_FILTER_OPTIONS = (
    ("", "همه نقش‌ها"),
    ("driver", "راننده"),
    ("shipper", "صاحب کالا"),
    ("carrier", "شرکت باربری"),
    ("admin", "مدیر"),
)


def _money(value) -> str:
    return to_persian(f"{int(value or 0):,}").replace(",", "٬")


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    q: str = "",
    role: str = "",
    status: str = "",
    page: int = 1,
    page_size: int = 20,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
):
    page_size = min(max(page_size, 1), 100)
    counts = user_stats(db)
    rows, total = list_users(
        db, q=q, role=role, status=status, page=page, page_size=page_size
    )
    pages = max(math.ceil(total / page_size), 1)
    page = min(max(page, 1), pages)

    return render(
        request,
        "admin/users.html",
        user,
        status_code=status_code,
        error=error,
        flash=flash,
        active_key="users",
        rows=[
            {
                "id": member.id,
                "name": member.name,
                "phone": member.phone or "—",
                "username": member.username or "—",
                "national_id": member.national_id or "—",
                "wallet": _money(member.wallet_balance),
                "created": format_jalali(member.created_at) if member.created_at else "—",
                "is_active": bool(member.is_active),
                "role_codes": codes,
                "role_labels": [ROLE_TITLES.get(code, code) for code in codes],
            }
            for member, codes in rows
        ],
        stats=counts,
        stats_fa={key: to_persian(counts[key]) for key in ("total", "active", "inactive")},
        roles=[{"code": r.code, "title": ROLE_TITLES.get(r.code, r.code)} for r in all_roles(db)],
        role_titles=ROLE_TITLES,
        filters={"q": q or "", "role": role or "", "status": status or ""},
        role_filter_options=ROLE_FILTER_OPTIONS,
        status_options=STATUS_OPTIONS,
        page=page,
        page_size=page_size,
        pages=pages,
        total=total,
    )


@router.get("/admin/users")
def admin_users_page(
    request: Request,
    q: Annotated[str | None, Query(max_length=100)] = None,
    role: Annotated[str | None, Query(max_length=20)] = None,
    status: Annotated[str | None, Query(max_length=20)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=100)] = 20,
    ok: str | None = None,
    user: User = Depends(require_permission("user:manage")),
    db: Session = Depends(get_db),
):
    return _render(
        request,
        user,
        db,
        q=q or "",
        role=role or "",
        status=status or "",
        page=page,
        page_size=page_size,
        flash=flash_for(ok),
    )


@router.post("/admin/users/{user_id}/status")
def change_status_page(
    request: Request,
    user_id: int,
    is_active: Annotated[str, Form()] = "1",
    reason: Annotated[str, Form()] = "",
    user: User = Depends(require_permission("user:toggle_active")),
    db: Session = Depends(get_db),
):
    want_active = str(is_active).strip() in ("1", "true", "active", "on")
    try:
        set_user_status(
            db, actor=user, user_id=user_id, is_active=want_active, reason=reason
        )
    except DomainError as exc:
        return _render(
            request, user, db, status_code=exc.status_code, error=exc.message
        )

    return RedirectResponse(url="/admin/users?ok=user_status", status_code=303)


@router.post("/admin/users/{user_id}/roles")
def change_roles_page(
    request: Request,
    user_id: int,
    role_code: Annotated[str, Form()] = "",
    action: Annotated[str, Form()] = "assign",
    user: User = Depends(require_permission("user:manage")),
    db: Session = Depends(get_db),
):
    try:
        change_user_roles(
            db, actor=user, user_id=user_id, role_code=role_code, action=action
        )
    except DomainError as exc:
        return _render(
            request, user, db, status_code=exc.status_code, error=exc.message
        )

    return RedirectResponse(url="/admin/users?ok=user_roles", status_code=303)
