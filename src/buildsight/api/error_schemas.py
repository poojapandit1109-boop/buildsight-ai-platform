from pydantic import BaseModel, ConfigDict


class ErrorDetail(BaseModel):
    """Individual API validation error detail."""

    model_config = ConfigDict(extra="forbid")

    field: str
    message: str
    type: str


class ErrorBody(BaseModel):
    """Standardized API error information."""

    model_config = ConfigDict(extra="forbid")

    code: str
    message: str
    details: list[ErrorDetail] | None = None


class ErrorResponse(BaseModel):
    """Standardized API error response."""

    model_config = ConfigDict(extra="forbid")

    error: ErrorBody
    request_id: str
