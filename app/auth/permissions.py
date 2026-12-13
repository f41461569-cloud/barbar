"""Role-permission matrix and permission checks (ADR 012, SPEC D1-D3).

The matrix is defined here as the seed source for the migration and as the
runtime source for the ``admin`` superuser rule. ``users.role`` stays the primary
role; extra roles live in ``user_roles`` and the effective permission set is the
union over all roles.
"""

from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, Request
from sqlalchemy.orm import Session

from app.auth.security import get_optional_current_user
from app.database import get_db
from app.models import Permission, Role, RolePermission, User, UserRoleAssignment
from app.services.errors import Forbidden, Unauthorized

# code -> (module, Persian title). Order is the display order of the matrix.
PERMISSIONS: dict[str, dict[str, str]] = {
    "dashboard:view": {"module": "dashboard", "title_fa": "مشاهده داشبورد"},
    "cargo:create": {"module": "cargos", "title_fa": "ثبت بار جدید"},
    "cargo:edit_own": {"module": "cargos", "title_fa": "ویرایش بار خود"},
    "cargo:cancel_own": {"module": "cargos", "title_fa": "لغو بار خود"},
    "cargo:book": {"module": "cargos", "title_fa": "رزرو بار"},
    "cargo:manage": {"module": "cargos", "title_fa": "مدیریت همهٔ بارها"},
    "trip:view_own": {"module": "trips", "title_fa": "مشاهده سفرهای خود"},
    "doc:upload": {"module": "documents", "title_fa": "بارگذاری مدرک"},
    "doc:review": {"module": "documents", "title_fa": "بررسی مدارک رانندگان"},
    "user:manage": {"module": "admin", "title_fa": "مدیریت کاربران"},
    "user:toggle_active": {"module": "admin", "title_fa": "فعال یا مسدود کردن کاربر"},
    "driver:manage": {"module": "admin", "title_fa": "مدیریت رانندگان"},
    "company:manage": {"module": "admin", "title_fa": "مدیریت شرکت‌های باربری"},
    "fleet:manage": {"module": "fleet", "title_fa": "مدیریت ناوگان"},
    "finance:manage": {"module": "finance", "title_fa": "مدیریت مالی و تسویه"},
    "finance:view_own": {"module": "finance", "title_fa": "مشاهده کیف پول خود"},
    "complaint:resolve": {"module": "support", "title_fa": "رسیدگی به شکایات"},
    "support:create": {"module": "support", "title_fa": "ثبت درخواست پشتیبانی"},
    "settings:manage": {"module": "admin", "title_fa": "مدیریت تنظیمات سیستم"},
    "audit:read": {"module": "admin", "title_fa": "مشاهده لاگ فعالیت‌ها"},
    "report:read": {"module": "admin", "title_fa": "مشاهده گزارش‌ها"},
}

ADMIN_PERMISSIONS: tuple[str, ...] = tuple(PERMISSIONS)

ROLE_PERMISSIONS: dict[str, tuple[str, ...]] = {
    "driver": (
        "dashboard:view",
        "cargo:book",
        "trip:view_own",
        "doc:upload",
        "finance:view_own",
        "support:create",
    ),
    "shipper": (
        "dashboard:view",
        "cargo:create",
        "cargo:edit_own",
        "cargo:cancel_own",
        "finance:view_own",
        "support:create",
    ),
    "carrier": (
        "dashboard:view",
        "cargo:book",
        "trip:view_own",
        "fleet:manage",
        "finance:view_own",
        "report:read",
        "support:create",
    ),
    "admin": ADMIN_PERMISSIONS,
}

ROLE_TITLES: dict[str, str] = {
    "driver": "راننده",
    "shipper": "صاحب کالا",
    "carrier": "شرکت باربری",
    "admin": "مدیر سیستم",
}

ALL_PERMISSIONS: frozenset[str] = frozenset(PERMISSIONS)

SUPERUSER_ROLE = "admin"


def role_codes_for(db: Session, user: User) -> set[str]:
    """Every role code the user holds, always including the primary role."""

    codes = {
        code
        for (code,) in db.query(Role.code)
        .join(UserRoleAssignment, UserRoleAssignment.role_id == Role.id)
        .filter(UserRoleAssignment.user_id == user.id)
        .all()
    }
    codes.add(user.role.value)
    return codes


def permissions_for_role_codes(db: Session, role_codes: set[str]) -> frozenset[str]:
    if not role_codes:
        return frozenset()
    rows = (
        db.query(Permission.code)
        .join(RolePermission, RolePermission.permission_id == Permission.id)
        .join(Role, Role.id == RolePermission.role_id)
        .filter(Role.code.in_(role_codes))
        .all()
    )
    return frozenset(code for (code,) in rows)


def permissions_for(db: Session, user: User | None) -> frozenset[str]:
    """Effective permission set: union over roles, admin is a superuser."""

    if user is None:
        return frozenset()
    if user.role.value == SUPERUSER_ROLE:
        return ALL_PERMISSIONS
    return permissions_for_role_codes(db, role_codes_for(db, user))


def has_permission(user: User | None, *args) -> bool:
    """Template/page helper.

    Callable as ``has_permission(user, code)`` (uses the set cached on the
    request-scoped user) or ``has_permission(user, db, code)`` which loads it on
    demand. The set is cached on the user object either way.
    """

    if user is None:
        return False

    if len(args) == 1:
        code, db = args[0], None
    elif len(args) == 2:
        db, code = args
    else:  # pragma: no cover - defensive
        raise TypeError("has_permission() takes a user, a code, and an optional session")

    code = str(code)
    cached = getattr(user, "_permissions", None)
    if cached is None:
        if db is None:
            return False
        cached = permissions_for(db, user)
        user._permissions = cached
    return code in cached


def require_role(*codes: str) -> Callable[..., User]:
    """Dependency that admits only the named roles (server-side, from the database)."""

    allowed = frozenset(codes)

    def dependency(request: Request, db: Session = Depends(get_db)) -> User:
        user = get_optional_current_user(request, db)
        if user is None:
            raise Unauthorized()
        if user.role.value not in allowed:
            raise Forbidden()
        return user

    return dependency


def require_permission(*codes: str) -> Callable[..., User]:
    """Dependency that admits only holders of every given permission."""

    required = frozenset(codes)

    def dependency(request: Request, db: Session = Depends(get_db)) -> User:
        user = get_optional_current_user(request, db)
        if user is None:
            raise Unauthorized()
        if not required <= permissions_for(db, user):
            raise Forbidden()
        return user

    return dependency
