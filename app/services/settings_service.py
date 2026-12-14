"""Editable system settings for ``/admin/settings`` (SPEC A.8, ADR 017).

Only the keys in ``SETTING_DEFINITIONS`` are accepted. Every real change writes
one ``system_logs`` row (``settings.updated``). Environment secrets never enter
this table and are never rendered by the page.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models import SystemLog, SystemSetting, User
from app.services.errors import InvalidSettingValue

SECRET_KEYS = (
    ("SECRET_KEY", "کلید امضای نشست"),
    ("ADMIN_CODE", "کد ثبت‌نام و ورود مدیر"),
)


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    label: str
    value_type: str
    default: str
    unit: str = ""
    minimum: int | None = None
    maximum: int | None = None
    help: str = ""

    def normalize(self, raw: str | None) -> str:
        """Return the stored form of ``raw`` or raise ``InvalidSettingValue``."""

        text = "" if raw is None else str(raw).strip()
        if self.value_type == "boolean":
            lowered = text.lower()
            if lowered in ("1", "true", "on", "yes"):
                return "1"
            if lowered in ("0", "false", "off", "no"):
                return "0"
            raise InvalidSettingValue(f"مقدار «{self.label}» باید بله یا خیر باشد.")

        if self.value_type == "integer":
            try:
                value = int(text.replace(",", "").replace("٬", ""))
            except (TypeError, ValueError) as exc:
                raise InvalidSettingValue(
                    f"مقدار «{self.label}» باید عدد صحیح باشد."
                ) from exc
            if self.minimum is not None and value < self.minimum:
                raise InvalidSettingValue(
                    f"مقدار «{self.label}» نباید کمتر از {self.minimum:,} باشد."
                )
            if self.maximum is not None and value > self.maximum:
                raise InvalidSettingValue(
                    f"مقدار «{self.label}» نباید بیشتر از {self.maximum:,} باشد."
                )
            return str(value)

        if not 1 <= len(text) <= 300:
            raise InvalidSettingValue(f"مقدار «{self.label}» معتبر نیست.")
        return text


SETTING_DEFINITIONS: dict[str, SettingDefinition] = {
    "min_withdraw_toman": SettingDefinition(
        key="min_withdraw_toman",
        label="حداقل مبلغ تسویه",
        value_type="integer",
        default="100000",
        unit="تومان",
        minimum=10_000,
        maximum=10_000_000,
        help="درخواست تسویهٔ کمتر از این مبلغ پذیرفته نمی‌شود.",
    ),
    "max_doc_bytes": SettingDefinition(
        key="max_doc_bytes",
        label="حداکثر حجم فایل مدرک",
        value_type="integer",
        default="5242880",
        unit="بایت",
        minimum=1_024,
        maximum=20_971_520,
        help="۵ مگابایت برابر ۵۲۴۲۸۸۰ بایت است.",
    ),
    "max_cargo_weight_kg": SettingDefinition(
        key="max_cargo_weight_kg",
        label="حداکثر وزن بار",
        value_type="integer",
        default="40000",
        unit="کیلوگرم",
        minimum=1,
        maximum=100_000,
        help="سقف وزن مجاز برای ثبت بار جدید.",
    ),
    "admin_registration_enabled": SettingDefinition(
        key="admin_registration_enabled",
        label="امکان ثبت‌نام مدیر",
        value_type="boolean",
        default="1",
        help="با خاموش بودن، ثبت‌نام مدیر جدید مسدود است.",
    ),
}


def _now() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def ensure_defaults(db: Session) -> None:
    """Insert the default row for every key that is still missing."""

    existing = {key for (key,) in db.query(SystemSetting.key).all()}
    missing = [
        SystemSetting(
            key=definition.key,
            value=definition.default,
            value_type=definition.value_type,
            description=definition.help,
        )
        for definition in SETTING_DEFINITIONS.values()
        if definition.key not in existing
    ]
    if not missing:
        return
    db.add_all(missing)
    db.commit()


def list_settings(db: Session) -> list[dict]:
    """Every defined key with its stored value and the last editor's name."""

    ensure_defaults(db)
    rows = {
        row.key: row
        for row in db.query(SystemSetting)
        .filter(SystemSetting.key.in_(list(SETTING_DEFINITIONS)))
        .all()
    }
    editor_ids = {row.updated_by_id for row in rows.values() if row.updated_by_id}
    editors = {
        user.id: user.name
        for user in (
            db.query(User).filter(User.id.in_(editor_ids)).all() if editor_ids else []
        )
    }

    result = []
    for definition in SETTING_DEFINITIONS.values():
        row = rows.get(definition.key)
        result.append(
            {
                "key": definition.key,
                "label": definition.label,
                "unit": definition.unit,
                "help": definition.help,
                "value_type": definition.value_type,
                "minimum": definition.minimum,
                "maximum": definition.maximum,
                "value": row.value if row is not None else definition.default,
                "updated_by": (
                    editors.get(row.updated_by_id, "—")
                    if row is not None and row.updated_by_id
                    else "—"
                ),
                "updated_at": row.updated_at if row is not None else None,
            }
        )
    return result


def get_setting(db: Session, key: str):
    """Parsed value for ``key`` (``int``/``bool``/``str``), default when absent."""

    definition = SETTING_DEFINITIONS.get(key)
    if definition is None:
        raise KeyError(key)
    row = db.get(SystemSetting, key)
    raw = row.value if row is not None else definition.default
    if definition.value_type == "integer":
        return int(raw)
    if definition.value_type == "boolean":
        return raw == "1"
    return raw


def update_settings(
    db: Session, *, actor: User, values: dict[str, str | None]
) -> list[str]:
    """Validate and store the submitted keys; return the keys that changed."""

    ensure_defaults(db)
    changed: list[str] = []
    for key, raw in values.items():
        definition = SETTING_DEFINITIONS.get(key)
        # A field the form did not submit is left as it is (partial form posts).
        if definition is None or raw is None:
            continue
        row = db.get(SystemSetting, key)
        if row is None:  # pragma: no cover - ensure_defaults just created it
            row = SystemSetting(key=key, value_type=definition.value_type)
            db.add(row)
        normalized = definition.normalize(raw)
        if row.value == normalized:
            continue
        row.value = normalized
        row.value_type = definition.value_type
        row.description = definition.help
        row.updated_by_id = actor.id
        row.updated_at = _now()
        changed.append(key)

    if not changed:
        db.rollback()
        return []

    labels = "، ".join(SETTING_DEFINITIONS[key].label for key in changed)
    db.add(
        SystemLog(
            actor_id=actor.id,
            action="settings.updated",
            entity_type="system_settings",
            entity_id=None,
            message=f"تنظیمات به‌روزرسانی شد: {labels}"[:300],
        )
    )
    db.commit()
    return changed
