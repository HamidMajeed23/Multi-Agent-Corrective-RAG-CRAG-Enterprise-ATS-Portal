import structlog
import logging
from pythonjsonlogger import jsonlogger

def configure_logging():
    """Configure structured JSON logging for the application.

    Uses `structlog` to bind contextual information and formats logs as
    JSON lines suitable for aggregation tools (e.g., Loki, ELK).
    """
    logging.basicConfig(
        level=logging.INFO,
        format="%(message)s",
        handlers=[logging.StreamHandler()],
    )
    formatter = jsonlogger.JsonFormatter(
        "%(asctime)s %(levelname)s %(name)s %(module)s %(funcName)s %(lineno)d %(message)s"
    )
    for handler in logging.root.handlers:
        handler.setFormatter(formatter)

    structlog.configure(
        processors=[
            structlog.processors.TimeStamper(fmt="iso"),
            structlog.processors.JSONRenderer(),
        ],
        logger_factory=structlog.stdlib.LoggerFactory(),
        wrapper_class=structlog.stdlib.BoundLogger,
        cache_logger_on_first_use=True,
    )


# Expose a module-level logger for convenience
configure_logging()
logger = structlog.get_logger("advanced_rag")
