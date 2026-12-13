# PLAN — فاز ۶: پنل شرکت باربری

**SPEC مرجع:** `docs/SPEC-carrier-panel.md`
**روش:** TDD — ابتدا `tests/test_carrier_panel.py` (RED)، سپس پیاده‌سازی (GREEN).
**وضعیت:** DONE — ۲۱ تست فاز سبز؛ سوئیت کامل ۴۱۲ passed / ۱۴۲ skipped

## گام ۰ — مستندسازی
1. [x] SPEC و PLAN
2. [x] تست‌ها نوشته شدند (RED)

## گام ۱ — سرویس
1. [x] `app/services/carrier_service.py`: `company_profile`, `dashboard_stats`, `list_trips`,
   `wallet_rows`, `revenue_report`, `update_profile`
2. [x] `app/services/errors.py`: `InvalidCompanyProfile`, `VehicleOnTrip`
3. [x] `app/services/fleet_service.py`: قاعدهٔ «خودروی در سفر → تعمیرگاه = 409»

## گام ۲ — صفحه و قالب
1. [x] `app/pages/carrier.py` (داشبورد، ناوگان، سفرها، کیف پول، گزارش، پروفایل)
2. [x] `templates/carrier/_sidebar.html` + شش قالب صفحه
3. [x] `app/main.py`: `/dashboard` و `/company/dashboard` برای carrier → پنل جدید؛ include router
4. [x] پیام‌های flash جدید (`vehicle_added`، `profile_saved`)

## گام ۳ — تست‌های قدیمی
1. [x] `tests/test_admin_dashboard.py`، `tests/test_shipper_dashboard.py` و `tests/test_dashboard_v2.py`:
   انتظار پنل جدید carrier

## گام ۴ — تأیید
1. [x] `pytest tests/test_carrier_panel.py` سبز (۲۱ passed)
2. [x] سوئیت کامل سبز (۴۱۲ passed / ۱۴۲ skipped / ۰ failed)
3. [x] بررسی زنده روی سرور: داشبورد ۲۰۰، ناوگان ۲۰۰، افزودن ۳۰۳، پلاک تکراری ۴۰۹،
   ظرفیت صفر ۴۲۲، وضعیت ۳۰۳، ویرایش ۳۰۳، پروفایل ۳۰۳/۴۲۲، راننده ۴۰۳
4. [x] به‌روزرسانی `PLAN-professor-checklist.md` و وضعیت SPEC
