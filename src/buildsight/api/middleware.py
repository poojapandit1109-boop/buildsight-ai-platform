import logging
from time import perf_counter
from uuid import UUID, uuid4

from fastapi import Request
from fastapi.responses import JSONResponse, Response

from buildsight.api.error_schemas import ErrorBody, ErrorResponse

logger = logging.getLogger(__name__)

REQUEST_ID_HEADER = "X-Request-ID"


def resolve_request_id(candidate: str | None) -> str:
    """Validate an incoming UUID request ID or generate a new one."""

    if candidate:
        try:
            return str(UUID(candidate))
        except ValueError:
            pass

    return str(uuid4())


async def request_context_middleware(
    request: Request,
    call_next,
) -> Response:
    """Attach a correlation ID and log every completed API request."""

    started_at = perf_counter()

    request_id = resolve_request_id(request.headers.get(REQUEST_ID_HEADER))

    request.state.request_id = request_id

    try:
        response = await call_next(request)
    except Exception:
        logger.exception(
            "Unhandled exception during API request",
            extra={
                "request_id": request_id,
                "method": request.method,
                "path": request.url.path,
            },
        )

        error_response = ErrorResponse(
            error=ErrorBody(
                code="internal_server_error",
                message="An unexpected error occurred.",
            ),
            request_id=request_id,
        )

        response = JSONResponse(
            status_code=500,
            content=error_response.model_dump(
                mode="json",
                exclude_none=True,
            ),
        )

    duration_ms = (perf_counter() - started_at) * 1000

    response.headers[REQUEST_ID_HEADER] = request_id

    logger.info(
        ("HTTP request completed request_id=%s method=%s path=%s status_code=%s duration_ms=%.2f"),
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
        extra={
            "request_id": request_id,
            "method": request.method,
            "path": request.url.path,
            "status_code": response.status_code,
            "duration_ms": round(duration_ms, 2),
        },
    )

    return response
