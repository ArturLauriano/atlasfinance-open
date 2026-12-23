from __future__ import annotations

import pytest

from app.core.settings import Settings
from app.services import asset_search_service, fund_catalog_service


@pytest.fixture
def catalog(monkeypatch, tmp_path):
    path = tmp_path / "fund_catalog.csv"
    path.write_text(
        "FundName;Isin;DistributionRoaFee\n"
        "Example Global Fund;XX0000000001;9.99\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("ATLAS_FUND_CATALOG_PATH", raising=False)
    dotenv = tmp_path / ".env"
    dotenv.write_text(f"ATLAS_FUND_CATALOG_PATH={path.as_posix()}\n", encoding="utf-8")
    monkeypatch.setattr(fund_catalog_service, "settings", Settings(_env_file=dotenv))
    fund_catalog_service.load_catalog.cache_clear()
    monkeypatch.setattr(asset_search_service, "search_ft_securities", lambda query, limit_per_asset=8: [])
    yield
    fund_catalog_service.load_catalog.cache_clear()


def test_search_funds_accepts_collapsed_tokens(catalog):
    out = asset_search_service.search_asset_suggestions("exampleglobal", kind="fundos", limit=12)
    assert any(item.name == "Example Global Fund" and item.source == "csv" for item in out)


def test_search_funds_by_isin_does_not_return_private_fee(catalog):
    out = asset_search_service.search_asset_suggestions("XX0000000001", kind="fundos", limit=12)
    match = next(item for item in out if item.source == "csv")
    assert match.roa is None
    assert "DistributionRoaFee" not in fund_catalog_service.load_catalog().columns


def test_missing_catalog_uses_external_asset_search(monkeypatch, tmp_path):
    monkeypatch.setenv("ATLAS_FUND_CATALOG_PATH", str(tmp_path / "missing.csv"))
    monkeypatch.setattr(fund_catalog_service, "settings", Settings(_env_file=None))
    fund_catalog_service.load_catalog.cache_clear()
    monkeypatch.setattr(
        asset_search_service,
        "search_ft_securities",
        lambda query, limit_per_asset=8: [
            {"asset_type": "funds", "name": "External Example", "symbol": "XX0000000001:USD",
             "identifier": "XX0000000001:USD", "xid": "example"}
        ],
    )
    try:
        out = asset_search_service.search_asset_suggestions("Example", kind="fundos")
        assert any(item.source == "ft" for item in out)
        assert all(item.roa is None for item in out)
    finally:
        fund_catalog_service.load_catalog.cache_clear()
