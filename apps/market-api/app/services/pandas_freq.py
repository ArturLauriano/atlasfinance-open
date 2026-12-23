from __future__ import annotations

from functools import lru_cache

from pandas.tseries.frequencies import to_offset


_FALLBACKS: dict[str, str] = {
    "ME": "M",
    "YE": "Y",
}


@lru_cache(maxsize=8)
def resolve_resample_freq(preferred: str) -> str:
    candidate = str(preferred or "").strip().upper()
    if not candidate:
        raise ValueError("preferred nao pode ser vazio.")
    try:
        to_offset(candidate)
        return candidate
    except Exception:
        fallback = _FALLBACKS.get(candidate)
        if not fallback:
            raise
        to_offset(fallback)
        return fallback


def month_end_freq() -> str:
    return resolve_resample_freq("ME")


def year_end_freq() -> str:
    return resolve_resample_freq("YE")

