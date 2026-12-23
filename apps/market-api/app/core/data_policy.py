from fastapi import HTTPException

from app.core.settings import settings


def require_authorized_data(module: str):
    def guard():
        enabled = {part.strip().lower() for part in settings.ATLAS_ENABLED_DATA_MODULES.split(",") if part.strip()}
        if module not in enabled:
            raise HTTPException(
                status_code=403,
                detail=f"Live data module '{module}' is disabled. Configure ATLAS_ENABLED_DATA_MODULES only if authorized by the relevant providers.",
            )
    return guard
