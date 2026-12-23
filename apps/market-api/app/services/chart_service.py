from __future__ import annotations

import logging
import math
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Protocol

import pandas as pd

from app.schemas.contracts import (
    ChartAssetType,
    ChartFeed,
    ChartInstrumentRequest,
    ChartSearchItem,
    ChartSearchResponse,
    ChartSeriesItem,
    ChartSeriesPoint,
    ChartSeriesRequest,
    ChartSeriesResponse,
    ChartSource,
    FixedIncomeBondType,
    MonthlyReturnCell,
    YearReturn,
)
from app.services.asset_search_service import search_asset_suggestions
from app.services.connectors.alpaca_market_data_connector import (
    alpaca_credentials_configured,
    fetch_stock_bars,
    search_us_equity_assets,
)
from app.services.connectors.baha_market_data_connector import (
    fetch_baha_history,
    resolve_baha_tts,
    search_baha_suggestions,
)
from app.services.connectors.ft_historical_connector import load_or_fetch_history
from app.services.fixed_income_service import get_fixed_income_bond_history, search_fixed_income_bonds
from app.services.pandas_freq import month_end_freq, year_end_freq

logger = logging.getLogger(__name__)

BOND_TYPES: tuple[FixedIncomeBondType, ...] = ("CA", "TS", "TBA", "MBS", "ABS", "CMO")
EQUITY_TYPES: tuple[ChartAssetType, ...] = ("equities", "etfs")
SERIES_CACHE_TTL_RECENT_SECONDS = 20
SERIES_CACHE_TTL_HISTORICAL_SECONDS = 600
SERIES_CACHE_HISTORICAL_CUTOFF = timedelta(days=1)
FT_POINTS_CACHE_TTL_RECENT_SECONDS = 180
FT_POINTS_CACHE_TTL_HISTORICAL_SECONDS = 1800
BOND_HISTORY_CACHE_TTL_RECENT_SECONDS = 180
BOND_HISTORY_CACHE_TTL_HISTORICAL_SECONDS = 1800
SEARCH_PROVIDER_TIMEOUT_SECONDS = 10
_LEADING_SEARCH_TAGS_RE = re.compile(r"^(?:\[[^\]]+\]\s*)+")
_MONTH_LABELS_EN: tuple[str, ...] = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
_MONTH_END_FREQ = month_end_freq()
_YEAR_END_FREQ = year_end_freq()

_SERIES_CACHE: dict[str, tuple[float, ChartSeriesItem]] = {}
_SERIES_CACHE_LOCK = threading.Lock()
_SERIES_INFLIGHT: dict[str, threading.Event] = {}
_SERIES_INFLIGHT_LOCK = threading.Lock()
_FT_POINTS_CACHE: dict[str, tuple[float, list[ChartSeriesPoint]]] = {}
_FT_POINTS_LOCK = threading.Lock()
_BOND_HISTORY_CACHE: dict[str, tuple[float, object]] = {}
_BOND_HISTORY_LOCK = threading.Lock()


def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


def _return_series_from_points(points: list[ChartSeriesPoint]) -> pd.Series:
    rows: list[tuple[pd.Timestamp, float]] = []
    for point in points:
        candidate = point.close if point.close is not None and math.isfinite(point.close) else point.value
        if candidate is None or not math.isfinite(candidate):
            continue
        timestamp = pd.Timestamp(point.ts)
        if timestamp.tzinfo is None:
            timestamp = timestamp.tz_localize("UTC")
        else:
            timestamp = timestamp.tz_convert("UTC")
        rows.append((timestamp, float(candidate)))

    if not rows:
        return pd.Series(dtype="float64")

    frame = pd.DataFrame(rows, columns=["ts", "value"])
    frame = frame.sort_values("ts").drop_duplicates(subset="ts", keep="last").set_index("ts")
    return frame["value"].astype("float64")


def _monthly_return_rows(points: list[ChartSeriesPoint]) -> list[MonthlyReturnCell]:
    series = _return_series_from_points(points)
    if series.empty:
        return []

    monthly = series.resample(_MONTH_END_FREQ).last().dropna()
    if monthly.empty:
        return []

    monthly_ret = monthly.pct_change()
    rows: list[MonthlyReturnCell] = []
    for timestamp, value in monthly_ret.items():
        rows.append(
            MonthlyReturnCell(
                year=int(timestamp.year),
                month=_MONTH_LABELS_EN[int(timestamp.month) - 1],
                value=None if pd.isna(value) else float(value),
            )
        )
    return rows


def _annual_return_rows(points: list[ChartSeriesPoint]) -> list[YearReturn]:
    series = _return_series_from_points(points)
    if series.empty:
        return []

    yearly = series.resample(_YEAR_END_FREQ).last().dropna()
    if yearly.empty:
        return []

    yearly_ret = yearly.pct_change()
    rows: list[YearReturn] = []
    for timestamp, value in yearly_ret.items():
        rows.append(
            YearReturn(
                year=int(timestamp.year),
                value=None if pd.isna(value) else float(value),
            )
        )
    return rows


