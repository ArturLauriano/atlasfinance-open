from __future__ import annotations

import json
import threading
import time

import numpy as np
import pandas as pd

from app.schemas.contracts import (
    AllocationBucket,
    AssetLinkRow,
    ComparatorAssetMetrics,
    ComparatorFtRequest,
    ComparatorFtResponse,
    ComparatorRequest,
    ComparatorRiskRow,
    ComparatorSeriesPoint,
    CorrelationMatrix,
    MonthlyReturnCell,
    PortfolioSeriesPoint,
    SimulatorFtRunRequest,
    SimulatorFtRunResponse,
    SimulatorRunRequest,
    SimulatorRunResponse,
    YearReturn,
)
from app.services.connectors.ft_historical_connector import (
    FtTearsheetContext,
    build_price_matrix,
    fetch_ft_morningstar_category,
    fetch_ft_risk_snapshot,
    resolve_ft_tearsheet_context,
)
from app.services.portfolio_store import get_portfolio
from app.services.pandas_freq import month_end_freq, year_end_freq


_MONTH_END_FREQ = month_end_freq()
_YEAR_END_FREQ = year_end_freq()
_SIM_FT_CACHE_TTL_SECONDS = 180
_SIM_FT_CACHE_MAX_ITEMS = 24
_SIM_FT_CACHE: dict[str, tuple[float, SimulatorFtRunResponse]] = {}
_SIM_FT_CACHE_LOCK = threading.Lock()


def _build_prices_df(req: SimulatorRunRequest) -> pd.DataFrame:
    frames: list[pd.DataFrame] = []
    for asset, points in req.price_series.items():
        if not points:
            continue
        df = pd.DataFrame(
            {
                "Date": [p.date for p in points],
                asset: [p.value for p in points],
            }
        )
        df["Date"] = pd.to_datetime(df["Date"], utc=True).dt.tz_convert(None)
        df = df.set_index("Date").sort_index()
        frames.append(df)
    if not frames:
        return pd.DataFrame()
    return pd.concat(frames, axis=1, join="inner").dropna(how="any")


def _normalize_identifier(value: str) -> str:
    return str(value or "").strip().upper()


def _sim_ft_cache_key(req: SimulatorFtRunRequest) -> str:
    assets: list[dict[str, object]] = []
    for row in req.assets:
        identifier = _normalize_identifier(row.identifier)
        if not identifier:
            continue
        assets.append(
            {
                "identifier": identifier,
                "weight": round(float(row.weight), 10),
                "asset_class": str(row.asset_class or "").strip(),
            }
        )
    assets.sort(key=lambda item: str(item["identifier"]))
    payload = {
        "assets": assets,
        "start_date": req.start_date.isoformat(),
        "initial_value": round(float(req.initial_value), 8),
        "rebalance_monthly": bool(req.rebalance_monthly),
        "closed_month_only": bool(req.closed_month_only),
        "max_cache_age_days": int(req.max_cache_age_days),
    }
    return json.dumps(payload, ensure_ascii=True, sort_keys=True, separators=(",", ":"))


def _sim_ft_cache_get(key: str) -> SimulatorFtRunResponse | None:
    now = time.time()
    with _SIM_FT_CACHE_LOCK:
        cached = _SIM_FT_CACHE.get(key)
        if cached is None:
            return None
        ts, value = cached
        if now - ts > _SIM_FT_CACHE_TTL_SECONDS:
            _SIM_FT_CACHE.pop(key, None)
            return None
        return value.model_copy(deep=True)


def _sim_ft_cache_set(key: str, value: SimulatorFtRunResponse) -> None:
    now = time.time()
    with _SIM_FT_CACHE_LOCK:
        _SIM_FT_CACHE[key] = (now, value.model_copy(deep=True))
        if len(_SIM_FT_CACHE) <= _SIM_FT_CACHE_MAX_ITEMS:
            return
        oldest_keys = sorted(_SIM_FT_CACHE.items(), key=lambda item: item[1][0])[: len(_SIM_FT_CACHE) - _SIM_FT_CACHE_MAX_ITEMS]
        for old_key, _ in oldest_keys:
            _SIM_FT_CACHE.pop(old_key, None)


def _is_finite(value: object) -> bool:
    try:
        return bool(np.isfinite(value))
    except Exception:
        return False


