from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class DrawingUploadResponse(BaseModel):
    """Metadata returned after a drawing has been safely stored."""

    model_config = ConfigDict(extra="forbid")

    file_id: UUID
    filename: str = Field(min_length=1, max_length=255)
    content_type: Literal["application/pdf", "image/png", "image/jpeg"]
    size_bytes: int = Field(gt=0)
    status: Literal["stored"]
