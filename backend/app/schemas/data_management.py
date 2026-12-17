from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


class BackupRestorePreviewSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup: dict[str, Any]
    conflict_mode: Literal["skip", "error"] = "skip"


class BackupRestoreConfirmSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")

    backup: dict[str, Any]
    conflict_mode: Literal["skip", "error"] = "skip"
    confirm: bool = Field(...)
