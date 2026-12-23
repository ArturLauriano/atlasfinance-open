from __future__ import annotations

import logging
from time import perf_counter
from uuid import uuid4

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request

from app.core.request_context import reset_request_id, set_request_id

logger = logging.getLogger("app.request")


class RequestIdMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        request_id = request.headers.get("X-Request-ID") or uuid4().hex
        token = set_request_id(request_id)
        request.state.request_id = request_id
        start = perf_counter()
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            latency_ms = round((perf_counter() - start) * 1000, 2)
            logger.info(
                "request_completed method=%s",
                request.method,
                extra={
                    "request_id": request_id,
                    "path": request.url.path,
                    "status_code": getattr(response, "status_code", "-"),
                    "latency_ms": latency_ms,
                },
            )
            return response
        finally:
            reset_request_id(token)
