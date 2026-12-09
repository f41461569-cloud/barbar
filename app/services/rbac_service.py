"""Role assignment helpers (ADR 012).

``users.role`` is the primary role and never changes here: this service only
manages the extra roles in ``user_roles``. The primary role cannot be revoked,
and a user always keeps at least one role.
"""

from __future__ import annotations

from sqlalchemy.orm import Session

from app.models import Role, User, UserRoleAssignment
from app.services.errors import InvalidRbacChange

ROLE_NOT_FOUND = "نقش انتخاب‌شده وجود ندارد."
LAST_ROLE = "حداقل یک نقش باید برای کاربر باقی بماند."
PRIMARY_ROLE = "نقش اصلی کاربر را نمی‌توان حذف کرد."


def _role(db: Session, role_code: str) -> Role:
    role = db.query(Role).filter(Role.code == role_code).one_or_none()
    if role is None:
        raise InvalidRbacChange(ROLE_NOT_FOUND)
    return role


def assign_role(
    db: Session, *, user: User, role_code: str, actor: User | None = None
) -> bool:
    """Grant ``role_code`` to ``user``. Returns False when already held."""

    role = _role(db, role_code)
    exists = (
        db.query(UserRoleAssignment)
        .filter(
            UserRoleAssignment.user_id == user.id,
            UserRoleAssignment.role_id == role.id,
        )
        .one_or_none()
    )
    if exists is not None:
        return False

    db.add(
        UserRoleAssignment(
            user_id=user.id,
            role_id=role.id,
            assigned_by_id=actor.id if actor is not None else None,
        )
    )
    db.commit()
    user.__dict__.pop("_permissions", None)
    return True


def revoke_role(db: Session, *, user: User, role_code: str) -> bool:
    """Remove an extra role. Returns False when the user does not hold it."""

    role = _role(db, role_code)
    assignment = (
        db.query(UserRoleAssignment)
        .filter(
            UserRoleAssignment.user_id == user.id,
            UserRoleAssignment.role_id == role.id,
        )
        .one_or_none()
    )
    if assignment is None:
        return False

    if role.code == user.role.value:
        raise InvalidRbacChange(PRIMARY_ROLE)

    remaining = (
        db.query(UserRoleAssignment)
        .filter(UserRoleAssignment.user_id == user.id)
        .count()
    )
    if remaining <= 1:
        raise InvalidRbacChange(LAST_ROLE)

    db.delete(assignment)
    db.commit()
    user.__dict__.pop("_permissions", None)
    return True
