import logging
from uuid import uuid4

from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from buildsight.api.error_schemas import (
    ErrorBody,
    ErrorDetail,
    ErrorResponse,
)

logger = logging.getLogger(__name__)

HTTP_ERROR_MESSAGES = {
    400: "Bad request",
    401: "Authentication required",
    403: "Access forbidden",
    404: "Resource not found",
    405: "Method not allowed",
    409: "Conflict",
    429: "Too many requests",
}


def get_request_id(request: Request) -> str:
    """Return the request correlation ID."""

    return getattr(request.state, "request_id", str(uuid4()))


async def http_exception_handler(
    request: Request,
    exc: StarletteHTTPException,
) -> JSONResponse:
    """Return a consistent response for HTTP exceptions."""

    message = HTTP_ERROR_MESSAGES.get(
        exc.status_code,
        "Request failed",
    )

    response = ErrorResponse(
        error=ErrorBody(
            code=f"http_{exc.status_code}",
            message=message,
        ),
        request_id=get_request_id(request),
    )

    return JSONResponse(
        status_code=exc.status_code,
        content=response.model_dump(mode="json", exclude_none=True),
        headers=exc.headers,
    )


async def validation_exception_handler(
    request: Request,
    exc: RequestValidationError,
) -> JSONResponse:
    """Return safe, structured request validation errors."""

    details = [
        ErrorDetail(
            field=".".join(str(part) for part in error.get("loc", ())) or "request",
            message=error.get("msg", "Invalid value"),
            type=error.get("type", "validation_error"),
        )
        for error in exc.errors()
    ]

    response = ErrorResponse(
        error=ErrorBody(
            code="validation_error",
            message="Request validation failed",
            details=details,
        ),
        request_id=get_request_id(request),
    )

    return JSONResponse(
        status_code=422,
        content=response.model_dump(mode="json", exclude_none=True),
    )


async def unexpected_exception_handler(
    request: Request,
    exc: Exception,
) -> JSONResponse:
    """Hide internal exception details from API clients."""

    request_id = get_request_id(request)

    logger.exception(
        "Unhandled API exception",
        extra={"request_id": request_id},
    )

    response = ErrorResponse(
        error=ErrorBody(
            code="internal_server_error",
            message="An unexpected error occurred.",
        ),
        request_id=request_id,
    )

    return JSONResponse(
        status_code=500,
        content=response.model_dump(mode="json", exclude_none=True),
    )
