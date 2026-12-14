# PLAN — تکمیل سامانه بر اساس چک‌لیست استاد (v1, پیش‌نویس)

**وضعیت:** Approved — 2026-12-09 · فازهای ۰، ۱ و ۲ پیاده‌سازی شد
**SPEC مرجع:** `docs/SPEC-professor-checklist.md`
**روش:** TDD (RED → GREEN → refactor) در هر فاز؛ پس از هر فاز: سوئیت کامل SQLite + (در صورت تغییر مدل) round-trip مایگریشن SQLite و PostgreSQL.

---

## فاز ۰ — آماده‌سازی (Gate)

1. [x] بکاپ `barbar_smart.db` به `D:\progect\backups\barbar_smart-<timestamp>.db`
2. [x] ثبت baseline سوئیت SQLite (انتظار: ۲۰۷ passed / ۱۴۲ skipped)
3. [ ] راه‌اندازی PostgreSQL محلی (`pgsql/bin/pg_ctl -D pgdata start`) و ثبت baseline PG — **مسدود**: هر اتصال باعث کرش `0xC0000142` می‌شود
4. [x] ثبت `alembic heads` فعلی (انتظار: `3b7c9e15d2a4`)

**Gate:** baseline هر دو دیتابیس ثبت شده باشد.

---

## فاز ۱ — RBAC هستهٔ چندبه‌چند (اولویت اول کاربر) — ✅ انجام شد

**تست‌ها (ابتدا نوشته می‌شوند):** `tests/test_rbac.py`
- `test_roles_and_permissions_seeded` — چهار نقش و مجموعهٔ مجوزهای `role-permission-matrix.md` موجود است
- `test_user_with_two_roles_unions_permissions`
- `test_admin_role_is_superuser`
- `test_assign_and_revoke_role_updates_effective_permissions`
- `test_backfill_creates_user_role_from_primary_role` — برای هر کاربر موجود یک ردیف
- `test_require_permission_dependency_403` (صفحه → 403، API → JSON `detail.code`)
- `test_sidebar_hides_items_without_permission`
- `test_deactivating_user_revokes_sessions` (D9)

**پیاده‌سازی:**
- مدل‌ها: `Role`, `Permission`, `UserRole` (واسط), `RolePermission`, `UserSession`
- مایگریشن افزایشی `..._rbac.py` با seed نقش/مجوز و backfill
- `app/auth/permissions.py`: `PERMISSIONS`, `ROLE_PERMISSIONS`, `effective_permissions(user)`, `require_permission(code)`, `has_permission` در Jinja
- `users.role` دست‌نخورده می‌ماند (D1)
- `docs/role-permission-matrix.md` → وضعیت Implemented

**Gate:** همهٔ تست‌های RBAC سبز + سوئیت کامل بدون خطا + round-trip مایگریشن روی SQLite و PostgreSQL.

---

## فاز ۲ — مدیریت کاربران ادمین (CRUD + جست‌وجو + فیلتر + وضعیت + نقش) — ✅ انجام شد

**تست‌ها:** `tests/test_admin_users.py`
- لیست با جست‌وجو (نام/تلفن/نام کاربری/کد ملی) و فیلتر نقش/وضعیت
- صفحه‌بندی (`page`, `page_size`) و شمارش کل
- `POST /admin/users/{id}/status` با دلیل اجباری؛ `422` برای غیرفعال‌سازی خود مدیر؛ `404` ناموجود
- `POST /admin/users/{id}/roles` (افزودن/حذف نقش) و اثر فوری روی مجوزها
- نوشتن `system_logs` برای هر تغییر + ابطال نشست‌ها
- `403` برای نقش غیرمجاز؛ Empty state

**پیاده‌سازی:** `app/services/user_admin_service.py`، `app/pages/admin_users.py`، قالب‌های `templates/admin/users*.html`، آیتم سایدبار واقعی.

**Gate:** تست‌های فاز سبز؛ سایدبار «مدیریت کاربران» بدون `href="#"`.

---

## فاز ۳ — رانندگان، شرکت‌ها و ناوگان — ✅ انجام شد

**تست‌ها:** `tests/test_admin_drivers.py`, `tests/test_admin_companies.py`
- لیست رانندگان + جست‌وجو (نام/پلاک/گواهینامه) + فیلتر ناوگان + شمارش سفر فعال
- لیست شرکت‌ها + جست‌وجو + فیلتر وضعیت + شمارش واقعی ناوگان از `fleet_vehicles`
- `POST /admin/companies/{id}/status`، `POST /admin/companies/{id}/reg-number` (ویرایش پروانه، `409` تکراری)
- CRUD خودرو ناوگان در پنل carrier (Phase 6) با تست سرویس مشترک

