import logging

from fastapi import FastAPI

from app.api.routes.applications import router as applications_router
from app.api.routes.jobs import router as jobs_router
from app.api.routes.profile import router as profile_router
from app.api.routes.resumes import router as resumes_router
from app.api.routes.sources import router as sources_router
from app.config import Settings, get_settings
from app.database.session import create_db_engine, create_session_factory, init_db
from app.logging_config import configure_logging
from app.services.file_storage import LocalFileStorage


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    engine = create_db_engine(settings.database_url)
    init_db(engine)

    app = FastAPI(title=settings.app_name)
    app.state.settings = settings
    app.state.engine = engine
    app.state.session_factory = create_session_factory(engine)
    app.state.storage = LocalFileStorage(settings.storage_path)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    app.include_router(resumes_router, prefix="/api/v1")
    app.include_router(profile_router, prefix="/api/v1")
    app.include_router(jobs_router, prefix="/api/v1")
    app.include_router(applications_router, prefix="/api/v1")
    app.include_router(sources_router, prefix="/api/v1")

    logger.info("app started environment=%s", settings.environment)
    return app
