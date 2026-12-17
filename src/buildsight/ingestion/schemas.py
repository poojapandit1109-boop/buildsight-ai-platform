from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DrawingInspectionResponse(BaseModel):
    """Normalized inspection results for an architectural drawing."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str
    content_type: Literal["application/pdf", "image/png", "image/jpeg"]
    size_bytes: int = Field(gt=0)

    document_type: Literal["pdf", "image"]
    page_count: int | None = Field(default=None, ge=0)
    width: int | None = Field(default=None, gt=0)
    height: int | None = Field(default=None, gt=0)
    image_format: str | None = None
    color_mode: str | None = None

    metadata: dict[str, str] = Field(default_factory=dict)