def _attach_period_returns(item: ChartSeriesItem) -> ChartSeriesItem:
    return item.model_copy(
        update={
            "monthly_returns": _monthly_return_rows(item.points),
            "annual_returns": _annual_return_rows(item.points),
        },
        deep=True,
    )


def _range_delta(range_key: str) -> timedelta:
    mapping = {
        "1D": timedelta(days=1),
        "5D": timedelta(days=5),
        "1M": timedelta(days=30),
        "3M": timedelta(days=90),
        "6M": timedelta(days=180),
        "1Y": timedelta(days=365),
        "3Y": timedelta(days=365 * 3),
        "5Y": timedelta(days=365 * 5),
    }
    return mapping.get(str(range_key), timedelta(days=365))


def _max_window_delta(interval: str) -> timedelta:
    mapping = {
        "1Min": timedelta(days=7),
        "5Min": timedelta(days=30),
        "15Min": timedelta(days=45),
        "1H": timedelta(days=180),
        "1D": timedelta(days=365 * 10),
    }
    return mapping.get(str(interval), timedelta(days=365 * 10))


def _ensure_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _resolve_time_window(
    request: ChartSeriesRequest,
    *,
    interval: str,
    delay_minutes: int = 0,
) -> tuple[datetime, datetime]:
    now = _utc_now()
    max_end = now - timedelta(minutes=delay_minutes)
    if request.from_ts and request.to_ts:
        start = _ensure_utc(request.from_ts)
        end = _ensure_utc(request.to_ts)
        if end > max_end:
            end = max_end
        if start >= end:
            start = end - timedelta(minutes=1)
    else:
        end = max_end
        start = end - _range_delta(request.range)

    max_window = _max_window_delta(interval)
    if end - start > max_window:
        start = end - max_window
    return start, end


def _effective_interval(asset_type: ChartAssetType, interval: str) -> str:
    if asset_type in {"funds", "fixed_income", "other"}:
        return "1D"
    return interval


