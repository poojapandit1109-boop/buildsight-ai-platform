from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

TaskType = Literal[
    "drawing_analysis",
    "digital_twin_generation",
    "quantity_estimation",
]


class TaskCreate(BaseModel):
    """Validated request schema for submitting a BuildSight task."""

    model_config = ConfigDict(
        extra="forbid",
        str_strip_whitespace=True,
    )

    title: str = Field(
        min_length=3,
        max_length=120,
        description="Short title describing the construction task.",
        examples=["Analyze residential floor plan"],
    )

    task_type: TaskType = Field(
        description="Type of pre-construction task to submit.",
    )

    description: str | None = Field(
        default=None,
        max_length=2000,
        description="Optional details about the requested task.",
    )


class TaskResponse(BaseModel):
    """Response schema acknowledging task submission."""

    model_config = ConfigDict(extra="forbid")

    task_id: UUID
    status: Literal["received"]
    title: str
    task_type: TaskType
