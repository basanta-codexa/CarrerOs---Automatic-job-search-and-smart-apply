import logging

from fastapi import FastAPI

from app.config import get_settings
from app.logging_config import configure_logging

settings = get_settings()
configure_logging(settings.log_level)
logger = logging.getLogger(__name__)

app = FastAPI(title=settings.app_name)
logger.info("app started environment=%s", settings.environment)


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
