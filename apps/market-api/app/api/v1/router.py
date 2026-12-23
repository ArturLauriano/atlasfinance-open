from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.data_policy import require_authorized_data

from app.api.v1.routes import (
    assets,
    chart,
    commands,
    comparator,
    fixed_income,
    fred,
    health,
    help,
    launchpads,
    modules,
    news,
    portfolios,
    quotes,
    simulator,
)

router = APIRouter()
router.include_router(health.router)
router.include_router(modules.router)
router.include_router(commands.router)
router.include_router(assets.router, dependencies=[Depends(require_authorized_data("assets"))])
router.include_router(chart.router, dependencies=[Depends(require_authorized_data("chart"))])
router.include_router(fred.router, dependencies=[Depends(require_authorized_data("fred"))])
router.include_router(quotes.router, dependencies=[Depends(require_authorized_data("quotes"))])
router.include_router(fixed_income.router, dependencies=[Depends(require_authorized_data("fixed-income"))])
router.include_router(help.router)
router.include_router(launchpads.router)
router.include_router(news.router, dependencies=[Depends(require_authorized_data("news"))])
router.include_router(portfolios.router)
router.include_router(simulator.router, dependencies=[Depends(require_authorized_data("simulator"))])
router.include_router(comparator.router, dependencies=[Depends(require_authorized_data("comparator"))])
