from typing import Literal, Optional
import uuid
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CategoryCreateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    type: Literal["income", "expense", "both"]
    icon: str = Field(default="circle-dot", min_length=1, max_length=40)
    color: str = Field(default="#0F766E", pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned

    @field_validator("icon")
    @classmethod
    def clean_icon(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Category icon cannot be empty.")
        return cleaned


class CategoryUpdateSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: Optional[str] = Field(default=None, min_length=1, max_length=60)
    type: Optional[Literal["income", "expense", "both"]] = None
    icon: Optional[str] = Field(default=None, min_length=1, max_length=40)
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("name")
    @classmethod
    def clean_name(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Category name cannot be empty.")
        return cleaned

    @field_validator("icon")
    @classmethod
    def clean_icon(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("Category icon cannot be empty.")
        return cleaned


class CategoryDeleteReassignSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reassign_to: Optional[str] = None

    @field_validator("reassign_to")
    @classmethod
    def validate_reassign_uuid(cls, v: Optional[str]) -> Optional[str]:
        if v is None or str(v).strip() == "":
            return None
        try:
            return str(uuid.UUID(str(v).strip()))
        except (ValueError, TypeError) as exc:
            raise ValueError("reassign_to must be a valid category UUID.") from exc
