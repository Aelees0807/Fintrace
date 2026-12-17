from datetime import time
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, field_validator

NOTIFICATION_CATEGORIES = ("transactions", "budgets", "reminders", "reports", "security")
NOTIFICATION_PRIORITIES = ("informational", "success", "warning", "critical")
ALLOWED_REMINDER_DAYS = (0, 1, 3, 7)
ALLOWED_RETENTION_DAYS = (30, 60, 90, 180, 365)
ALLOWED_LANGUAGES = ("en", "hi", "gu", "ta", "mr")


def _normalize_time_str(val: str | time | None) -> str | None:
    if val is None or val == "":
        return None
    if isinstance(val, time):
        return val.strftime("%H:%M:%S")
    cleaned = str(val).strip()
    parts = cleaned.split(":")
    if len(parts) == 2:
        cleaned = f"{cleaned}:00"
    try:
        parsed = time.fromisoformat(cleaned)
    except ValueError as exc:
        raise ValueError("Time must be formatted as HH:MM or HH:MM:SS.") from exc
    return parsed.strftime("%H:%M:%S")


class NotificationPreferencesUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    in_app_enabled: bool | None = None
    email_enabled: bool | None = None
    transaction_notifications: bool | None = None
    budget_alerts: bool | None = None
    recurring_reminders: bool | None = None
    report_notifications: bool | None = None
    security_notifications: bool | None = None
    optional_activity_notifications: bool | None = None

    email_budget_alerts: bool | None = None
    email_recurring_reminders: bool | None = None
    email_report_notifications: bool | None = None
    email_security_events: bool | None = None

    reminder_days_before: list[int] | None = None
    timezone: str | None = None
    preferred_language: Literal["en", "hi", "gu", "ta", "mr"] | None = None
    quiet_hours_enabled: bool | None = None
    quiet_hours_start: str | None = None
    quiet_hours_end: str | None = None
    retention_days: int | None = None

    @field_validator("security_notifications", "email_security_events")
    @classmethod
    def enforce_mandatory_security(cls, v: bool | None) -> bool | None:
        if v is False:
            raise ValueError("Security-critical and mandatory OTP verification notifications cannot be disabled.")
        return v

    @field_validator("reminder_days_before")
    @classmethod
    def validate_reminder_days(cls, v: list[int] | None) -> list[int] | None:
        if v is None:
            return None
        unique_sorted = sorted({int(d) for d in v})
        for d in unique_sorted:
            if d not in ALLOWED_REMINDER_DAYS:
                raise ValueError("reminder_days_before values must be within [0, 1, 3, 7].")
        return unique_sorted

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str | None) -> str | None:
        if v is None:
            return None
        cleaned = str(v).strip()
        try:
            ZoneInfo(cleaned)
        except ZoneInfoNotFoundError as exc:
            raise ValueError(f"Unsupported IANA timezone '{cleaned}'.") from exc
        return cleaned

    @field_validator("quiet_hours_start", "quiet_hours_end")
    @classmethod
    def validate_quiet_times(cls, v: str | None) -> str | None:
        return _normalize_time_str(v)

    @field_validator("retention_days")
    @classmethod
    def validate_retention(cls, v: int | None) -> int | None:
        if v is None:
            return None
        if int(v) not in ALLOWED_RETENTION_DAYS:
            raise ValueError(f"retention_days must be one of {ALLOWED_RETENTION_DAYS}.")
        return int(v)


class NotificationTestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    channel: Literal["in_app", "email", "both"] = "both"
    category: Literal["transactions", "budgets", "reminders", "reports", "security"] = "budgets"
