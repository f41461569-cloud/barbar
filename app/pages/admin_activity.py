"""Admin activity log page (SPEC A.9). Read-only; the table is append-only."""

from __future__ import annotations

import math
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from app.auth.permissions import require_permission
from app.database import get_db
from app.models import User
from app.pages import render
from app.pages.admin_dashboard import relative_time
from app.services import activity_service
from app.services.dashboard_service import TEHRAN_OFFSET, TEHRAN_TZ
from app.services.errors import DomainError

router = APIRouter(tags=["pages"])


def _tehran(value: datetime) -> datetime:
    """Naive UTC log time -> naive Tehran wall clock for Jalali formatting."""

    if value.tzinfo is not None:
        return value.astimezone(TEHRAN_TZ).replace(tzinfo=None)
    return value + TEHRAN_OFFSET


def _render(
    request: Request,
    user: User,
    db: Session,
    *,
    action: str = "",
    entity_type: str = "",
    actor_id: int | None = None,
    date_from: str = "",
    date_to: str = "",
    page: int = 1,
    limit: int = activity_service.PAGE_SIZE_DEFAULT,
    status_code: int = 200,
    error: str | None = None,
):
    limit = min(max(limit, 1), activity_service.PAGE_SIZE_MAX)
    current = datetime.now(TEHRAN_TZ)
    try:
        rows, total = activity_service.list_logs(
            db,
            action=action,
            entity_type=entity_type,
            actor_id=actor_id,
            date_from=date_from,
            date_to=date_to,
            page=page,
            limit=limit,
        )
    except DomainError as exc:
        return _render(
            request,
            user,
            db,
            action=action,
            entity_type=entity_type,
            actor_id=actor_id,
            page=page,
            limit=limit,
            status_code=exc.status_code,
            error=exc.message,
        )

    pages = max(math.ceil(total / limit), 1)
    page = min(max(page, 1), pages)
    stats = activity_service.activity_stats(db)

    from app.pages.dashboard import format_jalali, to_persian

    return render(
        request,
        "admin/activity.html",
        user,
        status_code=status_code,
        error=error,
        active_key="activity_log",
        rows=[
            {
                "id": log.id,
                "actor": actor_name or activity_service.SYSTEM_ACTOR,
                "action": log.action,
                "action_label": activity_service.action_label(log.action),
                "entity": activity_service.entity_label(log.entity_type),
                "entity_id": log.entity_id,
                "message": log.message or "",
                "relative": relative_time(log.created_at, current),
                "date": format_jalali(_tehran(log.created_at)) if log.created_at else "—",
                "iso": log.created_at.isoformat() if log.created_at else "",
            }
            for log, actor_name in rows
        ],
        stats={
            key: to_persian(f"{value:,}").replace(",", "٬")
            for key, value in stats.items()
        },
        action_options=[("", "همه عملیات")]
        + [
            (code, activity_service.action_label(code))
            for code in activity_service.known_actions(db)
        ],
        entity_options=[("", "همه موجودیت‌ها")]
        + [
            (code, activity_service.entity_label(code))
            for code in activity_service.known_entities(db)
        ],
        filters={
            "action": action,
            "entity_type": entity_type,
            "actor_id": actor_id,
            "date_from": date_from,
            "date_to": date_to,
        },
        page=page,
        limit=limit,
        pages=pages,
        total=to_persian(f"{total:,}").replace(",", "٬"),
    )


@router.get("/admin/activity")
def admin_activity_page(
    request: Request,
    action: Annotated[str | None, Query(max_length=50)] = None,
    entity_type: Annotated[str | None, Query(max_length=30)] = None,
    actor_id: Annotated[int | None, Query(ge=1)] = None,
    date_from: Annotated[str | None, Query(max_length=10)] = None,
    date_to: Annotated[str | None, Query(max_length=10)] = None,
    page: Annotated[int, Query(ge=1)] = 1,
    limit: Annotated[int, Query(ge=1, le=100)] = activity_service.PAGE_SIZE_DEFAULT,
    user: User = Depends(require_permission("audit:read")),
    db: Session = Depends(get_db),
):
    return _render(
        request,
        user,
        db,
        action=action or "",
        entity_type=entity_type or "",
        actor_id=actor_id,
        date_from=date_from or "",
        date_to=date_to or "",
        page=page,
        limit=limit,
    )
