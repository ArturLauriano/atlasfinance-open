from __future__ import annotations

from datetime import date

from app.services.connectors import baha_market_data_connector as connector


def test_extract_tts_from_url():
    assert connector.extract_tts_from_url("/foo/bar/tts-12345") == "tts-12345"
    assert connector.extract_tts_from_url("https://x.y/z/tts-999?a=1") == "tts-999"
    assert connector.extract_tts_from_url("/foo/bar") is None


def test_parse_baha_items_parses_marked_blocks():
    payload = [
        {"typeName": "Stock"},
        {
            "label": {"name": "Aegon", "ticker": "AGN"},
            "value": "Aegon",
            "url": "/aegon-nv/stocks/details/tts-648",
            "typeId": "1",
            "typePosition": 1,
            "searchPosition": 1,
        },
        {"typeName": "ETFs"},
        {
            "label": {"name": "iShares Core S&P ...", "ticker": "IVV"},
            "value": "iShares Core S&P ...",
            "url": "/ishares-core-sp-500-etf/etfs/details/tts-117449949",
            "typeId": "99",
            "typePosition": 2,
            "searchPosition": 1,
        },
        {"typeName": "Funds"},
        {
            "label": {"name": "Fund X", "ticker": "FUND"},
            "value": "Fund X",
            "url": "/funds/details/FU_1000",
            "typeId": "200",
            "typePosition": 3,
            "searchPosition": 1,
        },
    ]
    rows = connector.parse_baha_items(payload, limit=10)
    assert len(rows) == 2
    assert rows[0]["asset_type"] == "equities"
    assert rows[0]["identifier"] == "tts-648"
    assert rows[1]["asset_type"] == "etfs"
    assert rows[1]["identifier"] == "tts-117449949"


def test_fetch_baha_history_parses_ohlc(monkeypatch):
    class _Resp:
        def __init__(self, text: str):
            self.text = text

        def raise_for_status(self):
            return None

    sample = "\n".join(
        [
            "BEGINDATA TTS-648 DAILY 2",
            "2026-02-09-12-00;4.2633;4.3000;4.2000;4.2500;0;0;",
            "2026-02-10-12-00;4.2500;4.3100;4.2100;4.2700;0;0;",
        ]
    )

    def _fake_get(*args, **kwargs):
        del args, kwargs
        return _Resp(sample)

    monkeypatch.setattr(connector._SESSION, "get", _fake_get)
    out = connector.fetch_baha_history(
        "tts-648",
        from_date=date(2026, 2, 1),
        to_date=date(2026, 2, 22),
        interval="DAILY",
    )
    assert len(out) == 2
    assert out[0]["c"] == 4.25
    assert out[1]["h"] == 4.31


def test_fetch_baha_history_handles_error_packet(monkeypatch):
    class _Resp:
        text = "BEGINDATA ERROR DAILY 0 ---packet end---"

        def raise_for_status(self):
            return None

    monkeypatch.setattr(connector._SESSION, "get", lambda *args, **kwargs: _Resp())
    out = connector.fetch_baha_history(
        "tts-999",
        from_date=date(2026, 1, 1),
        to_date=date(2026, 2, 1),
        interval="DAILY",
    )
    assert out == []
