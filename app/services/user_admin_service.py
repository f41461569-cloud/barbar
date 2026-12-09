"""Admin user management: listing, account status and role assignment.

Every write here also appends one ``system_logs`` row (SPEC A.2 §10) so the
activity page and the dashboard feed show real events.
"""

from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import func, or_
from sqlalchemy.orm import Session

from app.models import Role, SystemLog, User, UserRoleAssignment, UserSession, UserRole
from app.services.errors import (
    InvalidRbacChange,
    InvalidStatusReason,
    SelfStatusChange,
    UserNotFound,
)
from app.services.rbac_service import assign_role, revoke_role

ROLE_VALUES = tuple(role.value for role in UserRole)
STATUS_VALUES = ("active", "inactive")
PAGE_SIZE_MAX = 100
REASON_MIN, REASON_MAX = 3, 500


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _log(
    db: Session,
    *,
    actor: User,
    action: str,
    target: User,
    message: str,
) -> None:
    db.add(
        SystemLog(
            actor_id=actor.id,
            action=action,
            entity_type="user",
            entity_id=target.id,
            message=message[:300],
        )
    )


def user_stats(db: Session) -> dict:
    total = db.query(func.count(User.id)).scalar() or 0
    inactive = (
        db.query(func.count(User.id)).filter(User.is_active.is_(False)).scalar() or 0
    )
    by_role = {
        role.value: count
        for role, count in db.query(User.role, func.count(User.id))
        .group_by(User.role)
        .all()
    }
    return {
        "total": total,
        "active": total - inactive,
        "inactive": inactive,
        "by_role": by_role,
    }


def _filtered_query(db: Session, *, q: str | None, role: str | None, status: str | None):
    query = db.query(User)
    text = (q or "").strip()
    if text:
        like = f"%{text}%"
        query = query.filter(
            or_(
                User.name.ilike(like),
                User.phone.ilike(like),
                User.username.ilike(like),
                User.national_id.ilike(like),
            )
        )
    if role in ROLE_VALUES:
        query = query.filter(User.role == UserRole(role))
    if status == "active":
        query = query.filter(User.is_active.is_(True))
    elif status == "inactive":
        query = query.filter(User.is_active.is_(False))
    return query


def list_users(
    db: Session,
    *,
    q: str | None = None,
    role: str | None = None,
    status: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> tuple[list[tuple[User, list[str]]], int]:
    page = max(page, 1)
    page_size = min(max(page_size, 1), PAGE_SIZE_MAX)

    query = _filtered_query(db, q=q, role=role, status=status)
    total = query.count()
    users = (
        query.order_by(User.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
        .all()
    )

    codes: dict[int, list[str]] = {user.id: [] for user in users}
    if users:
        for user_id, code in (
            db.query(UserRoleAssignment.user_id, Role.code)
            .join(Role, Role.id == UserRoleAssignment.role_id)
            .filter(UserRoleAssignment.user_id.in_(list(codes)))
            .order_by(Role.id.asc())
            .all()
        ):
            codes[user_id].append(code)

    return [(user, codes[user.id]) for user in users], total


def all_roles(db: Session) -> list[Role]:
    return db.query(Role).order_by(Role.id.asc()).all()


def set_user_status(
    db: Session,
    *,
    actor: User,
    user_id: int,
    is_active: bool,
    reason: str,
) -> User:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFound()
    if user.id == actor.id:
        raise SelfStatusChange()

    clean_reason = (reason or "").strip()
    if not REASON_MIN <= len(clean_reason) <= REASON_MAX:
        raise InvalidStatusReason()

    changed = user.is_active != is_active
    user.is_active = is_active
    if not is_active and changed:
        db.query(UserSession).filter(
            UserSession.user_id == user.id, UserSession.revoked_at.is_(None)
        ).update({UserSession.revoked_at: _now()}, synchronize_session=False)

    _log(
        db,
        actor=actor,
        action="user.status_changed",
        target=user,
        message=(
            f"{'فعال' if is_active else 'مسدود'}: {clean_reason}"
        ),
    )
    db.commit()
    db.refresh(user)
    return user


def change_user_roles(
    db: Session,
    *,
    actor: User,
    user_id: int,
    role_code: str,
    action: str,
) -> bool:
    user = db.get(User, user_id)
    if user is None:
        raise UserNotFound()
    if action not in ("assign", "revoke"):
        raise InvalidRbacChange("عملیات انتخاب‌شده برای نقش معتبر نیست.")

    if action == "assign":
        changed = assign_role(db, user=user, role_code=role_code, actor=actor)
        log_action = "user.role_assigned"
    else:
        changed = revoke_role(db, user=user, role_code=role_code)
        log_action = "user.role_revoked"

    if changed:
        _log(
            db,
            actor=actor,
            action=log_action,
            target=user,
            message=f"نقش {role_code} {'اختصاص یافت' if action == 'assign' else 'حذف شد'}",
        )
        db.commit()
    return changed
