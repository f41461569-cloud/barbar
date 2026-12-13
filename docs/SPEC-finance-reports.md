# SPEC — فاز ۵: مالی، فاکتورها و گزارش‌ها

**وضعیت:** Approved — 2026-12-13
**مرجع:** `docs/PLAN-professor-checklist.md` فاز ۵ · `docs/dashboard-specification.md` §A.6 · `docs/role-permission-matrix.md` §۱۷–۱۹
**محدودیت‌ها:** SQLite موجود، بدون داده ساختگی، بدون بازطراحی، افزودن فقط جدول‌های جدید (بدون تغییر جدول‌های فعلی)

---

## ۱. هدف

پنل مالی مدیریت (`/admin/finance`) و صفحهٔ گزارش‌ها (`/admin/reports`) با دادهٔ واقعی:
دفتر کل کیف پول، فاکتورهای صاحبان کالا، صف تسویه، شاخص‌های مالی و خروجی CSV.

---

## ۲. مدل داده (ADR 016)

| جدول | ستون‌های کلیدی | قیدها |
|---|---|---|
| `wallet_transactions` | `user_id`, `booking_id` (nullable), `tx_type`, `amount`, `description`, `reference`, `status`, `created_at` | `tx_type IN ('credit','withdraw')`، `amount > 0`، `status IN ('pending','completed','failed')`، ایندکس `(user_id, created_at)` و `(status, created_at)` |
| `invoices` | `invoice_number` (unique), `shipper_id`, `cargo_id` (unique), `amount`, `status`, `issued_at`, `paid_at` | `amount >= 0`، `status IN ('unpaid','paid','cancelled')` |
| `bills_of_lading` | `booking_id` (unique), `bol_number` (unique), `status`, `issued_at`, `loaded_at`, `delivered_at` | `status IN ('issued','loaded','in_transit','delivered','cancelled')` |

- مبالغ `NUMERIC(14,0)` تومان؛ هیچ مقدار اعشاری.
- هیچ ردیفی ویرایش یا حذف نمی‌شود؛ فقط تسویه وضعیت `pending` را `completed` می‌کند.
- `bills_of_lading` در این فاز فقط ساخته می‌شود (UI در فاز ۸).

## ۳. مسیرها

| مسیر | مجوز | رفتار |
|---|---|---|
| `GET /admin/finance` | `finance:manage` | KPI + دو جدول (تراکنش‌ها، فاکتورها) + فیلتر + صفحه‌بندی |
| `POST /admin/finance/payouts/{id}/settle` | `finance:manage` | `pending → completed` با مرجع پایا/شبا، `system_logs`، `303` |
| `GET /admin/reports` | `report:read` | خلاصهٔ اعداد + کارت‌های دانلود CSV |
| `GET /admin/reports/transactions.csv` | `report:read` | `text/csv; charset=utf-8` با BOM |
| `GET /admin/reports/cargos.csv` | `report:read` | همان |
| `GET /admin/reports/activity.csv` | `report:read` | همان |

## ۴. نیازمندی‌های قابل‌آزمون

| # | نیازمندی | معیار پذیرش |
|---|---|---|
| F1 | KPI واقعی | «ارزش کرایهٔ تکمیل‌شده»، «موجودی کل کیف پول‌ها»، «تسویهٔ انجام‌شده»، «تسویهٔ در انتظار» برابر `SUM` مستقیم DB |
| F2 | فیلتر تراکنش | `q` (نام/تلفن/شمارهٔ مرجع)، `tx_type`، `status`، `date_from`، `date_to`؛ پارامترها در URL می‌مانند |
| F3 | بازهٔ معکوس | `date_from > date_to` → `422` با پیام فارسی |
| F4 | تسویه | `303` و وضعیت `completed` و `reference` ثبت‌شده و `system_logs` نوشته‌شده |
| F5 | تسویهٔ تکراری | `409` (`payout_already_settled`) |
| F6 | شناسه ناموجود | `404` |
| F7 | مرجع نامعتبر | `422` (کمتر از ۸ یا بیشتر از ۵۰ کاراکتر) |
| F8 | فاکتورها | جدول فاکتور با شماره، صاحب کالا، بار، مبلغ و وضعیت؛ فیلتر وضعیت |
| F9 | CSV | هدر `Content-Type: text/csv; charset=utf-8`، BOM، تعداد سطر داده = `COUNT(*)` همان جدول |
| F10 | دسترسی | راننده → `403`؛ مهمان → `303 /auth/login` |
| F11 | منو | آیتم‌های «مدیریت مالی» و «گزارش‌ها» در سایدبار و میانبرهای داشبورد `href` واقعی دارند |
| F12 | حالت خالی | «در بازهٔ انتخاب‌شده تراکنش مالی ثبت نشده است.» |
| F13 | نمودار | نمودار ۶ ماههٔ واریز در برابر تسویه از دادهٔ واقعی |

## ۵. خارج از محدوده

- پرداخت آنلاین/درگاه بانکی؛ ویرایش یا حذف تراکنش‌ها؛ صدور خودکار فاکتور؛ UI بارنامه.
