from __future__ import annotations

import logging
from logging.config import dictConfig

from app.core.request_context import get_request_id

_LOGGING_CONFIGURED = False


class RequestContextFilter(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        if not hasattr(record, "request_id"):
            record.request_id = get_request_id()
        if not hasattr(record, "provider"):
            record.provider = "-"
        if not hasattr(record, "operation"):
            record.operation = "-"
        if not hasattr(record, "method"):
            record.method = "-"
        if not hasattr(record, "path"):
            record.path = "-"
        if not hasattr(record, "status_code"):
            record.status_code = "-"
        if not hasattr(record, "latency_ms"):
            record.latency_ms = "-"
        return True


def configure_logging() -> None:
    global _LOGGING_CONFIGURED
    if _LOGGING_CONFIGURED:
        return

    dictConfig(
        {
            "version": 1,
            "disable_existing_loggers": False,
            "filters": {
                "request_context": {
                    "()": "app.core.logging_config.RequestContextFilter",
                }
            },
            "formatters": {
                "standard": {
                    "format": (
                        "%(asctime)s %(levelname)s %(name)s "
                        "request_id=%(request_id)s provider=%(provider)s op=%(operation)s method=%(method)s "
                        "path=%(path)s status=%(status_code)s latency_ms=%(latency_ms)s "
                        "%(message)s"
                    )
                }
            },
            "handlers": {
                "default": {
                    "class": "logging.StreamHandler",
                    "filters": ["request_context"],
                    "formatter": "standard",
                }
            },
            "root": {
                "level": "INFO",
                "handlers": ["default"],
            },
        }
    )
    _LOGGING_CONFIGURED = True