def _as_dt(value: object) -> datetime | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        parsed = float(value)
        if not math.isfinite(parsed):
            return None
        if parsed > 1e12:
            parsed = parsed / 1e9
        elif parsed > 1e10:
            parsed = parsed / 1e3
        return datetime.fromtimestamp(parsed, tz=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    try:
        return datetime.fromisoformat(text.replace("Z", "+00:00"))
    except Exception:
        return None


def _as_float(value: object) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        parsed = float(value)
        if math.isfinite(parsed):
            return parsed
        return None
    text = str(value).strip()
    if not text:
        return None
    try:
        parsed = float(text.replace(",", ""))
    except Exception:
        return None
    return parsed if math.isfinite(parsed) else None


def _carry_forward(points: list[ChartSeriesPoint]) -> list[ChartSeriesPoint]:
    out: list[ChartSeriesPoint] = []
    last_valid: float | None = None
    for point in points:
        value = point.value
        if value is None or not math.isfinite(value) or value == 0:
            value = last_valid
        else:
            last_valid = value
        out.append(ChartSeriesPoint(ts=point.ts, value=value))
    return out


def _cache_key(request: ChartSeriesRequest, instrument: ChartInstrumentRequest, interval: str) -> str:
    return "|".join(
        [
            instrument.asset_type,
            instrument.identifier.strip().upper(),
            str(instrument.bond_type or ""),
            str(instrument.source_hint or ""),
            request.metric,
            request.range,
            interval,
            request.feed,
            request.from_ts.isoformat() if request.from_ts else "",
            request.to_ts.isoformat() if request.to_ts else "",
        ]
    )


def _series_cache_ttl_seconds(
    request: ChartSeriesRequest,
    *,
    interval: str,
    instrument: ChartInstrumentRequest,
) -> int:
    delay_minutes = 15 if instrument.asset_type in EQUITY_TYPES and request.feed == "delayed_sip" else 0
    _, end = _resolve_time_window(request, interval=interval, delay_minutes=delay_minutes)
    age = _utc_now() - end
    if age > SERIES_CACHE_HISTORICAL_CUTOFF:
        return SERIES_CACHE_TTL_HISTORICAL_SECONDS
    return SERIES_CACHE_TTL_RECENT_SECONDS


def _series_cache_get(key: str) -> ChartSeriesItem | None:
    now = time.time()
    with _SERIES_CACHE_LOCK:
        current = _SERIES_CACHE.get(key)
        if not current:
            return None
        expires_at, value = current
        if now > expires_at:
            _SERIES_CACHE.pop(key, None)
            return None
        return value.model_copy(deep=True)


def _series_cache_set(key: str, value: ChartSeriesItem, *, ttl_seconds: int) -> None:
    with _SERIES_CACHE_LOCK:
        _SERIES_CACHE[key] = (time.time() + max(1, int(ttl_seconds)), value.model_copy(deep=True))


def _series_inflight_acquire(key: str) -> tuple[bool, threading.Event]:
    with _SERIES_INFLIGHT_LOCK:
        current = _SERIES_INFLIGHT.get(key)
        if current is not None:
            return True, current
        created = threading.Event()
        _SERIES_INFLIGHT[key] = created
        return False, created


def _series_inflight_release(key: str) -> None:
    with _SERIES_INFLIGHT_LOCK:
        current = _SERIES_INFLIGHT.pop(key, None)
    if current is not None:
        current.set()


def _clone_points(points: list[ChartSeriesPoint]) -> list[ChartSeriesPoint]:
    return [point.model_copy(deep=True) for point in points]


def _ft_points_cache_get(key: str) -> list[ChartSeriesPoint] | None:
    now = time.time()
    with _FT_POINTS_LOCK:
        current = _FT_POINTS_CACHE.get(key)
        if not current:
            return None
        expires_at, value = current
        if now > expires_at:
            _FT_POINTS_CACHE.pop(key, None)
            return None
        return _clone_points(value)


def _ft_points_cache_set(key: str, points: list[ChartSeriesPoint], *, ttl_seconds: int) -> None:
    with _FT_POINTS_LOCK:
        _FT_POINTS_CACHE[key] = (time.time() + max(1, int(ttl_seconds)), _clone_points(points))


def _bond_history_cache_get(key: str):
    now = time.time()
    with _BOND_HISTORY_LOCK:
        current = _BOND_HISTORY_CACHE.get(key)
        if not current:
            return None
        expires_at, value = current
        if now > expires_at:
            _BOND_HISTORY_CACHE.pop(key, None)
            return None
    if hasattr(value, "model_copy"):
        return value.model_copy(deep=True)
    return value


def _bond_history_cache_set(key: str, value: object, *, ttl_seconds: int) -> None:
    stored = value.model_copy(deep=True) if hasattr(value, "model_copy") else value
    with _BOND_HISTORY_LOCK:
        _BOND_HISTORY_CACHE[key] = (time.time() + max(1, int(ttl_seconds)), stored)


def _normalize_kind(kind: str) -> str:
    text = str(kind or "all").strip().lower()
    if text in {"all", "todos"}:
        return "all"
    if text in {"stocks", "equities"}:
        return "stocks"
    if text in {"etf", "etfs"}:
        return "etfs"
    if text in {"fundos", "funds"}:
        return "fundos"
    if text in {"fixed-income", "fixedincome", "bond", "bonds", "rendafixa", "renda-fixa"}:
        return "fixed-income"
    if text in {"other", "outros", "indices", "index", "currencies", "currency", "futures", "future"}:
        return "other"
    return "all"


def _normalize_bond_type(value: str | None) -> FixedIncomeBondType:
    candidate = str(value or "CA").strip().upper()
    if candidate not in BOND_TYPES:
        return "CA"
    return candidate  # type: ignore[return-value]


def _ft_points_ttl_seconds(end_date: date | None) -> int:
    boundary = end_date or _utc_now().date()
    if (_utc_now().date() - boundary).days > 2:
        return FT_POINTS_CACHE_TTL_HISTORICAL_SECONDS
    return FT_POINTS_CACHE_TTL_RECENT_SECONDS


def _ft_points_max_age_days(end_date: date | None) -> int:
    boundary = end_date or _utc_now().date()
    if (_utc_now().date() - boundary).days > 2:
        return 14
    return 3


def _bond_history_ttl_seconds(end_date: date) -> int:
    if (_utc_now().date() - end_date).days > 2:
        return BOND_HISTORY_CACHE_TTL_HISTORICAL_SECONDS
    return BOND_HISTORY_CACHE_TTL_RECENT_SECONDS


def _bond_history_cache_key(*, bond_type: FixedIncomeBondType, identifier: str, start_date: date, end_date: date) -> str:
    return "|".join([bond_type, identifier.strip().upper(), start_date.isoformat(), end_date.isoformat()])


def _load_bond_history_cached(*, bond_type: FixedIncomeBondType, identifier: str, start_date: date, end_date: date):
    key = _bond_history_cache_key(bond_type=bond_type, identifier=identifier, start_date=start_date, end_date=end_date)
    cached = _bond_history_cache_get(key)
    if cached is not None:
        return cached
    history = get_fixed_income_bond_history(
        bond_type=bond_type,
        identifier=identifier,
        from_date=start_date,
        to_date=end_date,
    )
    _bond_history_cache_set(key, history, ttl_seconds=_bond_history_ttl_seconds(end_date))
    return history


def _ft_points_from_history(
    identifier: str,
    *,
    start_date: date,
    end_date: date | None = None,
    asset_type_hint: str | None = None,
) -> list[ChartSeriesPoint]:
    max_age_days = _ft_points_max_age_days(end_date)
    cache_key = "|".join(
        [
            identifier.strip().upper(),
            start_date.isoformat(),
            end_date.isoformat() if end_date else "",
            str(max_age_days),
        ]
    )
    cached = _ft_points_cache_get(cache_key)
    if cached is not None:
        return cached

    history_df, _ = load_or_fetch_history(
        identifier=identifier,
        start_date=start_date.strftime("%Y/%m/%d"),
        end_date=end_date.strftime("%Y/%m/%d") if end_date else None,
        max_age_days=max_age_days,
        asset_type_hint=asset_type_hint,
    )
    if history_df.empty:
        _ft_points_cache_set(cache_key, [], ttl_seconds=_ft_points_ttl_seconds(end_date))
        return []

    rows = history_df.copy()
    if "Date" not in rows.columns or "Close" not in rows.columns:
        _ft_points_cache_set(cache_key, [], ttl_seconds=_ft_points_ttl_seconds(end_date))
        return []

    rows["Date"] = pd.to_datetime(rows["Date"], errors="coerce", utc=True)
    rows["Close"] = pd.to_numeric(rows["Close"], errors="coerce")
    for col in ("Open", "High", "Low"):
        if col in rows.columns:
            rows[col] = pd.to_numeric(rows[col], errors="coerce")

    start_dt = datetime.combine(start_date, datetime.min.time(), tzinfo=timezone.utc)
    end_dt = datetime.combine(end_date, datetime.max.time(), tzinfo=timezone.utc) if end_date is not None else None
    rows = rows[rows["Date"] >= start_dt]
    if end_dt is not None:
        rows = rows[rows["Date"] <= end_dt]
    rows = rows.dropna(subset=["Date", "Close"]).sort_values("Date")

    out: list[ChartSeriesPoint] = []
    for _, row in rows.iterrows():
        ts = row["Date"]
        close = row["Close"]
        if pd.isna(ts) or pd.isna(close):
            continue
        open_value = row["Open"] if "Open" in rows.columns else math.nan
        high_value = row["High"] if "High" in rows.columns else math.nan
        low_value = row["Low"] if "Low" in rows.columns else math.nan
        out.append(
            ChartSeriesPoint(
                ts=ts.to_pydatetime(),
                value=float(close),
                open=None if pd.isna(open_value) else float(open_value),
                high=None if pd.isna(high_value) else float(high_value),
                low=None if pd.isna(low_value) else float(low_value),
                close=float(close),
            )
        )

    _ft_points_cache_set(cache_key, out, ttl_seconds=_ft_points_ttl_seconds(end_date))
    return _clone_points(out)


def _search_display_label(row: ChartSearchItem) -> str:
    label = str(row.label or "").strip()
    return _LEADING_SEARCH_TAGS_RE.sub("", label).strip()


def _is_baha_future_contract(row: ChartSearchItem) -> bool:
    return row.source == "baha" and "future" in str(row.provider_type or "").strip().lower()


def _search_match_score(query: str, row: ChartSearchItem) -> int:
    q = str(query or "").strip().lower()
    if not q:
        return 5
    symbol = str(row.symbol or "").strip().lower()
    identifier = str(row.identifier or "").strip().lower()
    label = str(row.label or "").strip().lower()
    display_label = _search_display_label(row).lower()
    if symbol == q or identifier == q:
        return 0
    if _is_baha_future_contract(row) and display_label.startswith(q):
        return 0
    if symbol.startswith(q) or identifier.startswith(q):
        return 1
    if q in symbol or q in identifier:
        return 2
    if display_label.startswith(q) or label.startswith(q):
        return 3
    if q in display_label or q in label:
        return 4
    return 5


def _search_asset_rank(row: ChartSearchItem) -> int:
    return {"equities": 0, "etfs": 1, "funds": 2, "fixed_income": 3, "other": 4}.get(row.asset_type, 5)


def _search_source_rank(row: ChartSearchItem) -> int:
    if row.asset_type in {"equities", "etfs"}:
        return {"alpaca": 0, "ft": 1, "csv": 1, "baha": 2, "finra": 3}.get(row.source, 5)
    if row.asset_type == "funds":
        return {"ft": 0, "csv": 1}.get(row.source, 4)
    if row.asset_type == "fixed_income":
        return {"finra": 0}.get(row.source, 4)
    if row.asset_type == "other":
        return {"baha": 0}.get(row.source, 4)
    return 5


def _search_dedupe_key(row: ChartSearchItem) -> str:
    if row.asset_type in {"equities", "etfs"}:
        return f"{row.asset_type}|{row.symbol.strip().upper()}"
    if row.asset_type == "fixed_income":
        return f"{row.asset_type}|{str(row.bond_type or '').strip().upper()}|{row.identifier.strip().upper()}"
    return f"{row.asset_type}|{row.identifier.strip().upper()}"


def _run_parallel_search_jobs(jobs: list[tuple[str, callable]]) -> dict[str, list[ChartSearchItem]]:
    if not jobs:
        return {}
    out: dict[str, list[ChartSearchItem]] = {}
    with ThreadPoolExecutor(max_workers=min(len(jobs), 8)) as executor:
        future_map = {executor.submit(runner): name for name, runner in jobs}
        try:
            for future in as_completed(future_map, timeout=SEARCH_PROVIDER_TIMEOUT_SECONDS):
                name = future_map[future]
                try:
                    out[name] = future.result(timeout=SEARCH_PROVIDER_TIMEOUT_SECONDS)
                except Exception as exc:
                    logger.warning("chart_search provider=%s error=%s", name, exc)
                    out[name] = []
        except Exception as exc:
            logger.warning("chart_search parallel timeout/error: %s", exc)
    for name, _runner in jobs:
        out.setdefault(name, [])
    return out


class ChartDataProvider(Protocol):
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        ...

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        ...

class AlpacaEquityProvider:
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        if kind not in {"all", "stocks", "etfs"}:
            return []
        items: list[ChartSearchItem] = []
        used = set[str]()
        try:
            rows = search_us_equity_assets(query, kind=kind, limit=limit)
        except Exception:
            rows = []
        for row in rows:
            asset_type = str(row.get("asset_type", "")).strip().lower()
            if asset_type not in {"equities", "etfs"}:
                continue
            symbol = str(row.get("symbol", "")).strip().upper()
            if not symbol:
                continue
            dedupe = f"{asset_type}|{symbol}"
            if dedupe in used:
                continue
            used.add(dedupe)
            name = str(row.get("name", "")).strip() or symbol
            items.append(
                ChartSearchItem(
                    asset_type=asset_type,  # type: ignore[arg-type]
                    identifier=symbol,
                    symbol=symbol,
                    label=f"[{asset_type.upper()}] {name} | {symbol}",
                    source="alpaca",
                    exchange=str(row.get("exchange", "")).strip() or None,
                    tradable=bool(row.get("tradable", False)),
                    delay_minutes=15,
                )
            )
            if len(items) >= limit:
                break
        return items[:limit]

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        symbol = instrument.identifier.strip().upper()
        if request.metric != "price":
            raise ValueError("metric=yield e permitido apenas para renda fixa.")

        if not alpaca_credentials_configured():
            return ChartSeriesItem(
                instrument=instrument,
                source="alpaca",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message="Credenciais Alpaca nao configuradas para equities/etfs.",
                points=[],
            )

        delay_minutes = 15 if request.feed == "delayed_sip" else 0
        start, end = _resolve_time_window(request, interval=interval, delay_minutes=delay_minutes)
        feeds_to_try: list[ChartFeed] = [request.feed]
        if request.feed == "delayed_sip":
            feeds_to_try.extend(["sip", "iex"])

        errors: list[str] = []
        for idx, feed in enumerate(feeds_to_try):
            try:
                bars_by_symbol = fetch_stock_bars(
                    symbols=[symbol],
                    timeframe=interval,
                    start=start,
                    end=end,
                    feed=feed,
                )
                bars = bars_by_symbol.get(symbol, [])
                points: list[ChartSeriesPoint] = []
                for row in bars:
                    ts = _as_dt(row.get("t"))
                    close = _as_float(row.get("c"))
                    if ts is None:
                        continue
                    points.append(
                        ChartSeriesPoint(
                            ts=ts,
                            value=close,
                            open=_as_float(row.get("o")),
                            high=_as_float(row.get("h")),
                            low=_as_float(row.get("l")),
                            close=close,
                        )
                    )
                if points:
                    return ChartSeriesItem(
                        instrument=instrument,
                        source="alpaca",
                        feed_used=feed,
                        delayed_minutes=15 if feed == "delayed_sip" else 0,
                        status="fallback" if idx > 0 else "ok",
                        message=None if idx == 0 else f"Fallback de feed para {feed}.",
                        points=points,
                    )
                errors.append(f"sem dados no feed={feed}")
            except Exception as exc:
                errors.append(f"feed={feed}: {exc}")

        return ChartSeriesItem(
            instrument=instrument,
            source="alpaca",
            feed_used=request.feed,
            delayed_minutes=delay_minutes,
            status="error",
            message=" | ".join(errors) if errors else "Sem dados para o ativo.",
            points=[],
        )


class FtEquityEtfProvider:
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        if kind not in {"all", "stocks", "etfs"}:
            return []
        try:
            rows = search_asset_suggestions(query, kind=kind, limit=max(limit * 2, 12))
        except Exception:
            rows = []
        out: list[ChartSearchItem] = []
        seen: set[str] = set()
        for row in rows:
            if row.asset_type not in {"equities", "etfs"}:
                continue
            asset_type = row.asset_type
            symbol = str(row.symbol or row.identifier).strip().upper()
            identifier = str(row.identifier or symbol).strip().upper()
            if not symbol or not identifier:
                continue
            dedupe_key = f"{asset_type}|{symbol}"
            if dedupe_key in seen:
                continue
            seen.add(dedupe_key)
            out.append(
                ChartSearchItem(
                    asset_type=asset_type,
                    identifier=identifier,
                    symbol=symbol,
                    label=str(row.label or f"[{asset_type.upper()}] {symbol}"),
                    source="ft",
                    delay_minutes=None,
                )
            )
            if len(out) >= limit:
                break
        return out[:limit]

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        del interval
        if request.metric != "price":
            raise ValueError("metric=yield e permitido apenas para renda fixa.")
        identifier = instrument.identifier.strip().upper()
        start, end = _resolve_time_window(request, interval="1D")
        try:
            points = _ft_points_from_history(
                identifier,
                start_date=start.date(),
                end_date=end.date(),
                asset_type_hint=instrument.asset_type,
            )
        except Exception as exc:
            return ChartSeriesItem(
                instrument=instrument,
                source="ft",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message=str(exc),
                points=[],
            )
        if not points:
            return ChartSeriesItem(
                instrument=instrument,
                source="ft",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message="Sem dados no FT para o ativo.",
                points=[],
            )
        return ChartSeriesItem(
            instrument=instrument,
            source="ft",
            feed_used=None,
            delayed_minutes=None,
            status="ok",
            points=points,
        )


class FtFundProvider:
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        if kind not in {"all", "fundos"}:
            return []
        try:
            rows = search_asset_suggestions(query, kind="fundos", limit=max(limit, 12))
        except Exception:
            rows = []
        out: list[ChartSearchItem] = []
        seen: set[str] = set()
        for row in rows:
            if row.asset_type != "funds":
                continue
            identifier = str(row.identifier).strip().upper()
            if not identifier or identifier in seen:
                continue
            seen.add(identifier)
            source = row.source if row.source in {"csv", "ft"} else "ft"
            out.append(
                ChartSearchItem(
                    asset_type="funds",
                    identifier=identifier,
                    symbol=str(row.symbol).strip().upper() or identifier,
                    label=row.label,
                    source=source,  # type: ignore[arg-type]
                    delay_minutes=None,
                )
            )
            if len(out) >= limit:
                break
        return out

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        del interval
        if request.metric != "price":
            raise ValueError("Fundos aceitam apenas metric=price.")
        identifier = instrument.identifier.strip().upper()
        start, end = _resolve_time_window(request, interval="1D")
        try:
            points = _ft_points_from_history(
                identifier,
                start_date=start.date(),
                end_date=end.date(),
                asset_type_hint="funds",
            )
        except Exception as exc:
            return ChartSeriesItem(
                instrument=instrument,
                source="ft",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message=str(exc),
                points=[],
            )
        return ChartSeriesItem(
            instrument=instrument,
            source="ft",
            feed_used=None,
            delayed_minutes=None,
            status="ok" if points else "error",
            message=None if points else "Sem dados no FT para o ativo.",
            points=points,
        )


class FinraBondProvider:
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        if kind not in {"all", "fixed-income"}:
            return []
        try:
            rows = search_fixed_income_bonds(query=query, limit=max(limit * 4, 24))
        except Exception:
            rows = []
        out: list[ChartSearchItem] = []
        seen: set[str] = set()
        today = _utc_now().date()
        for row in rows:
            identifier = str(row.cusip or row.issue_symbol_identifier or "").strip().upper()
            if not identifier:
                continue
            bond_type = _normalize_bond_type(row.bond_type)
            key = f"{bond_type}|{identifier}"
            if key in seen:
                continue
            issuer = str(row.issuer_name or "").strip()
            symbol = str(row.issue_symbol_identifier or row.cusip or identifier).strip().upper()
            maturity_date = str(row.maturity_date or "").strip() or None
            if not maturity_date:
                continue
            try:
                maturity_dt = datetime.fromisoformat(maturity_date).date()
            except Exception:
                continue
            if maturity_dt < today:
                continue

            seen.add(key)
            maturity_suffix = f" - maturity {maturity_date}" if maturity_date else ""
            out.append(
                ChartSearchItem(
                    asset_type="fixed_income",
                    identifier=identifier,
                    symbol=symbol,
                    label=f"[BOND {bond_type}] {symbol} | {identifier} | {issuer or '-'}{maturity_suffix}",
                    source="finra",
                    bond_type=bond_type,
                    maturity_date=maturity_date,
                    delay_minutes=None,
                )
            )
            if len(out) >= limit:
                break
        return out

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        del interval
        identifier = instrument.identifier.strip().upper()
        bond_type = _normalize_bond_type(instrument.bond_type)
        start, end = _resolve_time_window(request, interval="1D")
        try:
            history = _load_bond_history_cached(
                bond_type=bond_type,
                identifier=identifier,
                start_date=start.date(),
                end_date=end.date(),
            )
        except Exception as exc:
            return ChartSeriesItem(
                instrument=ChartInstrumentRequest(asset_type="fixed_income", identifier=identifier, bond_type=bond_type),
                source="finra",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message=str(exc),
                points=[],
            )

        points: list[ChartSeriesPoint] = []
        for row in history.rows:
            ts = _as_dt(f"{row.trade_date}T00:00:00Z")
            if ts is None:
                continue
            value = row.last_sale_yield if request.metric == "yield" else row.last_sale_price
            points.append(ChartSeriesPoint(ts=ts, value=value))

        points = _carry_forward(points)
        return ChartSeriesItem(
            instrument=ChartInstrumentRequest(asset_type="fixed_income", identifier=identifier, bond_type=bond_type),
            source="finra",
            feed_used=None,
            delayed_minutes=None,
            status="ok" if points else "error",
            message=None if points else "Sem dados FINRA para o ativo.",
            points=points,
        )

class BahaProvider:
    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        kind_norm = _normalize_kind(kind)
        if kind_norm in {"fundos", "fixed-income"}:
            return []
        raw = search_baha_suggestions(query, limit=max(limit * 2, 20))
        out: list[ChartSearchItem] = []
        for item in raw:
            asset_type = str(item.get("asset_type", "")).strip().lower()
            if asset_type not in {"equities", "etfs", "other"}:
                continue
            if kind_norm == "stocks" and asset_type != "equities":
                continue
            if kind_norm == "etfs" and asset_type != "etfs":
                continue
            if kind_norm == "other" and asset_type != "other":
                continue

            identifier = str(item.get("identifier", "")).strip().lower()
            symbol = str(item.get("symbol", "")).strip().upper() or identifier.upper()
            provider_type = str(item.get("provider_type", "")).strip() or "Unknown"
            name = str(item.get("name", "")).strip() or symbol
            if asset_type in {"equities", "etfs"}:
                prefix = asset_type.upper()
            else:
                prefix = f"BAHA {provider_type.upper()}"

            out.append(
                ChartSearchItem(
                    asset_type=asset_type,  # type: ignore[arg-type]
                    identifier=identifier,
                    symbol=symbol,
                    label=f"[{prefix}] {name} | {symbol}",
                    source="baha",
                    provider_type=provider_type,
                    delay_minutes=None,
                )
            )
            if len(out) >= limit:
                break
        return out[:limit]

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        del interval
        if request.metric != "price":
            raise ValueError("metric=yield e permitido apenas para renda fixa.")

        resolved = resolve_baha_tts(instrument.identifier.strip(), desired_asset_type=instrument.asset_type)
        if not resolved:
            return ChartSeriesItem(
                instrument=instrument,
                source="baha",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message="Nao foi possivel resolver TTS na Baha para o ativo.",
                points=[],
            )

        start, end = _resolve_time_window(request, interval="1D")
        try:
            bars = fetch_baha_history(resolved, from_date=start.date(), to_date=end.date(), interval="DAILY")
        except Exception as exc:
            return ChartSeriesItem(
                instrument=instrument,
                source="baha",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message=str(exc),
                points=[],
            )

        points: list[ChartSeriesPoint] = []
        for row in bars:
            ts = _as_dt(row.get("t"))
            if ts is None:
                continue
            close = _as_float(row.get("c"))
            points.append(
                ChartSeriesPoint(
                    ts=ts,
                    value=close,
                    open=_as_float(row.get("o")),
                    high=_as_float(row.get("h")),
                    low=_as_float(row.get("l")),
                    close=close,
                )
            )

        if not points:
            return ChartSeriesItem(
                instrument=instrument,
                source="baha",
                feed_used=None,
                delayed_minutes=None,
                status="error",
                message="Sem dados na Baha para o ativo.",
                points=[],
            )
        return ChartSeriesItem(
            instrument=instrument,
            source="baha",
            feed_used=None,
            delayed_minutes=None,
            status="ok",
            points=points,
        )


class EquityEtfFallbackProvider:
    def __init__(self, *, alpaca: AlpacaEquityProvider, ft: FtEquityEtfProvider, baha: BahaProvider):
        self._alpaca = alpaca
        self._ft = ft
        self._baha = baha

    def search(self, *, query: str, kind: str, limit: int) -> list[ChartSearchItem]:
        del query, kind, limit
        return []

    def get_series(
        self,
        *,
        instrument: ChartInstrumentRequest,
        request: ChartSeriesRequest,
        interval: str,
    ) -> ChartSeriesItem:
        if request.metric != "price":
            raise ValueError("metric=yield e permitido apenas para renda fixa.")

        hint = str(instrument.source_hint or "").strip().lower()
        prefer_baha = hint == "baha" or instrument.identifier.strip().lower().startswith("tts-")
        chain: list[tuple[ChartSource, ChartDataProvider]]
        if prefer_baha:
            chain = [("baha", self._baha), ("alpaca", self._alpaca), ("ft", self._ft)]
        else:
            chain = [("alpaca", self._alpaca), ("ft", self._ft), ("baha", self._baha)]

        errors: list[str] = []
        for idx, (source_name, provider) in enumerate(chain):
            try:
                item = provider.get_series(instrument=instrument, request=request, interval=interval)
            except Exception as exc:
                errors.append(f"{source_name}: {exc}")
                continue

            if item.points:
                if idx > 0 and item.status == "ok":
                    clone = item.model_copy(deep=True)
                    clone.status = "fallback"
                    clone.message = f"Fallback para {item.source}." if not clone.message else f"Fallback para {item.source}. {clone.message}"
                    return clone
                return item

            errors.append(f"{source_name}: {item.message or 'sem dados'}")

        return ChartSeriesItem(
            instrument=instrument,
            source=chain[0][0],
            feed_used=None,
            delayed_minutes=None,
            status="error",
            message=" | ".join(errors) if errors else "Sem dados para o ativo.",
            points=[],
        )


@dataclass(slots=True)
class _ProviderRegistry:
    equities: ChartDataProvider
    etfs: ChartDataProvider
    funds: ChartDataProvider
    fixed_income: ChartDataProvider
    other: ChartDataProvider
    alpaca_equity: AlpacaEquityProvider
    ft_equity: FtEquityEtfProvider
    baha: BahaProvider


_ALPACA_EQUITY = AlpacaEquityProvider()
_FT_EQUITY_ETF = FtEquityEtfProvider()
_BAHA = BahaProvider()

_REGISTRY = _ProviderRegistry(
    equities=EquityEtfFallbackProvider(alpaca=_ALPACA_EQUITY, ft=_FT_EQUITY_ETF, baha=_BAHA),
    etfs=EquityEtfFallbackProvider(alpaca=_ALPACA_EQUITY, ft=_FT_EQUITY_ETF, baha=_BAHA),
    funds=FtFundProvider(),
    fixed_income=FinraBondProvider(),
    other=_BAHA,
    alpaca_equity=_ALPACA_EQUITY,
    ft_equity=_FT_EQUITY_ETF,
    baha=_BAHA,
)


def chart_search(*, query: str, kind: str = "all", limit: int = 12) -> ChartSearchResponse:
    q = str(query or "").strip()
    if not q:
        return ChartSearchResponse(items=[])

    limit_safe = max(1, min(20, int(limit)))
    fetch_limit = max(limit_safe * 2, 12)
    kind_norm = _normalize_kind(kind)

    jobs: list[tuple[str, callable]] = []
    if kind_norm in {"all", "stocks", "etfs"}:
        jobs.extend(
            [
                ("alpaca", lambda: _REGISTRY.alpaca_equity.search(query=q, kind=kind_norm, limit=fetch_limit)),
                ("ft_equity", lambda: _REGISTRY.ft_equity.search(query=q, kind=kind_norm, limit=fetch_limit)),
                ("baha_eq", lambda: _REGISTRY.baha.search(query=q, kind=kind_norm, limit=fetch_limit)),
            ]
        )
    if kind_norm in {"all", "fundos"}:
        jobs.append(("funds", lambda: _REGISTRY.funds.search(query=q, kind="fundos", limit=fetch_limit)))
    if kind_norm in {"all", "fixed-income"}:
        jobs.append(("fixed_income", lambda: _REGISTRY.fixed_income.search(query=q, kind="fixed-income", limit=fetch_limit)))
    if kind_norm in {"all", "other"}:
        jobs.append(("baha_other", lambda: _REGISTRY.baha.search(query=q, kind="other", limit=fetch_limit)))

    grouped = _run_parallel_search_jobs(jobs)
    rows = [row for chunk in grouped.values() for row in chunk]

    deduped: dict[str, ChartSearchItem] = {}
    for row in rows:
        key = _search_dedupe_key(row)
        current = deduped.get(key)
        if current is None:
            deduped[key] = row
            continue
        current_score = (
            _search_match_score(q, current),
            _search_asset_rank(current),
            _search_source_rank(current),
            current.label.lower(),
        )
        next_score = (
            _search_match_score(q, row),
            _search_asset_rank(row),
            _search_source_rank(row),
            row.label.lower(),
        )
        if next_score < current_score:
            deduped[key] = row

    ranked = list(deduped.values())
    ranked.sort(
        key=lambda row: (
            _search_match_score(q, row),
            _search_asset_rank(row),
            _search_source_rank(row),
            row.label.lower(),
        )
    )

    out: list[ChartSearchItem] = []
    for row in ranked:
        normalized = row.model_copy(deep=True)
        if normalized.asset_type == "fixed_income" and normalized.maturity_date and "maturity" not in normalized.label.lower():
            normalized.label = f"{normalized.label} - maturity {normalized.maturity_date}"
        out.append(normalized)
        if len(out) >= limit_safe:
            break
    return ChartSearchResponse(items=out)


def chart_series(payload: ChartSeriesRequest) -> ChartSeriesResponse:
    out: list[ChartSeriesItem] = []
    if len(payload.instruments) > 5:
        raise ValueError("instruments suporta no maximo 5 ativos.")

    for instrument in payload.instruments:
        if payload.metric == "yield" and instrument.asset_type != "fixed_income":
            raise ValueError("metric=yield e permitido apenas quando asset_type=fixed_income.")

        interval = _effective_interval(instrument.asset_type, payload.interval)
        cache_key = _cache_key(payload, instrument, interval)
        while True:
            cached = _series_cache_get(cache_key)
            if cached is not None:
                out.append(_attach_period_returns(cached))
                break

            wait_for_owner, owner_event = _series_inflight_acquire(cache_key)
            if wait_for_owner:
                owner_event.wait(timeout=10)
                continue

            try:
                start_ts = time.perf_counter()
                provider = getattr(_REGISTRY, instrument.asset_type)
                item = provider.get_series(instrument=instrument, request=payload, interval=interval)
                item = _attach_period_returns(item)
                elapsed_ms = round((time.perf_counter() - start_ts) * 1000, 2)
                logger.info(
                    "chart_series asset_type=%s source=%s source_hint=%s feed_requested=%s feed_used=%s fallback_used=%s latency_ms=%s message=%s",
                    instrument.asset_type,
                    item.source,
                    str(instrument.source_hint or ""),
                    payload.feed,
                    item.feed_used or payload.feed,
                    item.status == "fallback",
                    elapsed_ms,
                    item.message or "",
                )
                ttl_seconds = _series_cache_ttl_seconds(payload, interval=interval, instrument=instrument)
                _series_cache_set(cache_key, item, ttl_seconds=ttl_seconds)
                out.append(item)
                break
            finally:
                _series_inflight_release(cache_key)

    return ChartSeriesResponse(series=out)
