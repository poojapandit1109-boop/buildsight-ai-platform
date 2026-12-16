from uuid import uuid4

from fastapi import APIRouter, status

from buildsight.api.schemas import TaskCreate, TaskResponse

router = APIRouter(
    prefix="/tasks",
    tags=["tasks"],
)


@router.post(
    "",
    response_model=TaskResponse,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Submit a pre-construction task",
    description=(
        "Accept a validated task submission and return an acknowledgement. "
        "This endpoint does not yet persist or execute the task."
    ),
)
async def create_task(payload: TaskCreate) -> TaskResponse:
    """Acknowledge a valid task submission."""

    return TaskResponse(
        task_id=uuid4(),
        status="received",
        title=payload.title,
        task_type=payload.task_type,
    )
