from typing import Literal
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


OTP_PURPOSES = ("DELETE_ALL_EXPENSES",)


class OtpRequestSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    purpose: Literal["DELETE_ALL_EXPENSES"] = "DELETE_ALL_EXPENSES"


class OtpVerifySchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    challenge_id: str
    otp: str = Field(..., min_length=6, max_length=6)
    purpose: Literal["DELETE_ALL_EXPENSES"] = "DELETE_ALL_EXPENSES"

    @field_validator("challenge_id")
    @classmethod
    def validate_challenge_uuid(cls, v: str) -> str:
        try:
            return str(uuid.UUID(str(v).strip()))
        except (TypeError, ValueError) as exc:
            raise ValueError("challenge_id must be a valid UUID.") from exc

    @field_validator("otp")
    @classmethod
    def validate_six_digit_otp(cls, v: str) -> str:
        cleaned = str(v).strip()
        if len(cleaned) != 6 or not cleaned.isdigit() or not cleaned.isascii():
            raise ValueError("OTP must consist of exactly 6 numeric digits.")
        return cleaned


class DeleteAllExpensesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    authorization_id: str = Field(..., min_length=20, max_length=256)

    @field_validator("authorization_id")
    @classmethod
    def validate_authorization_format(cls, v: str) -> str:
        cleaned = str(v).strip()
        if "." not in cleaned:
            raise ValueError("Invalid authorization reference format.")
        challenge_part, token_part = cleaned.split(".", 1)
        try:
            uuid.UUID(challenge_part)
        except (TypeError, ValueError) as exc:
            raise ValueError("Invalid authorization challenge reference.") from exc
        if len(token_part) < 16:
            raise ValueError("Invalid authorization token reference.")
        return f"{str(uuid.UUID(challenge_part))}.{token_part}"
