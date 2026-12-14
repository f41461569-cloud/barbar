# PLAN — فاز ۷: صفحات راننده

**SPEC مرجع:** `docs/SPEC-driver-pages.md`
**روش:** TDD — ابتدا `tests/test_driver_pages.py` (RED)، سپس پیاده‌سازی (GREEN).
**وضعیت:** انجام شد (۲۰۲۶-۱۲-۱۴)

## گام ۰ — مستندسازی
1. [x] SPEC و PLAN
2. [x] تست‌ها نوشته شدند (RED)

## گام ۱ — سرویس
1. [x] `app/services/driver_pages_service.py`: `list_trips`, `complete_trip`, `wallet_summary`,
   `wallet_entries`, `withdraw`, `profile_data`, `update_profile`, `report`
2. [x] خطاها: `TripNotFound`, `TripAlreadyCompleted`, `InvalidWithdrawal`,
   `InvalidDriverProfile`, `DuplicateLicense`

## گام ۲ — صفحه و قالب
1. [x] `app/pages/driver_pages.py` (چهار صفحه + دو POST)
2. [x] `templates/driver/{trips,wallet,profile,reports}.html`
3. [x] لینک واقعی در `_bottom_nav.html` و کاشی‌های خدمات سریع داشبورد

## گام ۳ — تست‌های قدیمی
1. [x] `tests/test_dashboard_v2.py`: انتظار لینک‌های واقعی سفرها/کیف پول/گزارش

## گام ۴ — تأیید
1. [x] `pytest tests/test_driver_pages.py` سبز (۲۳ passed)
2. [x] سوئیت کامل سبز
3. [x] بررسی زنده: سفرها، تحویل، کیف پول، تسویه، پروفایل، گزارش
4. [x] به‌روزرسانی `PLAN-professor-checklist.md` و وضعیت SPEC
