from __future__ import annotations

from app.services import pandas_freq


def test_month_end_freq_fallback(monkeypatch):
    pandas_freq.resolve_resample_freq.cache_clear()
    monkeypatch.setattr(pandas_freq, "_FALLBACKS", {"ME": "M", "YE": "Y"})
    value = pandas_freq.month_end_freq()
    assert value in {"ME", "M"}


def test_year_end_freq_fallback(monkeypatch):
    pandas_freq.resolve_resample_freq.cache_clear()
    monkeypatch.setattr(pandas_freq, "_FALLBACKS", {"ME": "M", "YE": "Y"})
    value = pandas_freq.year_end_freq()
    assert value in {"YE", "Y"}

