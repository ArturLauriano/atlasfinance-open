from __future__ import annotations

from datetime import datetime, timezone

from app.schemas.contracts import PortfolioSeriesPoint, SimulatorRunRequest
from app.services.analytics_service import run_simulator


def test_run_simulator_with_monthly_resample_compat():
    points_a: list[PortfolioSeriesPoint] = []
    points_b: list[PortfolioSeriesPoint] = []
    for month in range(1, 25):
        year = 2023 + (month - 1) // 12
        month_in_year = ((month - 1) % 12) + 1
        points_a.append(
            PortfolioSeriesPoint(
                date=datetime(year, month_in_year, 1, tzinfo=timezone.utc),
                value=100 + month * 1.4,
            )
        )
        points_b.append(
            PortfolioSeriesPoint(
                date=datetime(year, month_in_year, 1, tzinfo=timezone.utc),
                value=95 + month * 1.1,
            )
        )

    request = SimulatorRunRequest(
        initial_value=10_000,
        rebalance_monthly=True,
        price_series={"ASSET_A": points_a, "ASSET_B": points_b},
        weights={"ASSET_A": 0.6, "ASSET_B": 0.4},
    )
    out = run_simulator(request)
    assert out.last_value > 0

