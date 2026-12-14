"""Shared page helpers and flash-token mapping (SPEC-core §8)."""

from __future__ import annotations

from fastapi import Request
from fastapi.templating import Jinja2Templates
from sqlalchemy.orm import Session

from app.auth.permissions import has_permission
from app.models import User

templates = Jinja2Templates(directory="templates")
# Menu and action visibility follows the permission matrix (ADR 012).
templates.env.globals["has_permission"] = has_permission

# Query values are never echoed: fixed tokens map to server-side strings.
FLASH_MESSAGES = {
    "uploaded": "مدرک بارگذاری شد و در انتظار بررسی است.",
    "reviewed": "وضعیت مدرک به‌روزرسانی شد.",
    "created": "بار جدید ثبت شد.",
    "booked": "بار با موفقیت رزرو شد.",
    "user_status": "وضعیت حساب کاربر به‌روزرسانی شد.",
    "user_roles": "نقش‌های کاربر به‌روزرسانی شد.",
    "company_status": "وضعیت شرکت باربری به‌روزرسانی شد.",
    "company_reg": "شماره پروانهٔ شرکت ثبت شد.",
    "vehicle_created": "خودرو به ناوگان اضافه شد.",
    # Carrier panel redirect token (SPEC-carrier-panel D.2).
    "vehicle_added": "خودرو به ناوگان اضافه شد.",
    "vehicle_updated": "اطلاعات خودرو به‌روزرسانی شد.",
    "vehicle_deleted": "خودرو از ناوگان حذف شد.",
    "ticket_created": "درخواست پشتیبانی ثبت شد.",
    "ticket_replied": "پاسخ ثبت و وضعیت تیکت به‌روزرسانی شد.",
    "payout_settled": "تسویه ثبت شد و وضعیت تراکنش تکمیل‌شده است.",
    "profile_saved": "اطلاعات شرکت به‌روزرسانی شد.",
    "trip_completed": "سفر تکمیل شد و کرایه به کیف پول شما واریز شد.",
    "withdrawn": "درخواست تسویه ثبت شد و مبلغ از موجودی کسر شد.",
    "driver_profile_saved": "اطلاعات راننده و خودرو به‌روزرسانی شد.",
    "cargo_updated": "اطلاعات بار به‌روزرسانی شد.",
    "cargo_cancelled": "بار لغو شد و از فهرست بارهای فعال خارج شد.",
    "shipper_profile_saved": "اطلاعات حساب صاحب بار به‌روزرسانی شد.",
    "settings_saved": "تنظیمات سامانه ذخیره شد و در لاگ فعالیت‌ها ثبت شد.",
}


def flash_for(token: str | None) -> str | None:
    if not token:
        return None
    return FLASH_MESSAGES.get(token)


def page_context(
    request: Request,
    user: User | None,
    *,
    error: str | None = None,
    flash: str | None = None,
    **extra,
) -> dict:
    context = {
        "request": request,
        "current_user": user,
        "error": error,
        "flash": flash,
    }
    context.update(extra)
    return context


def render(
    request: Request,
    name: str,
    user: User | None,
    *,
    status_code: int = 200,
    error: str | None = None,
    flash: str | None = None,
    **extra,
):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=page_context(
            request, user, error=error, flash=flash, **extra
        ),
        status_code=status_code,
    )
