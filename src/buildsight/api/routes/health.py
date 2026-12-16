from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel

router = APIRouter()


class HealthResponse(BaseModel):
    """Response schema for the application health endpoint."""

    status: Literal["ok"]
    service: str
    version: str


@router.get(
    "/health",
    response_model=HealthResponse,
    tags=["health"],
    summary="Check API health",
)
async def health_check(request: Request) -> HealthResponse:
    """Return basic application health and metadata."""

    return HealthResponse(
        status="ok",
        service=request.app.title,
        version=request.app.version,
    )
