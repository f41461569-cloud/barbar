# SPEC — تنظیمات سیستم و لاگ فعالیت (فاز ۹)

**وضعیت:** Implemented — ۲۰۲۶-۱۲-۱۴
**تاریخ:** ۲۰۲۶-۱۲-۱۴
**مرجع:** `docs/PLAN-professor-checklist.md` فاز ۹ · `docs/dashboard-specification.md` بخش‌های A.8 و A.9 · ADR 011 (system_logs) و ADR 017 (system_settings)
**وابستگی:** FastAPI + SQLite (بدون Firebase). بدون تغییر در جدول‌های موجود.

---

## ۱. هدف و دامنه

1. صفحهٔ `/admin/settings` مقادیر پیکربندی عملیاتی را از جدول `system_settings` می‌خواند، با فرم صفحه ذخیره می‌کند و هر تغییر را در `system_logs` ثبت می‌کند.
2. صفحهٔ `/admin/activity` جدول `system_logs` را فقط‌خواندنی با فیلتر و صفحه‌بندی نمایش می‌دهد.
3. لینک‌های سایدبار ادمین («تنظیمات سیستم» و «لاگ فعالیت‌ها») و لینک «همه فعالیت‌ها» در کارت داشبورد واقعی می‌شوند؛ هیچ placeholder جدیدی ساخته نمی‌شود.

**خارج از دامنه:** ویرایش/حذف ردیف‌های `system_logs`، نمایش یا ویرایش مقادیر محیطی (`SECRET_KEY`, `ADMIN_CODE`), اعمال این کلیدها روی اعتبارسنجی ثبت بار/آپلود مدرک/برداشت (به بخش ۷ مراجعه کنید).

---

## ۲. مدل داده — جدول `system_settings`

| ستون | نوع | Nullable | پیش‌فرض | قید |
|---|---|---|---|---|
| `key` | `String(60)` | no | — | `PRIMARY KEY` |
| `value` | `String(300)` | no | — | — |
| `value_type` | `String(20)` | no | `string` | `CHECK IN ('string','integer','boolean','json')` |
| `description` | `String(300)` | yes | `NULL` | — |
| `updated_by_id` | `Integer` | yes | `NULL` | `FK users.id ON DELETE SET NULL` |
| `updated_at` | `DateTime` | no | `CURRENT_TIMESTAMP` | — |

مایگریشن `f18b3d6c2a71` (down_revision `e7a2b9c4d610`) فقط این جدول را می‌سازد و چهار ردیف پیش‌فرض را درج می‌کند:

| کلید | نوع | پیش‌فرض | بازهٔ مجاز | معنی |
|---|---|---|---|---|
| `min_withdraw_toman` | integer | `100000` | ۱۰٬۰۰۰ تا ۱۰٬۰۰۰٬۰۰۰ | حداقل مبلغ درخواست تسویه |
| `max_doc_bytes` | integer | `5242880` | ۱٬۰۲۴ تا ۲۰٬۹۷۱٬۵۲۰ | حداکثر حجم فایل مدرک (بایت) |
| `max_cargo_weight_kg` | integer | `40000` | ۱ تا ۱۰۰٬۰۰۰ | سقف وزن بار |
| `admin_registration_enabled` | boolean | `1` | `0` یا `1` | فعال بودن ثبت‌نام ادمین |

کلیدهای خارج از این فهرست نادیده گرفته می‌شوند (نه درج، نه خطا).

---

## ۳. سرویس `app/services/settings_service.py`

- `SETTING_DEFINITIONS: dict[str, SettingDefinition]` — ترتیب نمایش، نوع، پیش‌فرض، بازه و برچسب فارسی.
- `ensure_defaults(db)` — هر کلید تعریف‌شدهٔ غایب را با پیش‌فرض درج می‌کند (صفحه همیشه بدون رکورد سفارشی قابل استفاده است).
- `list_settings(db)` — پس از `ensure_defaults` ردیف‌ها را به ترتیب تعریف برمی‌گرداند.
- `get_setting(db, key)` — مقدار پارس‌شده (`int` / `bool` / `str`) یا پیش‌فرض در نبود ردیف.
- `update_settings(db, *, actor, values)` — فقط کلیدهای مجاز، اعتبارسنجی عدد/بولین، نوشتن فقط برای مقدار تغییر‌یافته، یک ردیف `system_logs` با `action = settings.updated`، `entity_type = system_settings`، `entity_id = id` کلید تغییر‌یافته، `updated_by_id` و `updated_at` جدید. مقدار نامعتبر → `InvalidSettingValue` (`422`, `invalid_setting_value`).

