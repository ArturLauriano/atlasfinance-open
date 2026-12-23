from __future__ import annotations

import logging
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.core.request_context import get_request_id

logger = logging.getLogger("app.errors")


def _error_payload(
    *,
    request: Request | None,
    code: str,
    message: str,
    detail: Any,
    hint: str | None = None,
) -> dict[str, Any]:
    request_id = get_request_id()
    if request_id == "-" and request is not None:
        request_id = str(getattr(request.state, "request_id", "-"))
    payload: dict[str, Any] = {
        "detail": detail,
        "code": code,
        "message": message,
        "request_id": request_id,
    }
    if hint:
        payload["hint"] = hint
    return payload


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(HTTPException)
    async def _http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        code = f"http_{exc.status_code}"
        hint: str | None = None
        payload_detail = detail
        if isinstance(detail, dict):
            custom_code = detail.get("code")
            custom_message = detail.get("message")
            if isinstance(custom_code, str) and custom_code.strip():
                code = custom_code.strip()
            if isinstance(custom_message, str) and custom_message.strip():
                message = custom_message.strip()
            else:
                message = f"HTTP {exc.status_code}"
            hint_value = detail.get("hint")
            if isinstance(hint_value, str) and hint_value.strip():
                hint = hint_value.strip()
            if "detail" in detail:
                payload_detail = detail.get("detail")
        else:
            message = detail if isinstance(detail, str) and detail.strip() else f"HTTP {exc.status_code}"
        return JSONResponse(
            status_code=exc.status_code,
            content=_error_payload(
                request=request,
                code=code,
                message=str(message),
                detail=payload_detail,
                hint=hint,
            ),
            headers={"X-Request-ID": str(getattr(request.state, "request_id", get_request_id()))},
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_exception_handler(request: Request, exc: RequestValidationError) -> JSONResponse:
        return JSONResponse(
            status_code=422,
            content=_error_payload(
                request=request,
                code="validation_error",
                message="Request validation failed.",
                detail=jsonable_encoder(exc.errors()),
                hint="Revise os campos enviados, tipos e parametros obrigatorios.",
            ),
            headers={"X-Request-ID": str(getattr(request.state, "request_id", get_request_id()))},
        )

    @app.exception_handler(Exception)
    async def _unexpected_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        logger.exception(
            "unhandled_exception",
            extra={
                "request_id": str(getattr(request.state, "request_id", get_request_id())),
                "path": request.url.path,
                "status_code": 500,
                "latency_ms": "-",
            },
        )
        return JSONResponse(
            status_code=500,
            content=_error_payload(
                request=request,
                code="internal_error",
                message="Unexpected internal error.",
                detail="Internal Server Error",
                hint="Tente novamente. Se persistir, informe o request_id para suporte.",
            ),
            headers={"X-Request-ID": str(getattr(request.state, "request_id", get_request_id()))},
        )
