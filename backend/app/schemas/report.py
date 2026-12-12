from datetime import date
from decimal import Decimal
import re
from typing import Any, Literal, Optional
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from app.schemas.transaction import _parse_uuid
from app.utils.constants import MAX_FINANCIAL_AMOUNT

REPORT_TYPES = ("complete", "expense", "income", "budget", "recurring")
EXPORT_FORMATS = ("pdf", "excel", "csv")
REPORT_PERIOD_PRESETS = ("daily", "weekly", "monthly", "quarterly", "half_yearly", "yearly", "custom")
SCHEDULE_FREQUENCIES = ("weekly", "monthly", "yearly")
COVERAGE_PERIODS = ("previous_period", "current_to_date")

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
TIME_REGEX = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)(?::([0-5]\d))?$")


def _parse_nonneg_decimal(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Amount filter must be numeric.")
    dec = Decimal(str(value).strip())
    if not dec.is_finite() or dec < Decimal("0"):
        raise ValueError("Amount filter must be >= 0.")
    if dec > MAX_FINANCIAL_AMOUNT:
        raise ValueError("Amount exceeds maximum allowed value.")
    exp = dec.as_tuple().exponent
    if isinstance(exp, int) and exp < -2:
        raise ValueError("Amount cannot have more than two decimal places.")
    return dec.quantize(Decimal("0.01"))


def _validate_tz(raw: Optional[str]) -> str:
    cleaned = (raw or "Asia/Kolkata").strip() or "Asia/Kolkata"
    try:
        ZoneInfo(cleaned)
        return cleaned
    except ZoneInfoNotFoundError:
        if cleaned == "Asia/Kolkata":
            return cleaned
        raise ValueError(f"Unsupported IANA timezone: {cleaned}")


def _validate_email(raw: str) -> str:
    cleaned = (raw or "").strip()
    if not cleaned or len(cleaned) > 254 or any(c in cleaned for c in ("\r", "\n", "\x00")):
        raise ValueError("Invalid email address.")
    if not EMAIL_REGEX.match(cleaned):
        raise ValueError("Invalid email address format.")
    return cleaned.lower()


def _validate_delivery_time(raw: str) -> str:
    cleaned = (raw or "").strip()
    m = TIME_REGEX.match(cleaned)
    if not m:
        raise ValueError("delivery_time must be HH:MM or HH:MM:SS (24-hour format).")
    sec = m.group(3) or "00"
    return f"{m.group(1)}:{m.group(2)}:{sec}"


class ReportGenerateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: Literal["complete", "expense", "income", "budget", "recurring"] = "complete"
    export_format: Literal["pdf", "excel", "csv"] = "pdf"
    period_preset: Literal["daily", "weekly", "monthly", "quarterly", "half_yearly", "yearly", "custom"] = "monthly"
    start_date: Optional[date] = None
    end_date: Optional[date] = None
    transaction_type: Optional[Literal["income", "expense"]] = None
    category_id: Optional[str] = None
    payment_method: Optional[
        Literal["upi", "cash", "debit_card", "credit_card", "net_banking", "bank_transfer", "other"]
    ] = None
    transaction_channel: Optional[Literal["online", "offline"]] = None
    min_amount: Optional[Decimal] = None
    max_amount: Optional[Decimal] = None

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_cat(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _parse_uuid(v)

    @field_validator("min_amount", "max_amount", mode="before")
    @classmethod
    def validate_bounds(cls, v: Any) -> Optional[Decimal]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _parse_nonneg_decimal(v)

    @model_validator(mode="after")
    def validate_ranges(self):
        if self.period_preset == "custom" or self.start_date is not None or self.end_date is not None:
            if self.start_date is None or self.end_date is None:
                raise ValueError("Both start_date and end_date are required for custom report ranges.")
            if self.end_date < self.start_date:
                raise ValueError("end_date cannot be earlier than start_date.")
        if self.min_amount is not None and self.max_amount is not None and self.max_amount < self.min_amount:
            raise ValueError("max_amount cannot be less than min_amount.")
        if self.report_type == "expense" and self.transaction_type == "income":
            raise ValueError("Cannot filter transaction_type='income' on an expense report.")
        if self.report_type == "income" and self.transaction_type == "expense":
            raise ValueError("Cannot filter transaction_type='expense' on an income report.")
        return self


class ReportScheduleCreateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: Literal["complete", "expense", "income", "budget", "recurring"] = "complete"
    frequency: Literal["weekly", "monthly", "yearly"] = "monthly"
    weekday: Optional[int] = Field(default=None, ge=1, le=7)
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31)
    month_of_year: Optional[int] = Field(default=None, ge=1, le=12)
    delivery_time: str = "09:00:00"
    timezone: str = "Asia/Kolkata"
    recipient_email: str
    export_format: Literal["pdf", "excel", "csv"] = "pdf"
    is_enabled: bool = True
    coverage_period: Literal["previous_period", "current_to_date"] = "previous_period"

    @field_validator("delivery_time")
    @classmethod
    def validate_time(cls, v: str) -> str:
        return _validate_delivery_time(v)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: str) -> str:
        return _validate_tz(v)

    @field_validator("recipient_email")
    @classmethod
    def validate_email_addr(cls, v: str) -> str:
        return _validate_email(v)

    @model_validator(mode="after")
    def normalize_cadence_fields(self):
        if self.frequency == "weekly":
            self.weekday = self.weekday or 1
            self.day_of_month = None
            self.month_of_year = None
        elif self.frequency == "monthly":
            self.weekday = None
            self.day_of_month = self.day_of_month or 1
            self.month_of_year = None
        elif self.frequency == "yearly":
            self.weekday = None
            self.day_of_month = self.day_of_month or 1
            self.month_of_year = self.month_of_year or 1
        return self


class ReportScheduleUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    report_type: Optional[Literal["complete", "expense", "income", "budget", "recurring"]] = None
    frequency: Optional[Literal["weekly", "monthly", "yearly"]] = None
    weekday: Optional[int] = Field(default=None, ge=1, le=7)
    day_of_month: Optional[int] = Field(default=None, ge=1, le=31)
    month_of_year: Optional[int] = Field(default=None, ge=1, le=12)
    delivery_time: Optional[str] = None
    timezone: Optional[str] = None
    recipient_email: Optional[str] = None
    export_format: Optional[Literal["pdf", "excel", "csv"]] = None
    is_enabled: Optional[bool] = None
    coverage_period: Optional[Literal["previous_period", "current_to_date"]] = None

    @field_validator("delivery_time")
    @classmethod
    def validate_time(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_delivery_time(v)

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_tz(v)

    @field_validator("recipient_email")
    @classmethod
    def validate_email_addr(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        return _validate_email(v)
