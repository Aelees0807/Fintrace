from datetime import date
from decimal import Decimal
from typing import Any, Literal, Optional
from pydantic import BaseModel, ConfigDict, field_validator, model_validator
from app.schemas.transaction import _parse_decimal_amount, _parse_uuid

BUDGET_PERIODS = ("weekly", "monthly", "quarterly", "yearly", "custom")
BUDGET_STATUSES = ("healthy", "warning", "critical", "exceeded")


class BudgetCreateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_type: Optional[Literal["overall", "category"]] = None
    category_id: Optional[str] = None
    amount: Decimal
    period: Literal["weekly", "monthly", "quarterly", "yearly", "custom"] = "monthly"
    start_date: date
    end_date: date

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Decimal:
        return _parse_decimal_amount(v)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _parse_uuid(v)

    @model_validator(mode="after")
    def validate_scope_and_dates(self):
        if self.end_date < self.start_date:
            raise ValueError("end_date cannot be earlier than start_date.")

        inferred_type = "overall" if self.category_id is None else "category"
        if self.budget_type is None:
            self.budget_type = inferred_type
        elif self.budget_type == "overall" and self.category_id is not None:
            raise ValueError("Overall budgets cannot be assigned a category_id.")
        elif self.budget_type == "category" and self.category_id is None:
            raise ValueError("Category budgets require a valid category_id.")

        return self


class BudgetUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_type: Optional[Literal["overall", "category"]] = None
    category_id: Optional[str] = None
    amount: Optional[Decimal] = None
    period: Optional[Literal["weekly", "monthly", "quarterly", "yearly", "custom"]] = None
    start_date: Optional[date] = None
    end_date: Optional[date] = None

    @field_validator("amount", mode="before")
    @classmethod
    def validate_amount(cls, v: Any) -> Optional[Decimal]:
        if v is None:
            return None
        return _parse_decimal_amount(v)

    @field_validator("category_id", mode="before")
    @classmethod
    def validate_category_id(cls, v: Any) -> Optional[str]:
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        return _parse_uuid(v)


class BudgetAlertPreferenceSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_alerts_enabled: bool
