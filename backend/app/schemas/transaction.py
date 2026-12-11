from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator
from app.utils.constants import MAX_FINANCIAL_AMOUNT


def _parse_decimal_amount(value: Any) -> Decimal:
    if isinstance(value, bool):
        raise ValueError("Amount must be a numeric value.")
    try:
        dec = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError("Amount must be a valid decimal number.") from exc

    if not dec.is_finite():
        raise ValueError("Amount must be finite.")
    if dec <= Decimal("0"):
        raise ValueError("Amount must be greater than zero.")
    if dec > MAX_FINANCIAL_AMOUNT:
        raise ValueError("Amount exceeds maximum allowed value.")

    # Reject > 2 decimal places
    exponent = dec.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -2:
        raise ValueError("Amount cannot have more than two decimal places.")

    return dec.quantize(Decimal("0.01"))


def _parse_uuid(value: Any) -> str:
    try:
        return str(uuid.UUID(str(value).strip()))
    except (ValueError, TypeError) as exc:
        raise ValueError("Must be a valid UUID.") from exc


class TransactionCreateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=1, max_length=120)
    amount: Decimal
    transaction_type: Literal["income", "expense"]
    category_id: str
    transaction_date: date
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


class TransactionUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: Optional[str] = Field(default=None, min_length=1, max_length=120)
    amount: Optional[Decimal] = None
    transaction_type: Optional[Literal["income", "expense"]] = None
    category_id: Optional[str] = None
    transaction_date: Optional[date] = None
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
