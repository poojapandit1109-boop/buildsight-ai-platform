from fastapi import FastAPI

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

    from buildsight.api.routes.health import router as health_router
    from buildsight.api.routes.tasks import router as tasks_router

    application.include_router(health_router)
    application.include_router(tasks_router)

    logger.info(
        "BuildSight API application initialized",
        extra={"app_version": APP_VERSION},
    )

    return application
