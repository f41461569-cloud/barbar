# PLAN — فاز ۵: مالی، فاکتورها و گزارش‌ها

**SPEC مرجع:** `docs/SPEC-finance-reports.md`
**روش:** TDD — ابتدا `tests/test_admin_finance.py` (RED)، سپس پیاده‌سازی (GREEN).
**وضعیت:** DONE — ۱۷ تست فاز سبز؛ سوئیت کامل سبز

## گام ۰ — مستندسازی
1. [x] SPEC و PLAN (این فایل)
2. [x] ADR 016 برای سه جدول جدید
3. [x] تست‌ها نوشته شدند (RED)

## گام ۱ — مدل و مایگریشن
1. [x] `WalletTransaction`, `Invoice`, `BillOfLading` در `app/models.py`
2. [x] مایگریشن افزایشی `e7a2b9c4d610_finance_reports.py` (بدون تغییر جدول‌های موجود)
3. [x] `upgrade → check → downgrade -1 → upgrade → check` روی SQLite (پاک)

## گام ۲ — سرویس
1. [x] `app/services/finance_service.py`: `stats`, `list_transactions`, `list_invoices`,
   `monthly_series`, `settle_payout`, `date_bounds`
2. [x] خطاها در `app/services/errors.py`: `PayoutNotFound`, `PayoutAlreadySettled`,
   `InvalidPayoutReference`, `InvalidDateRange`

## گام ۳ — صفحات
1. [x] `app/pages/admin_finance.py` (GET finance + POST settle)
2. [x] `app/pages/admin_reports.py` (GET reports + سه CSV)
3. [x] `templates/admin/finance.html`, `templates/admin/reports.html`
4. [x] پیام‌های flash جدید (`payout_settled`)
5. [x] سایدبار: «مدیریت مالی» و «گزارش‌ها» واقعی؛ میانبر «گزارش‌ها» در داشبورد واقعی

## گام ۴ — تأیید
1. [x] `pytest tests/test_admin_finance.py` سبز (۱۷ passed)
2. [x] سوئیت کامل سبز
3. [x] بررسی زنده روی سرور: صفحه، فیلتر، تسویه، CSV
4. [x] به‌روزرسانی `PLAN-professor-checklist.md` و وضعیت SPEC
