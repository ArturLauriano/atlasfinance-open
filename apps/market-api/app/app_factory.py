from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.errors import register_error_handlers
from app.api.v1.router import router as api_router
from app.core.config import (
    API_PREFIX,
    APP_NAME,
    APP_VERSION,
    CORS_ALLOWED_ORIGINS,
    CORS_ALLOW_CREDENTIALS,
    FRONTEND_DIST,
)
from app.core.logging_config import configure_logging
from app.middleware.request_id import RequestIdMiddleware
from app.web.static_spa import configure_spa_static


def create_app() -> FastAPI:
    configure_logging()
    app = FastAPI(title=APP_NAME, version=APP_VERSION)
    register_error_handlers(app)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=CORS_ALLOWED_ORIGINS or [],
        allow_credentials=CORS_ALLOW_CREDENTIALS,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.add_middleware(RequestIdMiddleware)

    app.include_router(api_router, prefix=API_PREFIX)
    configure_spa_static(app, frontend_dist=FRONTEND_DIST, api_prefix=API_PREFIX)
    return app
