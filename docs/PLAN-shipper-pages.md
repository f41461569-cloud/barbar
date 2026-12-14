# PLAN — فاز ۸: صفحات صاحب بار (TDD)

**وضعیت:** انجام شد (۲۰۲۶-۱۲-۱۴)
**SPEC:** `docs/SPEC-shipper-pages.md`
**روش:** تست‌ها اول (RED) → پیاده‌سازی (GREEN) → سوئیت کامل.

---

## ۱. تست‌ها (`tests/test_shipper_pages.py`)

- [x] دسترسی: شش مسیر GET برای راننده/شرکت/مدیر `403` و مهمان `303`
- [x] پیگیری: فقط بارهای خودم، شمارهٔ بارنامه، پنج مرحله، درصد پیشرفت، حالت خالی
- [x] سفارش‌ها: فیلتر پنج‌حالته، جست‌وجو، صفحه‌بندی، تفکیک مالکیت
- [x] پرداخت‌ها: موجودی، فاکتورها، گردش حساب، حالت خالی، تفکیک مالکیت
- [x] تنظیمات: نمایش، ویرایش، لاگ سیستم، `422` برای نام/نوع بار نامعتبر
- [x] ویرایش بار: `200`، مالکیت، رزرو فعال `409`، بار تحویل‌شده نیز `409`، اعتبارسنجی `422`، `303` + لاگ
- [x] لغو بار: `303` + `cancelled`، رزرو فعال `409`، تکرار `409`، مالکیت
- [x] رانندگان پیشنهادی: تأییدشده‌ها فقط، فیلتر نوع خودرو، شمارش سفر، نبود تلفن
- [x] منو: پنج لینک واقعی و بدون `data-future-route`

## ۲. سرویس `app/services/shipper_pages_service.py`

- [x] `orders_list` — فیلتر bucket، جست‌وجو، صفحه‌بندی، فقط `shipper_id`
- [x] `track_rows` — join با `bookings`، `bills_of_lading`، `warehouses`
- [x] `payments_data` — فاکتورها + گردش کیف پول + خلاصه
- [x] `settings_data` / `update_settings`
- [x] `get_own_cargo` / `update_cargo` / `cancel_cargo` با قفل رزرو فعال
- [x] `suggested_drivers` با شرط دو مدرک تأییدشده

## ۳. خطاهای دامنه (`app/services/errors.py`)

- [x] `CargoLocked` (409)، `CargoAlreadyCancelled` (409)، `InvalidShipperProfile` (422)

## ۴. روتر و قالب‌ها

- [x] `app/pages/shipper_pages.py` با `require_shipper` و رندر خطا روی `errors/403.html`
- [x] قالب‌های `templates/shipper/{track,orders,payments,settings,suggested_drivers,cargo_edit}.html`
- [x] `templates/shipper/_app_header.html` برای پنج صفحهٔ جدید (داشبورد بدون تغییر)
- [x] سایدبار: `active_key` و پنج لینک واقعی
- [x] `templates/shipper/_income_support.html`: لینک پرداخت‌ها واقعی
- [x] `app/main.py`: ثبت روتر
- [x] پیام‌های flash: `cargo_updated`، `cargo_cancelled`، `shipper_profile_saved`

## ۵. مستندات و تست نهایی

- [x] `docs/PLAN-professor-checklist.md` فاز ۸ → ✅ با شواهد
- [x] `docs/dashboard-specification.md` بخش C.4–C.6 → وضعیت Implemented
- [x] سوئیت هدف: `tests/test_shipper_pages.py` + `tests/test_shipper_dashboard.py` → **54 passed, 1 skipped**
- [x] سوئیت کامل SQLite: **472 passed / 143 skipped / 0 failed** (baseline فاز ۷: 437/142، بدون رگرسیون)
- [x] بررسی زندهٔ پنج مسیر: صاحب بار `200` با دادهٔ واقعی؛ مهمان `303`؛ راننده `403`؛ منوی سایدبار واقعی
- [x] بازبینی چشمی هر پنج صفحه در مرورگر (پیگیری، سفارش‌ها، پرداخت‌ها، تنظیمات، رانندگان پیشنهادی)

## معیار پذیرش

- صفر تست قرمز، صفر رگرسیون، صفر `data-future-route` برای پنج آیتم سایدبار صاحب بار.
- هر نوشتن: PRG + پیام فارسی + `system_logs`.
- بدون مایگریشن (فقط جدول‌های موجود).