**پیاده‌سازی:** `carrier_profiles`, `fleet_vehicles`, `driver_profiles` + صفحات ادمین.

---

## فاز ۴ — شکایات و پشتیبانی (همهٔ نقش‌ها) — ✅ انجام شد

**تست‌ها:** `tests/test_support.py` (18 passed)
**پیاده‌سازی:** جدول `complaint_comments` (ADR 015، مایگریشن `a3c9e5f18b42`)، `app/services/support_service.py`،
`app/pages/support.py`، `app/pages/admin_complaints.py`، قالب‌های `support/index.html`،
`admin/complaints.html`، `admin/complaint_detail.html`. لینک‌های پشتیبانی در داشبورد راننده و پنل صاحب بار،
سایدبار و هدر ادمین و پیام‌های هدر، واقعی شدند. سوئیت کامل: ۳۳۳ passed / ۱۴۲ skipped / ۰ failed.
- `GET/POST /support` برای هر نقش (ایجاد تیکت واقعی)
- `GET /admin/complaints` با فیلتر وضعیت/اولویت + جست‌وجوی متن
- `POST /admin/complaints/{id}/reply` → `complaint_comments` + تغییر وضعیت + `resolved_at`
- `404` شناسه نامعتبر، `422` متن کوتاه، `403` نقش غیرمجاز

---

## فاز ۵ — مالی، فاکتورها و گزارش‌ها — ✅ انجام شد

**SPEC/PLAN اختصاصی:** `docs/SPEC-finance-reports.md`، `docs/PLAN-finance-reports.md` · **ADR:** `016`
**تست‌ها:** `tests/test_admin_finance.py` (۱۷ passed)
- KPI مالی از `wallet_transactions` و `cargos.price` رزروهای completed
- فیلتر نوع/وضعیت/بازه تاریخ + جست‌وجو
- `POST /admin/finance/payouts/{id}/settle` (قفل دکمه، `409` تسویهٔ تکراری)
- `GET /admin/reports/*.csv` با هدر درست و تعداد سطر برابر DB
- `422` بازهٔ معکوس

**پیاده‌سازی:** جدول‌های `wallet_transactions`, `invoices`, `bills_of_lading` (مایگریشن `e7a2b9c4d610`)،
`app/services/finance_service.py`، `app/pages/admin_finance.py`، `app/pages/admin_reports.py`، قالب‌های
`admin/finance.html` و `admin/reports.html`. مسیرها: `GET /admin/finance`،
`POST /admin/finance/payouts/{id}/settle`، `GET /admin/reports` و سه CSV
(`transactions.csv`، `cargos.csv`، `activity.csv`). سایدبار و میانبر «گزارش‌ها» واقعی شدند.

---

## فاز ۶ — پنل شرکت باربری (نقش carrier) — ✅ انجام شد

**SPEC/PLAN اختصاصی:** `docs/SPEC-carrier-panel.md`، `docs/PLAN-carrier-panel.md`
**تست‌ها:** `tests/test_carrier_panel.py` (۲۱ passed)
- `GET /dashboard` برای carrier → داشبورد carrier (نه v1)
- CRUD ناوگان (`/carrier/fleet`): create/edit/delete با اعتبارسنجی پلاک یکتا و ظرفیت
- لیست سفرها/اعزام‌ها، کیف پول، گزارش‌ها، پروفایل شرکت
- `403` برای نقش دیگر

---

## فاز ۷ — تکمیل پنل راننده — ✅ انجام شد

**SPEC/PLAN اختصاصی:** `docs/SPEC-driver-pages.md`، `docs/PLAN-driver-pages.md`
**تست‌ها:** `tests/test_driver_pages.py` (۲۳ passed)
- `/driver/trips`: تب فعال/تکمیل‌شده، شمارش، صفحه‌بندی؛ `POST /driver/trips/{id}/complete`
  (تغییر `confirmed → completed`، واریز کرایه، تراکنش `TRP-*`، `system_logs`؛ دوباره‌کلیک → ۴۰۹)
- `/driver/wallet`: موجودی، جمع درآمد/تسویه، گردش حساب؛ `POST /driver/wallet/withdraw`
  (کسر فوری موجودی با شرط کافی بودن، ردیف `pending` با `WD-*`؛ ورودی نامعتبر → ۴۲۲)
