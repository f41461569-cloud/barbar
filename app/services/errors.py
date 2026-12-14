"""Domain exceptions shared by the API and page layers.

Each exception carries the HTTP status, a stable snake_case ``code`` and the
Persian ``message`` returned inside ``{"detail": {"code", "message"}}``
(docs/SPEC-core.md §12).
"""

from __future__ import annotations


class DomainError(Exception):
    status_code = 400
    code = "bad_request"
    message = "درخواست نامعتبر است."

    def __init__(self, message: str | None = None) -> None:
        if message is not None:
            self.message = message
        super().__init__(self.message)


class Unauthorized(DomainError):
    status_code = 401
    code = "unauthorized"
    message = "برای ادامه باید وارد حساب خود شوید."


class Forbidden(DomainError):
    status_code = 403
    code = "forbidden"
    message = "شما به این بخش دسترسی ندارید."


class DriverNotVerified(DomainError):
    status_code = 403
    code = "driver_not_verified"
    message = "برای رزرو بار، ابتدا مدارک شما باید تأیید شود."


class CargoNotFound(DomainError):
    status_code = 404
    code = "cargo_not_found"
    message = "بار مورد نظر یافت نشد."


class CargoUnavailable(DomainError):
    status_code = 409
    code = "cargo_unavailable"
    message = "این بار در همین لحظه توسط راننده دیگری رزرو شد."


class DocumentNotFound(DomainError):
    status_code = 404
    code = "document_not_found"
    message = "مدرک مورد نظر یافت نشد."


class DocumentFileMissing(DomainError):
    status_code = 404
    code = "document_file_missing"
    message = "فایل مدرک روی سرور موجود نیست."


class DocumentVersionConflict(DomainError):
    status_code = 409
    code = "document_version_conflict"
    message = "این مدرک پس از بازکردن شما تغییر کرده است؛ صفحه را تازه کنید."


class DocumentUploadConflict(DomainError):
    status_code = 409
    code = "document_upload_conflict"
    message = "بارگذاری هم‌زمان برای این مدرک رخ داد؛ دوباره تلاش کنید."


class InvalidDocType(DomainError):
    status_code = 422
    code = "invalid_doc_type"
    message = "نوع مدرک باید گواهینامه یا کارت ملی باشد."


class InvalidFile(DomainError):
    status_code = 422
    code = "invalid_file"
    message = "فایل انتخاب‌شده خالی یا نامعتبر است."


class FileTooLarge(DomainError):
    status_code = 413
    code = "file_too_large"
    message = "حجم فایل نباید بیشتر از ۵ مگابایت باشد."


class UnsupportedFileType(DomainError):
    status_code = 415
    code = "unsupported_file_type"
    message = "فقط PDF، JPG و PNG مجاز است."


class UserNotFound(DomainError):
    status_code = 404
    code = "user_not_found"
    message = "کاربر مورد نظر یافت نشد."


class InvalidStatusReason(DomainError):
    status_code = 422
    code = "invalid_status_reason"
    message = "دلیل تغییر وضعیت باید بین ۳ تا ۵۰۰ کاراکتر باشد."


class SelfStatusChange(DomainError):
    status_code = 422
    code = "self_status_change"
    message = "نمی‌توانید وضعیت حساب خود را تغییر دهید."


class InvalidRbacChange(DomainError):
    status_code = 422
    code = "invalid_role_change"
    message = "تغییر نقش کاربر مجاز نیست."


class CompanyNotFound(DomainError):
    status_code = 404
    code = "company_not_found"
    message = "شرکت باربری مورد نظر یافت نشد."


class DuplicateRegNumber(DomainError):
    status_code = 409
    code = "duplicate_reg_number"
    message = "این شماره پروانه قبلاً برای شرکت دیگری ثبت شده است."


class InvalidRegNumber(DomainError):
    status_code = 422
    code = "invalid_reg_number"
    message = "شماره پروانه باید بین ۳ تا ۵۰ کاراکتر باشد."


class VehicleNotFound(DomainError):
    status_code = 404
    code = "vehicle_not_found"
    message = "خودروی ناوگان مورد نظر یافت نشد."


class DuplicatePlate(DomainError):
    status_code = 409
    code = "duplicate_plate"
    message = "این پلاک قبلاً در ناوگان این شرکت ثبت شده است."


class InvalidVehicleData(DomainError):
    status_code = 422
    code = "invalid_vehicle_data"
    message = "اطلاعات خودرو معتبر نیست."


class ComplaintNotFound(DomainError):
    status_code = 404
    code = "complaint_not_found"
    message = "تیکت پشتیبانی مورد نظر یافت نشد."


class InvalidComplaintText(DomainError):
    status_code = 422
    code = "invalid_complaint_text"
    message = "متن یا وضعیت تیکت معتبر نیست."


class PayoutNotFound(DomainError):
    status_code = 404
    code = "payout_not_found"
    message = "درخواست تسویهٔ مورد نظر یافت نشد."


class PayoutAlreadySettled(DomainError):
    status_code = 409
    code = "payout_already_settled"
    message = "این درخواست تسویه قبلاً پرداخت یا بسته شده است."


class InvalidPayoutReference(DomainError):
    status_code = 422
    code = "invalid_payout_reference"
    message = "شمارهٔ پیگیری باید بین ۸ تا ۵۰ کاراکتر باشد."


class InvalidDateRange(DomainError):
    status_code = 422
    code = "invalid_date_range"
    message = "بازهٔ تاریخ نامعتبر است: تاریخ شروع باید قبل از تاریخ پایان باشد."


class VehicleOnTrip(DomainError):
    status_code = 409
    code = "vehicle_on_trip"
    message = "خودروی در حال سفر را نمی‌توان از مسیر خارج کرد؛ ابتدا سفر را کامل کنید."


class InvalidCompanyProfile(DomainError):
    status_code = 422
    code = "invalid_company_profile"
    message = "اطلاعات شرکت معتبر نیست."


class TripNotFound(DomainError):
    status_code = 404
    code = "trip_not_found"
    message = "سفر مورد نظر یافت نشد."


class TripAlreadyCompleted(DomainError):
    status_code = 409
    code = "trip_already_completed"
    message = "این سفر قبلاً تکمیل شده است."


class InvalidWithdrawal(DomainError):
    status_code = 422
    code = "invalid_withdrawal"
    message = "درخواست تسویه معتبر نیست."


class InvalidDriverProfile(DomainError):
    status_code = 422
    code = "invalid_driver_profile"
    message = "اطلاعات پروفایل معتبر نیست."


class DuplicateLicense(DomainError):
    status_code = 409
    code = "duplicate_license"
    message = "این شماره گواهینامه قبلاً ثبت شده است."


class CargoLocked(DomainError):
    status_code = 409
    code = "cargo_locked"
    message = "این بار رزرو فعال یا سابقهٔ سفر دارد و قابل ویرایش یا لغو نیست."


class CargoAlreadyCancelled(DomainError):
    status_code = 409
    code = "cargo_already_cancelled"
    message = "این بار قبلاً لغو شده است."


class InvalidShipperProfile(DomainError):
    status_code = 422
    code = "invalid_shipper_profile"
    message = "اطلاعات پروفایل صاحب بار معتبر نیست."


class InvalidSettingValue(DomainError):
    status_code = 422
    code = "invalid_setting_value"
    message = "مقدار تنظیمات معتبر نیست."


class InvalidRejectionReason(DomainError):
    status_code = 422
    code = "invalid_rejection_reason"
    message = "برای رد مدرک، دلیل را وارد کنید."
