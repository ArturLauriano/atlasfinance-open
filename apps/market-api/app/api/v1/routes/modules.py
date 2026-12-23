from __future__ import annotations

from fastapi import APIRouter

from app.schemas.commands import ModuleDescriptor
from app.services.module_registry import MODULES

router = APIRouter(tags=["modules"])


@router.get("/modules", response_model=list[ModuleDescriptor])
def get_modules() -> list[ModuleDescriptor]:
    return MODULES

