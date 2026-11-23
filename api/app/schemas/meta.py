"""I/O models for the meta endpoints, and the error envelope every route uses on failure."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel


class Health(BaseModel):
    status: Literal["ok"]
    now: datetime  # the app clock, serialized as ISO-8601 UTC with a trailing Z


class ErrorBody(BaseModel):
    code: str
    message: str
    details: Any | None = None


class ErrorResponse(BaseModel):
    error: ErrorBody
