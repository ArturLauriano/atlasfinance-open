from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles


def configure_spa_static(app: FastAPI, *, frontend_dist: Path, api_prefix: str) -> None:
    @app.get("/")
    def root():
        index_file = frontend_dist / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return JSONResponse(
            {
                "message": "Frontend não buildado ainda.",
                "hint": "Execute o frontend em dev (`npm run dev`) ou gere `dist/` para servir via API.",
            }
        )

    if not frontend_dist.exists():
        return

    assets_dir = frontend_dist / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=assets_dir), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def spa_fallback(full_path: str):
        normalized_api_prefix = api_prefix.lstrip("/")
        if normalized_api_prefix and full_path.startswith(f"{normalized_api_prefix}/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        index_file = frontend_dist / "index.html"
        if index_file.exists():
            return FileResponse(index_file)
        return JSONResponse({"detail": "Frontend dist ausente."}, status_code=404)
