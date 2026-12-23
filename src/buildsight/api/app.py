from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from buildsight.core.config import Settings, get_settings
from buildsight.core.logging import configure_logging, get_logger

APP_VERSION = "0.1.0"

logger = get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the BuildSight FastAPI application."""

    resolved_settings = settings if settings is not None else get_settings()

    configure_logging(resolved_settings)

    application = FastAPI(
        title=resolved_settings.app_name,
        version=APP_VERSION,
        debug=resolved_settings.debug,
        description=(
            "Agentic pre-construction, architectural drawing intelligence, "
            "digital twin and quantity estimation platform."
        ),
    )

    application.state.settings = resolved_settings

    from buildsight.api.exception_handlers import (
        http_exception_handler,
        unexpected_exception_handler,
        validation_exception_handler,
    )
    from buildsight.api.middleware import request_context_middleware
    from buildsight.api.routes.drawings import router as drawings_router
    from buildsight.api.routes.evidence_enforcement import (
        router as evidence_enforcement_router,
    )
    from buildsight.api.routes.health import router as health_router
    from buildsight.api.routes.inspection import router as inspection_router
    from buildsight.api.routes.tasks import router as tasks_router

    application.add_exception_handler(
        StarletteHTTPException,
        http_exception_handler,
    )
    application.add_exception_handler(
        RequestValidationError,
        validation_exception_handler,
    )
    application.add_exception_handler(
        Exception,
        unexpected_exception_handler,
    )

    application.middleware("http")(request_context_middleware)

    application.include_router(health_router)
    application.include_router(tasks_router)
    application.include_router(drawings_router)
    application.include_router(inspection_router)
    application.include_router(evidence_enforcement_router)

    logger.info(
        "BuildSight API application initialized",
        extra={"app_version": APP_VERSION},
    )

    return application
