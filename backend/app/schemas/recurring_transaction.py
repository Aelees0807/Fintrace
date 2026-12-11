from datetime import date
from decimal import Decimal
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.schemas.transaction import _parse_decimal_amount, _parse_uuid
from app.services.recurrence_scheduler import (
    FIXED_FREQUENCY_SPECS,
    REMINDER_DAYS_ALLOWED,
)


def _validate_timezone(raw: Optional[str]) -> Optional[str]:
    if raw is None:
        return None
    cleaned = raw.strip()
    if not cleaned:
        return "Asia/Kolkata"
    try:
        ZoneInfo(cleaned)
        return cleaned
    except ZoneInfoNotFoundError:
        if cleaned == "Asia/Kolkata":
            return cleaned
        raise ValueError(f"Unsupported IANA timezone: {cleaned}")


class RecurringTransactionCreateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    amount: Decimal
    transaction_type: Literal["income", "expense"]
    category_id: str
    payment_method: Literal[
        "upi",
        "cash",
        "debit_card",
        "credit_card",
        "net_banking",
        "bank_transfer",
        "other",
    ]
    transaction_channel: Optional[Literal["online", "offline"]] = None
    description: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)

    recurrence_frequency: Literal[
        "daily",
        "weekly",
        "biweekly",
        "monthly",
        "quarterly",
        "half_yearly",
        "yearly",
        "custom",
    ]
    recurrence_interval: int = Field(default=1, ge=1, le=365)
    recurrence_unit: Literal["days", "weeks", "months", "years"] = "months"

    start_date: date
    end_date: Optional[date] = None
    generation_mode: Literal["auto", "manual"] = "auto"
    reminder_days_before: Optional[int] = None
    timezone: str = "Asia/Kolkata"

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty.")
        return cleaned

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Decimal:
        return _parse_decimal_amount(v)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, v: Any) -> str:
        return _parse_uuid(v)

    @field_validator("description", "notes")
    @classmethod
    def clean_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None

    @field_validator("reminder_days_before")
    @classmethod
    def validate_reminder_days(cls, v: Optional[int]) -> Optional[int]:
        if v is None:
            return None
        if v not in REMINDER_DAYS_ALLOWED:
            raise ValueError("reminder_days_before must be 0, 1, 3, or 7 (or null).")
        return v

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: str) -> str:
        return _validate_timezone(v) or "Asia/Kolkata"

    @model_validator(mode="after")
    def validate_dates_and_cadence(self):
        if self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")
        if self.recurrence_frequency in FIXED_FREQUENCY_SPECS:
            interval, unit = FIXED_FREQUENCY_SPECS[self.recurrence_frequency]
            self.recurrence_interval = interval
            self.recurrence_unit = unit
        return self


class RecurringTransactionUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    apply_scope: Literal["future_only", "schedule_only"] = "future_only"
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    amount: Optional[Decimal] = None
    transaction_type: Optional[Literal["income", "expense"]] = None
    category_id: Optional[str] = None
    payment_method: Optional[
        Literal[
            "upi",
            "cash",
            "debit_card",
            "credit_card",
            "net_banking",
            "bank_transfer",
            "other",
        ]
    ] = None
    transaction_channel: Optional[Literal["online", "offline"]] = None
    description: Optional[str] = Field(default=None, max_length=500)
    notes: Optional[str] = Field(default=None, max_length=2000)
    recurrence_frequency: Optional[
        Literal[
            "daily",
            "weekly",
            "biweekly",
            "monthly",
            "quarterly",
            "half_yearly",
            "yearly",
            "custom",
        ]
    ] = None
    recurrence_interval: Optional[int] = Field(default=None, ge=1, le=365)
    recurrence_unit: Optional[Literal["days", "weeks", "months", "years"]] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    next_due_date: Optional[date] = None
    generation_mode: Optional[Literal["auto", "manual"]] = None
    reminder_days_before: Optional[int] = None
    timezone: Optional[str] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty.")
        return cleaned

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Optional[Decimal]:
        if v is None:
            return None
        return _parse_decimal_amount(v)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _parse_uuid(v)

    @field_validator("description", "notes")
    @classmethod
    def clean_optional_text(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        return cleaned if cleaned else None

    @field_validator("reminder_days_before")
    @classmethod
    def validate_reminder_days(cls, v: Optional[int]) -> Optional[int]:
        if v is None:
            return None
        if v not in REMINDER_DAYS_ALLOWED:
            raise ValueError("reminder_days_before must be 0, 1, 3, or 7 (or null).")
        return v

    @field_validator("timezone")
    @classmethod
    def validate_tz(cls, v: Optional[str]) -> Optional[str]:
        return _validate_timezone(v)


class OccurrenceConfirmSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_date: Optional[date] = None
    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    amount: Optional[Decimal] = None
    category_id: Optional[str] = None
    transaction_date: Optional[date] = None

    @field_validator("title")
    @classmethod
    def validate_title(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Title cannot be empty.")
        return cleaned

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Optional[Decimal]:
        if v is None:
            return None
        return _parse_decimal_amount(v)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, v: Any) -> Optional[str]:
        if v is None:
            return None
        return _parse_uuid(v)


class OccurrenceSkipSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_date: Optional[date] = None


class OccurrencePostponeSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scheduled_date: Optional[date] = None
    new_due_date: date


class ReminderPreferenceSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recurring_reminders_enabled: bool