## ۴. سرویس `app/services/activity_service.py`

- `ACTION_LABELS` / `ENTITY_LABELS` — برچسب فارسی کدهای واقعی نوشته‌شده در فازهای ۱ تا ۹؛ کد ناشناس به‌صورت escape‌شده نمایش داده می‌شود.
- `list_logs(db, *, action, entity_type, actor_id, date_from, date_to, page, limit)` → `(rows, total)`، جدیدترین اول، `limit ≤ 100`. بازهٔ معکوس/نامعتبر → `InvalidDateRange` (`422`).
- `activity_stats(db)` → `{"total", "last_24h"}` از `COUNT` مستقیم.
- `known_actions(db)` / `known_entities(db)` → مقادیر متمایز واقعی برای فیلترهای کشویی.
- `relative_time` و `format_jalali` از `app.pages.admin_dashboard` / `app.pages.dashboard` بازاستفاده می‌شوند (بدون کد تکراری).

---

## ۵. مسیرها و دسترسی

| مسیر | متد | مجوز | نتیجه |
|---|---|---|---|
| `/admin/settings` | GET | `settings:manage` | نمایش کلیدها، مقادیر، نوع، توضیح، آخرین ویرایشگر |
| `/admin/settings` | POST | `settings:manage` | `303` به `?ok=settings_saved`؛ خطا `422` با همان صفحه و کادر `role="alert"` |
| `/admin/activity` | GET | `audit:read` | جدول لاگ با فیلتر `action`, `entity_type`, `actor_id`, `date_from`, `date_to`, `page`, `limit` |

میهمان → `303 /auth/login`؛ نقش غیرمجاز → `403` (صفحه `errors/403.html`). پارامتر نامعتبر (مثلاً `limit=101`) → `422`.

---

## ۶. رابط کاربری

**`templates/admin/settings.html`** — ریشه `data-admin-settings`؛ کارت «مقادیر محیطی» فقط نام کلیدهای محرمانه را با پیام «از متغیر محیطی خوانده می‌شود و در رابط وب نمایش داده نمی‌شود» نشان می‌دهد. هر کلید: `data-setting-key="<key>"`، برچسب، `input` با `name="<key>"` (نوع `number` برای عددی، `checkbox`/`select` برای بولین)، واحد، بازهٔ مجاز، توضیح و نام آخرین ویرایشگر. دکمهٔ ذخیره با `data-guard`.

**`templates/admin/activity.html`** — ریشه `data-admin-activity`؛ دو کاشی `data-activity-stat="total"` و `data-activity-stat="last_24h"`؛ جدول با سطر `data-activity-row="<id>"` شامل زمان جلالی + نسبی، اقدام‌کننده (یا «سامانه»)، برچسب اقدام، نوع/شناسهٔ موجودیت و پیام escape‌شده؛ فیلترهای کشویی از دادهٔ واقعی؛ صفحه‌بندی با `page`/`limit`؛ حالت خالی `data-activity-empty="1"`.

هر دو صفحه از `layouts/app_shell_sidebar.html` و `admin/_sidebar.html` با `active_key` درست استفاده می‌کنند.

---

## ۷. انحراف ثبت‌شده

مقادیر `system_settings` در این فاز فقط ذخیره و نمایش داده می‌شوند. اتصال آن‌ها به اعتبارسنجی (`CargoCreate.weight_kg`، `document_storage.MAX_FILE_SIZE`، `driver_pages_service.WITHDRAW_MIN`) انجام نشد، چون این سه ماژول مقدار ثابت ماژول دارند و تغییر آن‌ها در آخرین فاز ریسک رگرسیون در سوئیت موجود دارد. صفحه مقادیر واقعی را نشان می‌دهد و تغییر آن‌ها لاگ می‌شود؛ اعمال آن‌ها یک تغییر جداگانه است.

---

## ۸. معیار پذیرش

- تست‌های `tests/test_admin_settings_activity.py` سبز.
- `tests/test_admin_dashboard.py` به‌روزرسانی شود (دو لینک سایدبار و لینک کارت فعالیت واقعی هستند).
- سوئیت کامل بدون رگرسیون.
- مایگریشن روی SQLite: `upgrade → check → downgrade -1 → upgrade → check`.