- `/driver/profile`: نمایش کد ملی و ویرایش نام/ناوگان/پلاک/گواهینامه روی `users` + `driver_profiles`
  (گواهینامهٔ تکراری → ۴۰۹، اعتبارسنجی → ۴۲۲)
- `/driver/reports`: درآمد، تعداد سفر، تناژ، میانگین کرایه، ۶ ماه شمسی، ۵ مسیر پرتردد
- ناوبری پایین و کاشی‌های «تاریخچه سفرها»/«تسویه حساب و درآمد» واقعی شدند؛ «تنظیمات» هنوز placeholder
- `403` برای نقش دیگر و `303` برای کاربر ناشناس (بررسی زندهٔ هر چهار مسیر)

**انحراف ثبت‌شده:** جدول `driver_preferences` ساخته نشد؛ ویرایش پروفایل فقط `users` و `driver_profiles`
را همگام می‌کند. دلیل: هیچ فیلدی در این فاز به تنظیمات ترجیحی نیاز نداشت و مایگریشن جدید لازم نبود.

---

## فاز ۸ — تکمیل پنل صاحب بار — ✅ انجام شد

**SPEC/PLAN اختصاصی:** `docs/SPEC-shipper-pages.md`، `docs/PLAN-shipper-pages.md`
**تست‌ها:** `tests/test_shipper_pages.py` (۳۴ مورد؛ ۳۳ passed + ۱ skip مشترک‌دیتابیس)
- `/shipper/track`: خط زمانی پنج‌مرحله‌ای از `bookings` + `bills_of_lading` + `warehouses`،
  شمارهٔ بارنامه، درصد پیشرفت، جست‌وجو؛ فقط بارهای خود صاحب بار
- `/shipper/orders`: فیلتر پنج‌حالته (`all/waiting/in_transit/delivered/cancelled`)، جست‌وجو، طبقه‌بندی
  و صفحه‌بندی؛ علامت `data-order-locked` برای بار دارای رزرو فعال
- `/shipper/payments`: موجودی کیف پول، فاکتورهای `invoices`، گردش `wallet_transactions`، خلاصهٔ
  پرداخت‌نشده/پرداخت‌شده و حالت خالی؛ فقط دادهٔ خود کاربر
- `/shipper/settings`: نمایش تلفن/کد ملی و ویرایش نام + ترجیح نوع بار با `303`، پیام فارسی،
  `system_logs` (`shipper.profile_updated`) و `422` برای ورودی نامعتبر
- ویرایش بار (`GET/POST /shipper/cargos/{id}/edit`): مالکیت `403`/`404`، رزرو فعال `409`،
  اعتبارسنجی `CargoCreate` با `422` و حفظ مقادیر، لاگ `cargo.updated`
- لغو بار (`POST /shipper/cargos/{id}/delete`): `status = cancelled` با `UPDATE` شرطی و
  `NOT EXISTS(رزرو فعال)`؛ تکرار `409` (`cargo_already_cancelled`)، لاگ `cargo.cancelled`
- رانندگان پیشنهادی: فقط رانندگان فعال با هر دو مدرک `approved`، شمارش سفر تکمیل‌شده از DB،
  فیلتر نوع خودرو؛ تلفن و کد ملی نمایش داده نمی‌شود
- `403` برای راننده/شرکت/مدیر و `303` برای مهمان (همهٔ مسیرها)
- سایدبار: پنج آیتم `track`/`drivers`/`orders`/`payments`/`settings` و لینک «مشاهده پرداخت‌ها»
  در کارت درآمد واقعی شدند؛ `active_key` برای حالت فعال منو
- بدون مایگریشن و بدون تغییر schema؛ فقط جدول‌های موجود

**شواهد:** `pytest tests/test_shipper_pages.py tests/test_shipper_dashboard.py` →
**۵۴ passed / ۱ skipped** · سوئیت کامل: **۴۷۲ passed / ۱۴۳ skipped / ۰ failed** (لاگ `/tmp/suite_shipper.log`)
· بررسی زنده: هر پنج مسیر برای صاحب بار `200`، مهمان `303`، راننده `403`؛ هر پنج صفحه در مرورگر بازبینی شد
**فایل‌های جدید:** `app/services/shipper_pages_service.py`، `app/pages/shipper_pages.py`،
`templates/shipper/{track,orders,payments,settings,suggested_drivers,cargo_edit,_app_header}.html`،
`tests/test_shipper_pages.py`، `docs/SPEC-shipper-pages.md`، `docs/PLAN-shipper-pages.md`
**فایل‌های تغییر‌یافته:** `app/main.py`، `app/services/errors.py` (۳ خطای دامنه)،
`app/pages/__init__.py` (۳ پیام flash)، `templates/shipper/_sidebar.html`،
`templates/shipper/_income_support.html`، `tests/test_shipper_dashboard.py`