def _nan_to_none(value: object) -> float | None:
    if not _is_finite(value):
        return None
    return float(value)


def _to_series_points(series: pd.Series) -> list[PortfolioSeriesPoint]:
    points: list[PortfolioSeriesPoint] = []
    for idx, value in series.items():
        if not _is_finite(value):
            continue
        points.append(
            PortfolioSeriesPoint(
                date=pd.Timestamp(idx).to_pydatetime(),
                value=float(value),
            )
        )
    return points


def _to_multiseries_points(frame: pd.DataFrame) -> list[ComparatorSeriesPoint]:
    points: list[ComparatorSeriesPoint] = []
    if frame.empty:
        return points
    for idx, row in frame.iterrows():
        values: dict[str, float] = {}
        for key, value in row.items():
            if _is_finite(value):
                values[str(key)] = float(value)
        points.append(
            ComparatorSeriesPoint(
                date=pd.Timestamp(idx).to_pydatetime(),
                values=values,
            )
        )
    return points


def _series_points_to_series(points: list[PortfolioSeriesPoint], name: str) -> pd.Series:
    rows: list[tuple[pd.Timestamp, float]] = []
    for item in points:
        rows.append((pd.Timestamp(item.date), float(item.value)))
    if not rows:
        return pd.Series(dtype=float, name=name)
    frame = pd.DataFrame(rows, columns=["Date", name]).set_index("Date").sort_index()
    return frame[name]


