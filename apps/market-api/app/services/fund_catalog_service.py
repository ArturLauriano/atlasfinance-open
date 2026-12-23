from __future__ import annotations

import re
import unicodedata
from difflib import SequenceMatcher
from functools import lru_cache
from pathlib import Path

import pandas as pd

from app.core.settings import REPO_ROOT, settings

CATALOG_CANDIDATE_FILES = (REPO_ROOT / "fund_catalog.csv",)
ISIN_REGEX = re.compile(r"[A-Z]{2}[A-Z0-9]{10}")


def _normalize_search_text(value: str) -> str:
    text = str(value or "").strip().upper()
    if not text:
        return ""
    decomposed = unicodedata.normalize("NFKD", text)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return re.sub(r"[^A-Z0-9]+", " ", without_accents).strip()


def _compact_search_text(value: str) -> str:
    return re.sub(r"[^A-Z0-9]+", "", _normalize_search_text(value))


def _pick_catalog_file() -> Path | None:
    configured = settings.ATLAS_FUND_CATALOG_PATH.strip()
    candidates = (Path(configured),) if configured else CATALOG_CANDIDATE_FILES
    for path in candidates:
        if path.exists():
            return path
    return None


@lru_cache(maxsize=1)
def load_catalog() -> pd.DataFrame:
    path = _pick_catalog_file()
    empty = pd.DataFrame(columns=["FundName", "Isin", "FundOption"])
    if path is None:
        return empty

    try:
        df = pd.read_csv(path, sep=None, engine="python", encoding="utf-8-sig")
    except (ValueError, OSError):
        return empty

    normalized = {re.sub(r"[^a-z0-9]", "", col.lower()): col for col in df.columns}
    fund_col = normalized.get("fundname")
    isin_col = normalized.get("isin")
    if not fund_col or not isin_col:
        return empty

    # Only ingest public identifiers; any additional columns are discarded.
    out = df[[fund_col, isin_col]].dropna().copy()
    out.columns = ["FundName", "Isin"]
    out["FundName"] = out["FundName"].astype(str).str.strip()
    out["Isin"] = out["Isin"].astype(str).str.strip().str.upper()
    out = out[(out["FundName"] != "") & (out["Isin"] != "")]
    out = out.drop_duplicates(subset=["Isin"], keep="first")
    out["FundOption"] = out["FundName"] + " | " + out["Isin"]
    return out.sort_values("FundName").reset_index(drop=True)


def _local_fund_match_score(name: str, isin: str, query: str) -> float:
    q_norm = _normalize_search_text(query)
    q_compact = _compact_search_text(query)
    if not q_norm and not q_compact:
        return 0.0

    name_u = str(name).strip().upper()
    isin_u = str(isin).strip().upper()
    name_norm = _normalize_search_text(name_u)
    name_compact = _compact_search_text(name_u)
    isin_compact = _compact_search_text(isin_u)

    score = 0.0

    if q_compact:
        if isin_compact.startswith(q_compact):
            score += 900
        elif q_compact in isin_compact:
            score += 620

        if name_compact.startswith(q_compact):
            score += 620
        elif q_compact in name_compact:
            score += 440

    if q_norm:
        if name_norm.startswith(q_norm):
            score += 520
        elif q_norm in name_norm:
            score += 340

    terms = [term for term in q_norm.split() if term]
    if terms:
        matched_terms = sum(1 for term in terms if term in name_compact or term in isin_compact)
        if matched_terms == len(terms):
            score += 260 + len(terms) * 20
        elif matched_terms > 0:
            score += matched_terms * 70

    if q_compact and name_compact:
        score += SequenceMatcher(None, q_compact, name_compact).ratio() * 120
    elif q_norm and name_norm:
        score += SequenceMatcher(None, q_norm, name_norm).ratio() * 90
    return score


def search_local_funds(query: str, limit: int = 8) -> list[dict[str, object]]:
    q = str(query).strip()
    if not q:
        return []

    catalog_df = load_catalog()
    if catalog_df.empty:
        return []

    ranked: list[tuple[float, str, str]] = []
    for _, row in catalog_df.iterrows():
        name = str(row.get("FundName", "")).strip()
        isin = str(row.get("Isin", "")).strip().upper()
        if not name or not isin:
            continue
        score = _local_fund_match_score(name, isin, q)
        if score < 250:
            continue
        ranked.append((score, name, isin))

    ranked.sort(key=lambda item: item[0], reverse=True)
    out: list[dict[str, object]] = []
    seen: set[str] = set()
    for _, name, isin in ranked:
        if isin in seen:
            continue
        seen.add(isin)
        out.append(
            {
                "label": f"[FUND] {name} | {isin}",
                "name": name,
                "identifier": isin,
                "symbol": isin,
                "asset_type": "funds",
                "source": "csv",
                "xid": None,
            }
        )
        if len(out) >= limit:
            break
    return out


def extract_isin(value: str) -> str | None:
    text = str(value or "").strip().upper()
    if not text:
        return None
    if ISIN_REGEX.fullmatch(text):
        return text
    if ":" in text:
        base = text.split(":")[0].strip().upper()
        if ISIN_REGEX.fullmatch(base):
            return base
    return None