---

## فاز ۹ — تنظیمات سیستم و لاگ فعالیت — ✅ انجام شد

**SPEC/PLAN اختصاصی:** `docs/SPEC-admin-settings-activity.md` · **ADR:** `017`
**تست‌ها:** `tests/test_admin_settings_activity.py` (۲۲ مورد)
- `/admin/settings`: جدول جدید `system_settings` (مایگریشن `f18b3d6c2a71`) با چهار کلید مجاز
  `min_withdraw_toman`, `max_doc_bytes`, `max_cargo_weight_kg`, `admin_registration_enabled`؛
  درج مقادیر پیش‌فرض در نبود ردیف، بازهٔ عددی هر کلید، `422` برای عدد/بولین نامعتبر با حفظ مقدار قبلی،
  نادیده گرفتن کلید ناشناس، `303` با پیام فارسی، و نوشتن `settings.updated` در `system_logs`
  فقط هنگام تغییر واقعی مقدار
- مقادیر محیطی (`SECRET_KEY`, `ADMIN_CODE`) نه در جدول‌اند نه در صفحه؛ فقط هدف کاربردشان نمایش داده می‌شود
- `/admin/activity`: جدول فقط‌خواندنی `system_logs` با برچسب فارسی عملیات و موجودیت (کد ناشناس escape‌شده)،
  فیلتر `action`/`entity_type`/`actor_id`/بازهٔ تاریخ، صفحه‌بندی با `limit ≤ 100` (`limit=101` → `422`)،
  بازهٔ معکوس `422`، کاشی‌های «کل رویدادها» و «۲۴ ساعت اخیر» از `COUNT` مستقیم، و حالت خالی
- لینک‌های سایدبار «تنظیمات سیستم» و «لاگ فعالیت‌ها» و لینک «همه فعالیت‌ها» در کارت داشبورد ادمین واقعی شدند
- انحراف ثبت‌شده: مقادیر ذخیره‌شده روی اعتبارسنجی موجود (وزن بار، حجم مدرک، حداقل تسویه) اعمال نشد

**شواهد:** `pytest tests/test_admin_settings_activity.py tests/test_admin_dashboard.py` → **۶۰ passed**
**فایل‌های جدید:** `app/services/settings_service.py`، `app/services/activity_service.py`،
`app/pages/admin_settings.py`، `app/pages/admin_activity.py`، `templates/admin/settings.html`،
`templates/admin/activity.html`، `alembic/versions/f18b3d6c2a71_admin_settings.py`،
`tests/test_admin_settings_activity.py`، `docs/SPEC-admin-settings-activity.md`، `docs/adr/017-system-settings.md`
**فایل‌های تغییر‌یافته:** `app/models.py` (`SystemSetting`)، `app/services/errors.py` (`InvalidSettingValue`)،
`app/pages/__init__.py` (`settings_saved`)، `app/main.py` (دو روتر)، `templates/admin/_sidebar.html`،
`templates/admin/_activities.html`، `tests/test_admin_dashboard.py`

---

## فاز ۱۰ — صیقل نهایی: واکنش‌گرایی، UX، مستندات

1. [ ] بازبینی همهٔ قالب‌ها: `sm:`/`lg:`، ناوبری افقی موبایل، `min-h-11`، `focus-visible`
2. [ ] حذف تمام `href="#"` و `data-future-route` باقی‌مانده (بررسی خودکار با تست)
3. [ ] تست کلان: هر آیتم منوی همهٔ نقش‌ها `200` برمی‌گرداند
4. [ ] به‌روزرسانی `docs/dashboard-specification.md` (وضعیت Implemented + جدول endpointها)، `docs/role-permission-matrix.md`، `docs/SRS.md`
5. [ ] سوئیت کامل SQLite + PG (شامل `test_booking_concurrency.py` ×۳)
6. [ ] بروزرسانی `APP_VERSION`

---

## Evidence — 2026-12-09