def _unique_labels(labels: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for label in labels:
        if label not in seen:
            seen[label] = 1
            out.append(label)
        else:
            seen[label] += 1
            out.append(f"{label} ({seen[label]})")
    return out


def _is_auto_class(value: str | None) -> bool:
    text = str(value or "").strip().lower()
    return text in {"", "outros", "auto", "automatico", "automático"}


def _compute_portfolio(
    prices: pd.DataFrame,
    weights: np.ndarray,
    initial_value: float,
    rebalance_monthly: bool,
) -> dict[str, object]:
    monthly_prices = prices.resample(_MONTH_END_FREQ).last().dropna(how="any")
    monthly_returns_assets = monthly_prices.pct_change().dropna(how="any")
    if monthly_prices.empty or monthly_returns_assets.empty:
        raise ValueError("Serie insuficiente para calculo mensal.")

    if rebalance_monthly:
        portfolio_monthly_returns = monthly_returns_assets.dot(weights)
        portfolio_value = (1 + portfolio_monthly_returns).cumprod() * initial_value
    else:
        first_prices = monthly_prices.iloc[0]
        shares = (initial_value * weights) / first_prices
        portfolio_value = (monthly_prices * shares).sum(axis=1)
        portfolio_monthly_returns = portfolio_value.pct_change().dropna()

    rolling_max = portfolio_value.cummax()
    drawdown = portfolio_value / rolling_max - 1

    years = (portfolio_value.index[-1] - portfolio_value.index[0]).days / 365.25
    cagr = (portfolio_value.iloc[-1] / portfolio_value.iloc[0]) ** (1 / years) - 1 if years > 0 else float("nan")
    vol_annual = float(portfolio_monthly_returns.std() * np.sqrt(12))

    return {
        "portfolio_value": portfolio_value,
        "monthly_returns": portfolio_monthly_returns,
        "drawdown": drawdown,
        "cagr": cagr,
        "vol_annual": vol_annual,
    }


def _annual_returns(portfolio_value: pd.Series) -> pd.Series:
    yearly = portfolio_value.resample(_YEAR_END_FREQ).last()
    yearly_ret = yearly.pct_change().dropna()
    yearly_ret.index = yearly_ret.index.year
    return yearly_ret


def _monthly_table(portfolio_value: pd.Series) -> pd.DataFrame:
    monthly = portfolio_value.resample(_MONTH_END_FREQ).last()
    monthly_ret = monthly.pct_change()
    table = monthly_ret.to_frame(name="ret")
    table["Year"] = table.index.year
    table["Month"] = table.index.strftime("%b")
    pivot = table.pivot(index="Year", columns="Month", values="ret")
    month_order = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    return pivot.reindex(columns=month_order)


def _trailing_returns(portfolio_value: pd.Series) -> pd.DataFrame:
    last_value = portfolio_value.iloc[-1]
    horizons = {
        "1M": 1,
        "3M": 3,
        "6M": 6,
        "1Y": 12,
        "3Y": 36,
        "5Y": 60,
        "10Y": 120,
    }
    results: dict[str, float] = {}
    monthly = portfolio_value.resample(_MONTH_END_FREQ).last()
    for label, months in horizons.items():
        if len(monthly) <= months:
            results[label] = np.nan
            continue
        start_value = monthly.iloc[-(months + 1)]
        years = months / 12
        results[label] = (last_value / start_value) ** (1 / years) - 1 if years > 0 else np.nan

    total_years = (monthly.index[-1] - monthly.index[0]).days / 365.25 if len(monthly) > 1 else 0
    if total_years > 0:
        results["Total"] = (last_value / monthly.iloc[0]) ** (1 / total_years) - 1
    else:
        results["Total"] = np.nan
    return pd.DataFrame(results, index=["Retorno"])


def _filter_failed_assets(
    identifiers: list[str],
    weights: np.ndarray,
    classes: list[str],
    prices: pd.DataFrame,
) -> tuple[list[str], np.ndarray, list[str], list[str]]:
    if prices.empty:
        return identifiers, weights, classes, identifiers

    available = set(prices.columns)
    kept_identifiers: list[str] = []
    kept_weights: list[float] = []
    kept_classes: list[str] = []
    dropped: list[str] = []
    for identifier, weight, klass in zip(identifiers, weights.tolist(), classes):
        if identifier in available:
            kept_identifiers.append(identifier)
            kept_weights.append(weight)
            kept_classes.append(klass)
        else:
            dropped.append(identifier)

    return kept_identifiers, np.array(kept_weights, dtype=float), kept_classes, dropped


def _drop_stale_assets(prices: pd.DataFrame, months: int = 3) -> list[str]:
    if prices.empty:
        return []
    last_valid = prices.apply(lambda col: col.last_valid_index())
    last_valid = last_valid.dropna()
    if last_valid.empty:
        return list(prices.columns)
    max_last = max(last_valid)
    cutoff = max_last - pd.DateOffset(months=months)
    stale: list[str] = []
    for col in prices.columns:
        last_date = last_valid.get(col)
        if last_date is None or pd.isna(last_date):
            stale.append(col)
        elif pd.Timestamp(last_date) < cutoff:
            stale.append(col)
    return stale


def _clip_to_closed_months(prices: pd.DataFrame) -> pd.DataFrame:
    if prices.empty:
        return prices
    now = pd.Timestamp.utcnow()
    if now.tzinfo is not None:
        now = now.tz_convert(None)
    month_start = now.to_period("M").to_timestamp()
    cutoff = month_start
    if getattr(prices.index, "tz", None) is not None:
        cutoff = cutoff.tz_localize(prices.index.tz)
    return prices.loc[prices.index < cutoff]


def _resolve_context(contexts: dict[str, FtTearsheetContext], identifier: str) -> FtTearsheetContext:
    current = contexts.get(identifier)
    if current and current.referer:
        return current
    try:
        return resolve_ft_tearsheet_context(identifier)
    except Exception:
        if current:
            return current
        return FtTearsheetContext(
            identifier=identifier,
            symbol=identifier,
            asset_type="funds",
            name=None,
            referer=None,
        )


def _build_corr_matrix(frame: pd.DataFrame, labels: list[str]) -> CorrelationMatrix | None:
    if frame.empty or len(frame.columns) == 0:
        return None
    corr = frame.corr().round(4)
    values: list[list[float | None]] = []
    for row_name in corr.index:
        row_values: list[float | None] = []
        for col_name in corr.columns:
            row_values.append(_nan_to_none(corr.loc[row_name, col_name]))
        values.append(row_values)
    return CorrelationMatrix(labels=labels, values=values)


def _safe_cagr_key(value: float | None) -> float:
    if value is None or not _is_finite(value):
        return float("-inf")
    return float(value)


def run_simulator(req: SimulatorRunRequest) -> SimulatorRunResponse:
    prices = _build_prices_df(req)
    if prices.empty:
        raise ValueError("price_series sem dados em comum.")

    assets = list(prices.columns)
    if set(req.weights.keys()) != set(assets):
        raise ValueError("weights deve conter exatamente os mesmos ativos de price_series.")

    weights = np.array([req.weights[a] for a in assets], dtype=float)
    weight_sum = weights.sum()
    if not np.isfinite(weight_sum) or abs(weight_sum) <= 1e-12:
        raise ValueError("weights inválidos.")
    weights = weights / weight_sum

    monthly_prices = prices.resample(_MONTH_END_FREQ).last().dropna(how="any")
    monthly_returns_assets = monthly_prices.pct_change().dropna(how="any")
    if monthly_returns_assets.empty:
        raise ValueError("série insuficiente para cálculo mensal.")

    if req.rebalance_monthly:
        portfolio_monthly_returns = monthly_returns_assets.dot(weights)
        portfolio_value = (1 + portfolio_monthly_returns).cumprod() * req.initial_value
    else:
        first_prices = monthly_prices.iloc[0]
        shares = (req.initial_value * weights) / first_prices
        portfolio_value = (monthly_prices * shares).sum(axis=1)
        portfolio_monthly_returns = portfolio_value.pct_change().dropna()

    rolling_max = portfolio_value.cummax()
    drawdown = portfolio_value / rolling_max - 1
    years = (portfolio_value.index[-1] - portfolio_value.index[0]).days / 365.25
    cagr = (portfolio_value.iloc[-1] / portfolio_value.iloc[0]) ** (1 / years) - 1 if years > 0 else float("nan")
    vol_annual = float(portfolio_monthly_returns.std() * np.sqrt(12))

    return SimulatorRunResponse(
        cagr=float(cagr),
        vol_annual=vol_annual,
        last_value=float(portfolio_value.iloc[-1]),
        monthly_return_mean=float(portfolio_monthly_returns.mean()),
        drawdown_min=float(drawdown.min()),
    )


def run_comparator(req: ComparatorRequest) -> list[ComparatorAssetMetrics]:
    sim_req = SimulatorRunRequest(
        initial_value=100.0,
        rebalance_monthly=True,
        price_series=req.price_series,
        weights={asset: 1.0 for asset in req.price_series.keys()},
    )
    prices = _build_prices_df(sim_req)
    if prices.empty:
        raise ValueError("price_series sem dados em comum.")

    results: list[ComparatorAssetMetrics] = []
    monthly = prices.resample(_MONTH_END_FREQ).last().dropna(how="any")
    monthly_ret = monthly.pct_change().dropna(how="any")
    for asset in monthly.columns:
        series = monthly[asset].dropna()
        ret = monthly_ret[asset].dropna()
        if len(series) < 2 or ret.empty:
            continue
        years = (series.index[-1] - series.index[0]).days / 365.25
        total = series.iloc[-1] / series.iloc[0] - 1
        cagr = (series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1 if years > 0 else float("nan")
        vol = ret.std() * np.sqrt(12)
        dd = (series / series.cummax() - 1).min()
        results.append(
            ComparatorAssetMetrics(
                asset=asset,
                identifier=asset,
                total_return=float(total),
                cagr=float(cagr),
                vol_annual=float(vol),
                drawdown_min=float(dd),
            )
        )
    return sorted(results, key=lambda x: x.cagr, reverse=True)


def run_simulator_ft(req: SimulatorFtRunRequest) -> SimulatorFtRunResponse:
    cache_key = _sim_ft_cache_key(req)
    cached = _sim_ft_cache_get(cache_key)
    if cached is not None:
        return cached

    merged: dict[str, dict[str, object]] = {}
    for row in req.assets:
        identifier = _normalize_identifier(row.identifier)
        if not identifier:
            continue
        weight = float(row.weight)
        if not _is_finite(weight):
            continue
        klass = str(row.asset_class or "").strip() or "Outros"
        current = merged.get(identifier)
        if current is None:
            merged[identifier] = {"weight": weight, "class": klass}
        else:
            current["weight"] = float(current["weight"]) + weight
            if str(current["class"]) == "Outros" and klass != "Outros":
                current["class"] = klass

    identifiers = list(merged.keys())
    if not identifiers:
        raise ValueError("Informe ao menos um ativo valido.")

    weights = np.array([float(merged[identifier]["weight"]) for identifier in identifiers], dtype=float)
    classes = [str(merged[identifier]["class"]) for identifier in identifiers]
    if weights.sum() <= 0:
        raise ValueError("A soma das alocacoes deve ser maior que 0.")
    weights = weights / weights.sum()

    prices_raw, names, _, contexts = build_price_matrix(
        identifiers=identifiers,
        start_date=req.start_date,
        max_age_days=req.max_cache_age_days,
        join="outer",
        dropna=False,
    )
    if req.closed_month_only:
        prices_raw = _clip_to_closed_months(prices_raw)
    if prices_raw.empty:
        raise ValueError("Sem dados suficientes para o intervalo informado.")

    stale_assets = _drop_stale_assets(prices_raw, months=3)
    prices = prices_raw.drop(columns=stale_assets, errors="ignore").dropna(how="any")
    if prices.empty:
        raise ValueError("Sem dados suficientes para o intervalo informado.")

    identifiers, weights, classes, dropped_assets = _filter_failed_assets(identifiers, weights, classes, prices)
    dropped_assets = list(dict.fromkeys(stale_assets + dropped_assets))
    if len(identifiers) == 0 or len(weights) == 0:
        raise ValueError("Nenhum ativo valido retornou dados.")

    weights = weights / weights.sum()
    contexts = {identifier: _resolve_context(contexts, identifier) for identifier in identifiers}

    # Atualiza nomes com resolução mais precisa quando disponível.
    resolved_names: dict[str, str] = {}
    for identifier in identifiers:
        context = contexts.get(identifier)
        resolved_names[identifier] = (
            str(context.name).strip()
            if context and context.name and str(context.name).strip()
            else names.get(identifier, identifier)
        )

    # Classe automática pelo FT Summary quando não houver classe explícita.
    resolved_classes: list[str] = []
    for identifier, original_class in zip(identifiers, classes):
        if _is_auto_class(original_class):
            context = contexts.get(identifier)
            try:
                resolved_classes.append(fetch_ft_morningstar_category(identifier, context=context))
            except Exception:
                resolved_classes.append("Outros")
        else:
            resolved_classes.append(original_class)

    result = _compute_portfolio(prices, weights, req.initial_value, req.rebalance_monthly)

    portfolio_value = result["portfolio_value"]
    monthly_returns = result["monthly_returns"]
    drawdown = result["drawdown"]

    metrics = SimulatorRunResponse(
        cagr=float(result["cagr"]),
        vol_annual=float(result["vol_annual"]),
        last_value=float(portfolio_value.iloc[-1]),
        monthly_return_mean=float(monthly_returns.mean()),
        drawdown_min=float(drawdown.min()),
    )

    annual = _annual_returns(portfolio_value)
    annual_rows: list[YearReturn] = [
        YearReturn(year=int(year), value=_nan_to_none(value))
        for year, value in annual.items()
    ]

    monthly_pivot = _monthly_table(portfolio_value)
    monthly_rows: list[MonthlyReturnCell] = []
    for year, row in monthly_pivot.iterrows():
        for month, value in row.items():
            monthly_rows.append(
                MonthlyReturnCell(
                    year=int(year),
                    month=str(month),
                    value=_nan_to_none(value),
                )
            )

    trailing_df = _trailing_returns(portfolio_value)
    trailing_map: dict[str, float | None] = {
        str(label): _nan_to_none(value)
        for label, value in trailing_df.iloc[0].to_dict().items()
    }

    by_asset = [
        AllocationBucket(label=resolved_names.get(identifier, identifier), weight=float(weight))
        for identifier, weight in zip(identifiers, weights.tolist())
    ]
    class_weights = pd.Series(weights, index=resolved_classes).groupby(level=0).sum()
    by_class = [
        AllocationBucket(label=str(label), weight=float(value))
        for label, value in class_weights.items()
    ]

    monthly_prices = prices.resample(_MONTH_END_FREQ).last().dropna(how="any")
    performance_base100 = (monthly_prices / monthly_prices.iloc[0]) * 100
    monthly_returns_assets = monthly_prices.pct_change().dropna(how="any")
    yearly_prices = prices.resample(_YEAR_END_FREQ).last().dropna(how="any")
    yearly_returns_assets = yearly_prices.pct_change().dropna(how="any")
    labels = _unique_labels([resolved_names.get(identifier, identifier) for identifier in identifiers])
    rename_map = dict(zip(identifiers, labels))
    monthly_prices = monthly_prices.rename(columns=rename_map)
    performance_base100 = performance_base100.rename(columns=rename_map)
    monthly_returns_assets = monthly_returns_assets.rename(columns=rename_map)
    yearly_returns_assets = yearly_returns_assets.rename(columns=rename_map)
    labels = list(monthly_prices.columns)

    links_rows: list[AssetLinkRow] = []
    for idx, identifier in enumerate(identifiers):
        context = contexts.get(identifier)
        links_rows.append(
            AssetLinkRow(
                identifier=identifier,
                asset=resolved_names.get(identifier, identifier),
                category=resolved_classes[idx] if idx < len(resolved_classes) else None,
                roa=None,
                summary_url=context.summary_url if context else None,
                risk_url=context.risk_url if context else None,
            )
        )

    response = SimulatorFtRunResponse(
        metrics=metrics,
        portfolio_roa=None,
        series=_to_series_points(portfolio_value),
        drawdown_series=_to_series_points(drawdown),
        prices_monthly=_to_multiseries_points(monthly_prices),
        performance_base100=_to_multiseries_points(performance_base100),
        annual_returns=annual_rows,
        monthly_returns=monthly_rows,
        trailing_returns=trailing_map,
        allocations_by_asset=by_asset,
        allocations_by_class=by_class,
        links=links_rows,
        correlation_monthly=_build_corr_matrix(monthly_returns_assets, labels),
        correlation_annual=_build_corr_matrix(yearly_returns_assets, labels),
        dropped_assets=dropped_assets,
    )
    _sim_ft_cache_set(cache_key, response)
    return response


def run_comparator_ft(req: ComparatorFtRequest) -> ComparatorFtResponse:
    portfolio_prefix = "PORT::"
    raw_identifiers = [str(value or "").strip() for value in req.identifiers if str(value or "").strip()]
    portfolio_names: list[str] = []
    asset_inputs: list[str] = []
    for raw in raw_identifiers:
        if raw.upper().startswith(portfolio_prefix):
            name = raw[len(portfolio_prefix) :].strip()
            if name:
                portfolio_names.append(name)
        else:
            asset_inputs.append(raw)

    identifiers = list(dict.fromkeys(_normalize_identifier(value) for value in asset_inputs if _normalize_identifier(value)))
    portfolio_names = list(dict.fromkeys(portfolio_names))
    if len(identifiers) + len(portfolio_names) < 2:
        raise ValueError("Selecione pelo menos 2 ativos para comparar.")

    prices_frames: list[pd.DataFrame] = []
    names: dict[str, str] = {}
    contexts: dict[str, FtTearsheetContext] = {}
    dropped_assets: list[str] = []

    if identifiers:
        prices_assets, names_assets, failed_assets, contexts_assets = build_price_matrix(
            identifiers=identifiers,
            start_date=req.start_date,
            max_age_days=req.max_cache_age_days,
        )
        if not prices_assets.empty:
            prices_frames.append(prices_assets)
        names.update(names_assets)
        contexts.update(contexts_assets)
        dropped_assets.extend(failed_assets)

    portfolio_metrics: dict[str, SimulatorRunResponse] = {}
    for name in portfolio_names:
        payload = get_portfolio(name)
        identifier = f"{portfolio_prefix}{name}"
        if not payload:
            dropped_assets.append(identifier)
            continue
        assets_payload = payload.get("assets") or []
        if not assets_payload:
            dropped_assets.append(identifier)
            continue
        try:
            sim_req = SimulatorFtRunRequest(
                assets=assets_payload,
                start_date=req.start_date,
                initial_value=float(payload.get("initial_value", 10000.0)),
                rebalance_monthly=bool(payload.get("rebalance_monthly", True)),
                max_cache_age_days=req.max_cache_age_days,
            )
            sim_result = run_simulator_ft(sim_req)
        except Exception:
            dropped_assets.append(identifier)
            continue

        series = _series_points_to_series(sim_result.series, identifier)
        if series.empty:
            dropped_assets.append(identifier)
            continue
        prices_frames.append(series.to_frame(name=identifier))
        names[identifier] = name
        portfolio_metrics[identifier] = sim_result.metrics

    if not prices_frames:
        raise ValueError("Sem dados em comum para os ativos selecionados.")

    prices = pd.concat(prices_frames, axis=1, join="inner").dropna(how="any")
    if prices.empty:
        raise ValueError("Sem dados em comum para os ativos selecionados.")

    monthly = prices.resample(_MONTH_END_FREQ).last().dropna(how="any")
    if monthly.empty or len(monthly.columns) < 2:
        raise ValueError("Sem dados em comum para os ativos selecionados.")
    monthly_ret = monthly.pct_change().dropna(how="any")
    base100 = (monthly / monthly.iloc[0]) * 100

    metrics: list[ComparatorAssetMetrics] = []
    risk_rows: list[ComparatorRiskRow] = []
    for identifier in monthly.columns:
        series = monthly[identifier]
        ret = monthly_ret[identifier] if identifier in monthly_ret.columns else pd.Series(dtype=float)
        years = (series.index[-1] - series.index[0]).days / 365.25
        cagr = (series.iloc[-1] / series.iloc[0]) ** (1 / years) - 1 if years > 0 else np.nan
        vol = ret.std() * np.sqrt(12) if not ret.empty else np.nan
        sharpe = (ret.mean() * 12) / vol if _is_finite(vol) and float(vol) > 0 and not ret.empty else np.nan
        dd = (series / series.cummax() - 1).min()
        total = series.iloc[-1] / series.iloc[0] - 1

        if identifier.startswith(portfolio_prefix):
            portfolio_name = names.get(identifier, identifier)
            sim_metrics = portfolio_metrics.get(identifier)
            metrics.append(
                ComparatorAssetMetrics(
                    asset=portfolio_name,
                    identifier=identifier,
                    total_return=float(total),
                    cagr=float(sim_metrics.cagr) if sim_metrics else float(cagr),
                    vol_annual=float(sim_metrics.vol_annual) if sim_metrics else float(vol),
                    drawdown_min=float(sim_metrics.drawdown_min) if sim_metrics else float(dd),
                    sharpe=_nan_to_none(sharpe),
                )
            )
            continue

        context = _resolve_context(contexts, identifier)
        metrics.append(
            ComparatorAssetMetrics(
                asset=names.get(identifier, identifier),
                identifier=identifier,
                total_return=float(total),
                cagr=float(cagr),
                vol_annual=float(vol),
                drawdown_min=float(dd),
                sharpe=_nan_to_none(sharpe),
                summary_url=context.summary_url,
                risk_url=context.risk_url,
            )
        )

        if req.include_ft_risk:
            try:
                snapshot = fetch_ft_risk_snapshot(identifier, context=context)
                risk_rows.append(
                    ComparatorRiskRow(
                        identifier=identifier,
                        asset=names.get(identifier, identifier),
                        benchmark=str(snapshot.get("benchmark")) if snapshot.get("benchmark") else None,
                        sharpe_1y=_nan_to_none(snapshot.get("1Y_Sharpe ratio_float")),
                        sharpe_3y=_nan_to_none(snapshot.get("3Y_Sharpe ratio_float")),
                        sharpe_5y=_nan_to_none(snapshot.get("5Y_Sharpe ratio_float")),
                        vol_1y=_nan_to_none(snapshot.get("1Y_Standard deviation_float")),
                        vol_3y=_nan_to_none(snapshot.get("3Y_Standard deviation_float")),
                        vol_5y=_nan_to_none(snapshot.get("5Y_Standard deviation_float")),
                        summary_url=context.summary_url,
                        risk_url=context.risk_url,
                    )
                )
            except Exception:
                risk_rows.append(
                    ComparatorRiskRow(
                        identifier=identifier,
                        asset=names.get(identifier, identifier),
                        benchmark=None,
                        summary_url=context.summary_url,
                        risk_url=context.risk_url,
                    )
                )

    sorted_metrics = sorted(metrics, key=lambda item: _safe_cagr_key(item.cagr), reverse=True)
    base100_points: list[ComparatorSeriesPoint] = []
    for idx, row in base100.iterrows():
        values: dict[str, float] = {}
        for identifier, value in row.items():
            if _is_finite(value):
                values[str(identifier)] = float(value)
        base100_points.append(
            ComparatorSeriesPoint(
                date=pd.Timestamp(idx).to_pydatetime(),
                values=values,
            )
        )

    missing = [identifier for identifier in identifiers if identifier not in monthly.columns]
    missing += [f"{portfolio_prefix}{name}" for name in portfolio_names if f"{portfolio_prefix}{name}" not in monthly.columns]
    dropped_assets.extend(missing)
    return ComparatorFtResponse(
        metrics=sorted_metrics,
        risk=risk_rows,
        base100=base100_points,
        dropped_assets=list(dict.fromkeys(dropped_assets)),
    )