| مورد | نتیجه |
|---|---|
| `pytest tests/test_rbac.py` | **19 passed** |
| `pytest tests/test_admin_users.py` | **18 passed** |
| `pytest tests/` (SQLite) | **244 passed / 142 skipped / 0 failed** (baseline: 207/142) |
| مایگریشن SQLite | `upgrade → check (No new upgrade operations) → downgrade -1 → upgrade → check` پاک |
| PostgreSQL | **اجرا نشد**: نصب محلی `pgsql/` هنگام هر اتصال با `0xC0000142` کرش می‌کند |
| فایل‌های جدید | `app/auth/permissions.py`, `app/services/rbac_service.py`, `app/services/user_admin_service.py`, `app/pages/admin_users.py`, `templates/admin/users.html`, `alembic/versions/9c1d4f7a2b55_…py` |
| فایل‌های تغییر‌یافته | `app/models.py` (۵ جدول + event نقش اصلی), `app/auth/security.py` (jti + ابطال نشست), `app/auth/routes.py` (ثبت نشست + ابطال در خروج), `app/pages/__init__.py` (global `has_permission` + پیام‌های flash), `app/main.py` (روتر), `templates/admin/_sidebar.html` (لینک واقعی + `active_key`), `templates/admin/_quick_management.html` |
| تست‌های به‌روزشده | `tests/test_admin_dashboard.py` (آیتم‌های «مدیریت کاربران»، «رانندگان» و «شرکت‌ها» دیگر placeholder نیستند) |
| فاز ۳ — تست‌ها | `tests/test_admin_drivers.py` + `tests/test_admin_companies.py` → **28 passed** |
| فاز ۳ — مایگریشن | `b7e2c8a41d90`؛ backfill: ۱۶ پروفایل راننده، ۸۹ پروفایل شرکت، ۰ خودرو |
| فاز ۳ — فایل‌های جدید | `app/services/fleet_service.py`, `app/services/driver_admin_service.py`, `app/services/company_admin_service.py`, `app/pages/admin_drivers.py`, `app/pages/admin_companies.py`, `templates/admin/drivers.html`, `templates/admin/companies.html`, `templates/admin/company_detail.html`, `docs/adr/013-driver-carrier-profiles-and-fleet.md` |
| فاز ۵ — تست‌ها | `tests/test_admin_finance.py` → **۱۷ passed** |
| فاز ۵ — سوئیت کامل | **۳۹۱ passed / ۱۴۲ skipped / ۰ failed** |
| فاز ۵ — مایگریشن | `e7a2b9c4d610`؛ `upgrade → check → downgrade -1 → upgrade → check` پاک |
| فاز ۵ — فایل‌های جدید | `app/services/finance_service.py`, `app/pages/admin_finance.py`, `app/pages/admin_reports.py`, `templates/admin/finance.html`, `templates/admin/reports.html`, `docs/adr/016-finance-ledger-invoices-and-bills-of-lading.md` |
| فاز ۶ — تست‌ها | `tests/test_carrier_panel.py` → **۲۱ passed** |
| فاز ۶ — سوئیت کامل | **۴۱۲ passed / ۱۴۲ skipped / ۰ failed** |
| فاز ۶ — فایل‌های جدید | `app/services/carrier_service.py`, `app/pages/carrier.py`, `templates/carrier/*` (۷ فایل), `docs/SPEC-carrier-panel.md`, `docs/PLAN-carrier-panel.md` |
| فاز ۵ — بررسی زنده | `/admin/finance` = 200 با ۹ تراکنش و ۶ ماه نمودار؛ بازهٔ معکوس ۴۲۲؛ تسویه ۳۰۳، تسویهٔ دوباره ۴۰۹، مرجع کوتاه ۴۲۲، شناسهٔ ناموجود ۴۰۴؛ CSV با BOM و `text/csv`؛ راننده ۴۰۳ |

## معیارهای کیفیت در هر فاز

- صفر تست قرمز؛ صفر رگرسیون در سوئیت کامل
- هر مسیر جدید: تست دسترسی مثبت و منفی
- صفر داده ساختگی در کد تولیدی و قالب‌ها
- هر فرم نوشتن: PRG + پیام فارسی + `system_logs`
- هر مایگریشن: `upgrade → check → downgrade -1 → upgrade → check` روی SQLite و PostgreSQL

## ترتیب پیشنهادی اجرا

فاز ۰ → ۱ → ۲ → ۳ → ۴ → ۵ → ۶ → ۷ → ۸ → ۹ → ۱۰ (ترتیبی که در بالا آمده؛ RBAC و CRUD کاربران اولویت اول کاربر است).
