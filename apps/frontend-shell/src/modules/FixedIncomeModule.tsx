
import { type CSSProperties, type MouseEvent as ReactMouseEvent, type ReactNode, useEffect, useMemo, useRef, useState } from "react";

import {
  getFixedIncomeBondDetail,
  getFixedIncomeBondHistory,
  getFixedIncomeBonds,
  searchFixedIncomeBonds
} from "../api/services";
import { IssuerAutocomplete } from "../components/IssuerAutocomplete";
import { PlotlyLineChart } from "../components/PlotlyLineChart";
import type {
  FixedIncomeBondDetailResponse,
  FixedIncomeBondHistoryResponse,
  FixedIncomeBondRow,
  FixedIncomeBondSearchItem,
  FixedIncomeBondsResponse,
  FixedIncomeBondType
} from "../types/contracts";

const BOND_TYPE_OPTIONS: Array<{ value: FixedIncomeBondType; label: string }> = [
  { value: "CA", label: "Corporate/Agency" },
  { value: "TS", label: "Treasury" }
];

const SORTABLE_FIELDS_BY_BOND_TYPE: Record<FixedIncomeBondType, string[]> = {
  CA: [
    "issueSymbolIdentifier",
    "cusip",
    "issuerName",
    "lastSaleYield",
    "lastSalePrice",
    "couponRate",
    "maturityDate",
    "lastTradeDate",
    "standardAndPoorsRating",
    "moodysRating",
    "isCallable",
    "productSubTypeCode"
  ],
  TS: [
    "issueSymbolIdentifier",
    "cusip",
    "issuerName",
    "lastSaleYield",
    "lastSalePrice",
    "couponRate",
    "maturityDate",
    "lastTradeDate"
  ],
  TBA: ["issueSymbolIdentifier", "cusip", "lastSaleYield", "lastSalePrice", "couponRate", "maturityDate", "lastTradeDate"],
  MBS: ["issueSymbolIdentifier", "cusip", "lastSaleYield", "lastSalePrice", "couponRate", "maturityDate", "lastTradeDate"],
  ABS: [
    "issueSymbolIdentifier",
    "cusip",
    "issuerName",
    "lastSaleYield",
    "lastSalePrice",
    "couponRate",
    "maturityDate",
    "lastTradeDate",
    "moodysRating",
    "productSubTypeCode"
  ],
  CMO: [
    "issueSymbolIdentifier",
    "cusip",
    "issuerName",
    "lastSaleYield",
    "lastSalePrice",
    "couponRate",
    "maturityDate",
    "lastTradeDate",
    "moodysRating",
    "productSubTypeCode"
  ]
};

const CHART_COMPARE_COLORS = ["#4cc9f0", "#f45d48", "#ffd166", "#90be6d", "#f72585", "#4895ef", "#b892ff"];

type ChartMode = "yield" | "price";
type PriceRangeWindow = "1W" | "1M" | "1Y";
type WatchlistMap = Record<FixedIncomeBondType, string[]>;
type GridColumnId =
  | "watchlist"
  | "symbol"
  | "cusip"
  | "issuer"
  | "ytm"
  | "spread"
  | "price"
  | "priceBand"
  | "coupon"
  | "maturity"
  | "lastTrade"
  | "sp"
  | "moodys"
  | "callable"
  | "type";

interface PriceBandStats {
  min: number | null;
  max: number | null;
  last: number | null;
}

interface TreasuryBenchmark {
  identifier: string;
  maturityDate: string;
  latestYield: number | null;
}

interface TreasuryCurvePoint {
  tenorYears: number;
  yield: number;
}

interface GridColumnConfig {
  id: GridColumnId;
  label: string;
  minWidth: number;
  defaultWidth: number;
}

const WATCHLIST_STORAGE_KEY = "atlas.fixedIncome.watchlist.v1";
const VISIBLE_COLUMNS_STORAGE_KEY = "atlas.fixedIncome.columns.visible.v1";
const COLUMN_WIDTHS_STORAGE_KEY = "atlas.fixedIncome.columns.widths.v1";

const GRID_COLUMNS: GridColumnConfig[] = [
  { id: "watchlist", label: "WL", minWidth: 52, defaultWidth: 52 },
  { id: "symbol", label: "Symbol", minWidth: 140, defaultWidth: 170 },
  { id: "cusip", label: "CUSIP", minWidth: 140, defaultWidth: 170 },
  { id: "issuer", label: "Issuer", minWidth: 220, defaultWidth: 250 },
  { id: "ytm", label: "YTM %", minWidth: 96, defaultWidth: 100 },
  { id: "spread", label: "Spread", minWidth: 108, defaultWidth: 112 },
  { id: "price", label: "Price", minWidth: 96, defaultWidth: 100 },
  { id: "priceBand", label: "Price Range", minWidth: 188, defaultWidth: 210 },
  { id: "coupon", label: "Coupon %", minWidth: 98, defaultWidth: 102 },
  { id: "maturity", label: "Maturity", minWidth: 112, defaultWidth: 120 },
  { id: "lastTrade", label: "Last Trade", minWidth: 112, defaultWidth: 120 },
  { id: "sp", label: "S&P", minWidth: 88, defaultWidth: 96 },
  { id: "moodys", label: "Moody's", minWidth: 88, defaultWidth: 96 },
  { id: "callable", label: "Callable", minWidth: 82, defaultWidth: 90 },
  { id: "type", label: "Type", minWidth: 110, defaultWidth: 130 }
];

const DEFAULT_VISIBLE_COLUMNS: GridColumnId[] = GRID_COLUMNS.map((column) => column.id);

const DEFAULT_COLUMN_WIDTHS: Record<GridColumnId, number> = GRID_COLUMNS.reduce(
  (acc, column) => ({
    ...acc,
    [column.id]: column.defaultWidth
  }),
  {} as Record<GridColumnId, number>
);

const EMPTY_WATCHLIST: WatchlistMap = {
  CA: [],
  TS: [],
  TBA: [],
  MBS: [],
  ABS: [],
  CMO: []
};

function toText(value: string | number | boolean | null | undefined): string {
  const text = String(value ?? "").trim();
  return text || "-";
}

function formatPct(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "-";
  return `${value.toFixed(3)}%`;
}

function formatPrice(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "-";
  return value.toFixed(3);
}

function formatSpread(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "-";
  return `${value.toFixed(0)} bps`;
}

function formatFlag(value: boolean | null | undefined): string {
  if (value === true) return "Yes";
  if (value === false) return "No";
  return "-";
}

function rowIdentifier(row: FixedIncomeBondRow): string {
  return row.cusip ?? row.issue_symbol_identifier ?? "";
}

function parseDateText(value: string | null | undefined): Date | null {
  const text = String(value || "").trim();
  if (!text) return null;
  const parsed = new Date(text.slice(0, 10));
  if (!Number.isFinite(parsed.getTime())) return null;
  return parsed;
}

function diffYears(start: Date, end: Date): number {
  const millis = end.getTime() - start.getTime();
  return millis / (1000 * 60 * 60 * 24 * 365.25);
}

function toCurvePoint(maturityDate: string | null | undefined, refDate: Date, yieldValue: number | null | undefined): TreasuryCurvePoint | null {
  if (yieldValue === null || yieldValue === undefined || !Number.isFinite(yieldValue) || yieldValue <= 0) return null;
  const maturity = parseDateText(maturityDate);
  if (!maturity) return null;
  const tenorYears = diffYears(refDate, maturity);
  if (!Number.isFinite(tenorYears) || tenorYears <= 0) return null;
  return { tenorYears, yield: yieldValue };
}

function interpolateCurveYield(points: TreasuryCurvePoint[], tenorYears: number): number | null {
  if (!Number.isFinite(tenorYears) || tenorYears <= 0) return null;
  const sorted = [...points]
    .filter((point) => Number.isFinite(point.tenorYears) && Number.isFinite(point.yield))
    .sort((a, b) => a.tenorYears - b.tenorYears);
  if (sorted.length === 0) return null;
  if (sorted.length === 1) return sorted[0].yield;
  if (tenorYears <= sorted[0].tenorYears) return sorted[0].yield;
  if (tenorYears >= sorted[sorted.length - 1].tenorYears) return sorted[sorted.length - 1].yield;

  for (let idx = 1; idx < sorted.length; idx += 1) {
    const left = sorted[idx - 1];
    const right = sorted[idx];
    if (tenorYears > right.tenorYears) continue;
    const span = right.tenorYears - left.tenorYears;
    if (!Number.isFinite(span) || span <= 0) return left.yield;
    const ratio = (tenorYears - left.tenorYears) / span;
    return left.yield + (right.yield - left.yield) * ratio;
  }

  return sorted[sorted.length - 1].yield;
}

function spreadBpsFromCurve(
  bondYield: number | null | undefined,
  bondMaturityDate: string | null | undefined,
  tradeDate: string | Date | null | undefined,
  curve: TreasuryCurvePoint[]
): number | null {
  if (bondYield === null || bondYield === undefined || !Number.isFinite(bondYield) || bondYield <= 0) return null;
  const referenceDate = tradeDate instanceof Date ? tradeDate : parseDateText(String(tradeDate || ""));
  if (!referenceDate) return null;
  const maturityDate = parseDateText(bondMaturityDate);
  if (!maturityDate) return null;
  const tenor = diffYears(referenceDate, maturityDate);
  if (!Number.isFinite(tenor) || tenor <= 0) return null;
  const refYield = interpolateCurveYield(curve, tenor);
  if (refYield === null || !Number.isFinite(refYield)) return null;
  return (bondYield - refYield) * 100;
}

function defaultColumnWidths(): Record<GridColumnId, number> {
  return { ...DEFAULT_COLUMN_WIDTHS };
}

function safeVisibleColumns(raw: unknown): GridColumnId[] {
  if (!Array.isArray(raw)) return [...DEFAULT_VISIBLE_COLUMNS];
  const allowed = new Set<GridColumnId>(GRID_COLUMNS.map((column) => column.id));
  const out: GridColumnId[] = [];
  for (const item of raw) {
    const candidate = String(item || "") as GridColumnId;
    if (!allowed.has(candidate)) continue;
    if (out.includes(candidate)) continue;
    out.push(candidate);
  }
  return out.length > 0 ? out : [...DEFAULT_VISIBLE_COLUMNS];
}

function safeColumnWidths(raw: unknown): Record<GridColumnId, number> {
  const defaults = defaultColumnWidths();
  if (!raw || typeof raw !== "object") return defaults;
  const input = raw as Record<string, unknown>;
  const out = { ...defaults };
  for (const column of GRID_COLUMNS) {
    const value = Number(input[column.id]);
    if (!Number.isFinite(value)) continue;
    out[column.id] = Math.max(column.minWidth, Math.min(700, Math.floor(value)));
  }
  return out;
}

function parseWatchlist(raw: unknown): WatchlistMap {
  const out: WatchlistMap = {
    CA: [],
    TS: [],
    TBA: [],
    MBS: [],
    ABS: [],
    CMO: []
  };
  if (!raw || typeof raw !== "object") return out;
  const input = raw as Record<string, unknown>;
  (Object.keys(out) as FixedIncomeBondType[]).forEach((key) => {
    const value = input[key];
    if (!Array.isArray(value)) return;
    const seen = new Set<string>();
    for (const item of value) {
      const text = normalizeIdentifier(String(item || ""));
      if (!text) continue;
      const lower = text.toLowerCase();
      if (seen.has(lower)) continue;
      seen.add(lower);
      out[key].push(text);
    }
  });
  return out;
}

function mergeIssuerValues(current: string[], incoming: string[]): string[] {
  const out = [...current];
  const exists = new Set(current.map((item) => item.toLowerCase()));
  for (const value of incoming) {
    const text = String(value || "").trim();
    if (!text) continue;
    const key = text.toLowerCase();
    if (exists.has(key)) continue;
    exists.add(key);
    out.push(text);
  }
  return out;
}

function normalizeIdentifier(value: string): string {
  return String(value || "").trim().toUpperCase();
}

function mergeIdentifiers(current: string[], incoming: string[]): string[] {
  const out = [...current];
  const exists = new Set(current.map((item) => item.toLowerCase()));
  for (const value of incoming) {
    const normalized = normalizeIdentifier(value);
    if (!normalized) continue;
    const key = normalized.toLowerCase();
    if (exists.has(key)) continue;
    exists.add(key);
    out.push(normalized);
  }
  return out;
}

function searchItemIdentifier(item: FixedIncomeBondSearchItem): string {
  return normalizeIdentifier(String(item.cusip ?? item.issue_symbol_identifier ?? ""));
}

function searchItemLabel(item: FixedIncomeBondSearchItem): string {
  const symbol = toText(item.issue_symbol_identifier);
  const cusip = toText(item.cusip);
  const issuer = toText(item.issuer_name);
  return `${symbol} | ${cusip} | ${issuer}`;
}

function detailLabel(detail: FixedIncomeBondDetailResponse | undefined, fallbackIdentifier: string): string {
  if (!detail) return fallbackIdentifier;
  const symbol = toText(detail.bond.issue_symbol_identifier);
  const cusip = toText(detail.bond.cusip);
  if (symbol !== "-" && cusip !== "-") return `${symbol} (${cusip})`;
  if (symbol !== "-") return symbol;
  if (cusip !== "-") return cusip;
  return fallbackIdentifier;
}

function applyCarryForward(values: Array<number | null | undefined>): Array<number | null> {
  let lastValid: number | null = null;
  return values.map((value) => {
    if (value === null || value === undefined || !Number.isFinite(value) || value === 0) {
      return lastValid;
    }
    lastValid = value;
    return value;
  });
}

function movingAverage(values: Array<number | null>, period: number): Array<number | null> {
  const safePeriod = Math.max(2, Math.floor(period));
  const out: Array<number | null> = new Array(values.length).fill(null);
  const window: Array<number | null> = [];

  for (let i = 0; i < values.length; i += 1) {
    window.push(values[i]);
    if (window.length > safePeriod) {
      window.shift();
    }
    if (window.length < safePeriod) continue;

    let sum = 0;
    let valid = true;
    for (const item of window) {
      if (item === null || !Number.isFinite(item)) {
        valid = false;
        break;
      }
      sum += item;
    }
    if (valid) {
      out[i] = sum / safePeriod;
    }
  }

  return out;
}

function rangeStartDate(window: PriceRangeWindow): string {
  const days = window === "1W" ? 7 : window === "1M" ? 30 : 365;
  const now = new Date();
  now.setDate(now.getDate() - days);
  return now.toISOString().slice(0, 10);
}

export function FixedIncomeModule() {
  const [bondType, setBondType] = useState<FixedIncomeBondType>("CA");
  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(50);
  const [sortField, setSortField] = useState("lastTradeDate");
  const [sortOrder, setSortOrder] = useState<"asc" | "desc">("desc");

  const [searchDraft, setSearchDraft] = useState("");
  const [searchQuery, setSearchQuery] = useState("");

  const [issuerInput, setIssuerInput] = useState("");
  const [issuerFilter, setIssuerFilter] = useState("");
  const [issuerExact, setIssuerExact] = useState(false);
  const [issuerList, setIssuerList] = useState<string[]>([]);
  const [maturityYear, setMaturityYear] = useState("");

  const [notMaturedOnly, setNotMaturedOnly] = useState(true);
  const [excludeEmptyPrice, setExcludeEmptyPrice] = useState(true);
  const [excludeEmptyYield, setExcludeEmptyYield] = useState(true);

  const [payload, setPayload] = useState<FixedIncomeBondsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const [selectedBond, setSelectedBond] = useState<{ bondType: FixedIncomeBondType; identifier: string } | null>(null);
  const [activeRowIdentifier, setActiveRowIdentifier] = useState("");
  const [bondDetail, setBondDetail] = useState<FixedIncomeBondDetailResponse | null>(null);
  const [bondHistory, setBondHistory] = useState<FixedIncomeBondHistoryResponse | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [detailError, setDetailError] = useState("");
  const [historyError, setHistoryError] = useState("");
  const [chartMode, setChartMode] = useState<ChartMode>("yield");
  const [chartFullscreen, setChartFullscreen] = useState(false);
  const [maEnabled, setMaEnabled] = useState(true);
  const [maPeriod, setMaPeriod] = useState(21);
  const [copiedCode, setCopiedCode] = useState("");

  const [compareDraft, setCompareDraft] = useState("");
  const [compareIdentifiers, setCompareIdentifiers] = useState<string[]>([]);
  const [compareHistoryById, setCompareHistoryById] = useState<Record<string, FixedIncomeBondHistoryResponse>>({});
  const [compareDetailById, setCompareDetailById] = useState<Record<string, FixedIncomeBondDetailResponse>>({});
  const [compareLoading, setCompareLoading] = useState(false);
  const [compareError, setCompareError] = useState("");
  const [compareSuggestions, setCompareSuggestions] = useState<FixedIncomeBondSearchItem[]>([]);
  const [compareSuggestLoading, setCompareSuggestLoading] = useState(false);
  const [compareSuggestOpen, setCompareSuggestOpen] = useState(false);
  const [compareActiveIndex, setCompareActiveIndex] = useState(-1);

  const [leftSizePct, setLeftSizePct] = useState(62);
  const layoutRef = useRef<HTMLDivElement | null>(null);
  const compareWrapRef = useRef<HTMLDivElement | null>(null);
  const [resizing, setResizing] = useState(false);
  const copyTimeoutRef = useRef<number | null>(null);
  const columnMenuRef = useRef<HTMLDivElement | null>(null);
  const columnResizeRef = useRef<{ column: GridColumnId; startX: number; startWidth: number } | null>(null);

  const [priceRangeWindow, setPriceRangeWindow] = useState<PriceRangeWindow>("1M");
  const [priceBandById, setPriceBandById] = useState<Record<string, PriceBandStats>>({});
  const [priceBandLoading, setPriceBandLoading] = useState(false);
  const [watchlistOnly, setWatchlistOnly] = useState(false);
  const [watchlistRows, setWatchlistRows] = useState<FixedIncomeBondRow[]>([]);
  const [watchlistLoading, setWatchlistLoading] = useState(false);
  const [watchlistByType, setWatchlistByType] = useState<WatchlistMap>(() => {
    try {
      const raw = window.localStorage.getItem(WATCHLIST_STORAGE_KEY);
      if (!raw) return { ...EMPTY_WATCHLIST };
      return parseWatchlist(JSON.parse(raw));
    } catch {
      return { ...EMPTY_WATCHLIST };
    }
  });
  const [visibleColumns, setVisibleColumns] = useState<GridColumnId[]>(() => {
    try {
      const raw = window.localStorage.getItem(VISIBLE_COLUMNS_STORAGE_KEY);
      if (!raw) return [...DEFAULT_VISIBLE_COLUMNS];
      return safeVisibleColumns(JSON.parse(raw));
    } catch {
      return [...DEFAULT_VISIBLE_COLUMNS];
    }
  });
  const [columnWidths, setColumnWidths] = useState<Record<GridColumnId, number>>(() => {
    try {
      const raw = window.localStorage.getItem(COLUMN_WIDTHS_STORAGE_KEY);
      if (!raw) return defaultColumnWidths();
      return safeColumnWidths(JSON.parse(raw));
    } catch {
      return defaultColumnWidths();
    }
  });
  const [columnMenuOpen, setColumnMenuOpen] = useState(false);
  const [resizingColumn, setResizingColumn] = useState<GridColumnId | null>(null);
  const [treasuryBenchmarks, setTreasuryBenchmarks] = useState<TreasuryBenchmark[]>([]);
  const [treasuryLoading, setTreasuryLoading] = useState(false);
  const [treasuryError, setTreasuryError] = useState("");

  const sortFieldSet = useMemo(() => new Set(SORTABLE_FIELDS_BY_BOND_TYPE[bondType]), [bondType]);

  const maturityBounds = useMemo(() => {
    const text = maturityYear.trim();
    if (!/^\d{4}$/.test(text)) {
      return { from: undefined as string | undefined, to: undefined as string | undefined };
    }
    return {
      from: `${text}-01-01`,
      to: `${text}-12-31`
    };
  }, [maturityYear]);

  const priceRangeFrom = useMemo(() => rangeStartDate(priceRangeWindow), [priceRangeWindow]);
  const currentWatchlistIds = useMemo(() => watchlistByType[bondType] ?? [], [watchlistByType, bondType]);
  const sortedWatchlistRows = useMemo(() => {
    const rows = [...watchlistRows];
    const direction = sortOrder === "asc" ? 1 : -1;
    const numeric = new Set(["lastSaleYield", "lastSalePrice", "couponRate"]);
    const textValue = (value: unknown) => String(value ?? "").trim().toLowerCase();
    const numberValue = (value: unknown) => (typeof value === "number" && Number.isFinite(value) ? value : Number.NaN);

    rows.sort((left, right) => {
      const mapValue = (row: FixedIncomeBondRow) => {
        switch (sortField) {
          case "issueSymbolIdentifier":
            return row.issue_symbol_identifier;
          case "cusip":
            return row.cusip;
          case "issuerName":
            return row.issuer_name;
          case "lastSaleYield":
            return row.last_sale_yield;
          case "lastSalePrice":
            return row.last_sale_price;
          case "couponRate":
            return row.coupon_rate;
          case "maturityDate":
            return row.maturity_date;
          case "lastTradeDate":
            return row.last_trade_date;
          case "standardAndPoorsRating":
            return row.standard_and_poors_rating;
          case "moodysRating":
            return row.moodys_rating;
          case "isCallable":
            return row.is_callable === null || row.is_callable === undefined ? null : row.is_callable ? 1 : 0;
          case "productSubTypeCode":
            return row.product_sub_type_code ?? row.bond_type;
          default:
            return row.last_trade_date;
        }
      };

      const lValue = mapValue(left);
      const rValue = mapValue(right);
      if (numeric.has(sortField) || sortField === "isCallable") {
        const ln = numberValue(lValue);
        const rn = numberValue(rValue);
        if (Number.isNaN(ln) && Number.isNaN(rn)) return 0;
        if (Number.isNaN(ln)) return 1;
        if (Number.isNaN(rn)) return -1;
        return (ln - rn) * direction;
      }
      return textValue(lValue).localeCompare(textValue(rValue)) * direction;
    });

    return rows;
  }, [watchlistRows, sortField, sortOrder]);

  const tableRows = useMemo(() => (watchlistOnly ? sortedWatchlistRows : payload?.rows ?? []), [watchlistOnly, sortedWatchlistRows, payload]);

  const treasuryCurveCurrent = useMemo(() => {
    const now = new Date();
    return treasuryBenchmarks
      .map((item) => toCurvePoint(item.maturityDate, now, item.latestYield))
      .filter((item): item is TreasuryCurvePoint => item !== null)
      .sort((a, b) => a.tenorYears - b.tenorYears);
  }, [treasuryBenchmarks]);

  const spreadByIdentifier = useMemo(() => {
    const out: Record<string, number | null> = {};
    for (const row of tableRows) {
      const identifier = rowIdentifier(row);
      if (!identifier) continue;
      const tradeDate = row.last_trade_date ? parseDateText(row.last_trade_date) ?? new Date() : new Date();
      out[identifier] = spreadBpsFromCurve(row.last_sale_yield, row.maturity_date, tradeDate, treasuryCurveCurrent);
    }
    return out;
  }, [tableRows, treasuryCurveCurrent]);

  useEffect(() => {
    if (watchlistOnly) {
      setLoading(false);
      setError("");
      return;
    }

    let mounted = true;
    setLoading(true);
    setError("");

    getFixedIncomeBonds({
      bond_type: bondType,
      page,
      page_size: pageSize,
      q: searchQuery || undefined,
      issuer_name: issuerFilter || undefined,
      issuer_names: issuerList.length > 0 ? issuerList : undefined,
      issuer_exact: issuerFilter ? issuerExact : undefined,
      sort: sortField,
      sort_order: sortOrder,
      maturity_from: maturityBounds.from,
      maturity_to: maturityBounds.to,
      not_matured_only: notMaturedOnly,
      exclude_empty_price: excludeEmptyPrice,
      exclude_empty_yield: excludeEmptyYield
    })
      .then((out) => {
        if (!mounted) return;
        setPayload(out);
      })
      .catch((err) => {
        if (!mounted) return;
        setError(String(err));
      })
      .finally(() => {
        if (mounted) setLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [
    bondType,
    page,
    pageSize,
    searchQuery,
    issuerFilter,
    issuerList,
    issuerExact,
    sortField,
    sortOrder,
    maturityBounds.from,
    maturityBounds.to,
    notMaturedOnly,
    excludeEmptyPrice,
    excludeEmptyYield,
    watchlistOnly
  ]);

  useEffect(() => {
    if (!payload) return;
    if (page <= 1) return;
    if (payload.rows.length > 0) return;
    if (payload.total <= 0) return;
    setPage(1);
  }, [payload, page]);

  useEffect(() => {
    if (!selectedBond) {
      setBondDetail(null);
      setBondHistory(null);
      setDetailError("");
      setHistoryError("");
      return;
    }

    let mounted = true;
    setBondDetail(null);
    setBondHistory(null);
    setDetailLoading(true);
    setHistoryLoading(true);
    setDetailError("");
    setHistoryError("");

    getFixedIncomeBondDetail(selectedBond.bondType, selectedBond.identifier)
      .then((out) => {
        if (!mounted) return;
        setBondDetail(out);
      })
      .catch((err) => {
        if (!mounted) return;
        setDetailError(String(err));
      })
      .finally(() => {
        if (mounted) setDetailLoading(false);
      });

    getFixedIncomeBondHistory(selectedBond.bondType, selectedBond.identifier)
      .then((out) => {
        if (!mounted) return;
        setBondHistory(out);
      })
      .catch((err) => {
        if (!mounted) return;
        setHistoryError(String(err));
      })
      .finally(() => {
        if (mounted) setHistoryLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [selectedBond]);

  useEffect(() => {
    if (!selectedBond) return;
    setActiveRowIdentifier(selectedBond.identifier);
  }, [selectedBond]);

  useEffect(() => {
    setCompareDraft("");
    setCompareIdentifiers([]);
    setCompareHistoryById({});
    setCompareDetailById({});
    setCompareError("");
    setCompareSuggestions([]);
    setCompareSuggestOpen(false);
    setCompareActiveIndex(-1);
  }, [selectedBond?.identifier, selectedBond?.bondType]);

  useEffect(() => {
    function handleOutside(ev: MouseEvent) {
      if (!compareWrapRef.current) return;
      if (!compareWrapRef.current.contains(ev.target as Node)) {
        setCompareSuggestOpen(false);
        setCompareActiveIndex(-1);
      }
    }
    window.addEventListener("mousedown", handleOutside);
    return () => window.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    try {
      window.localStorage.setItem(WATCHLIST_STORAGE_KEY, JSON.stringify(watchlistByType));
    } catch {
      // no-op
    }
  }, [watchlistByType]);

  useEffect(() => {
    try {
      window.localStorage.setItem(VISIBLE_COLUMNS_STORAGE_KEY, JSON.stringify(visibleColumns));
    } catch {
      // no-op
    }
  }, [visibleColumns]);

  useEffect(() => {
    try {
      window.localStorage.setItem(COLUMN_WIDTHS_STORAGE_KEY, JSON.stringify(columnWidths));
    } catch {
      // no-op
    }
  }, [columnWidths]);

  useEffect(() => {
    function handleOutside(ev: MouseEvent) {
      if (!columnMenuRef.current) return;
      if (!columnMenuRef.current.contains(ev.target as Node)) {
        setColumnMenuOpen(false);
      }
    }
    window.addEventListener("mousedown", handleOutside);
    return () => window.removeEventListener("mousedown", handleOutside);
  }, []);

  useEffect(() => {
    if (!resizingColumn) return;
    function onMove(ev: MouseEvent) {
      const active = columnResizeRef.current;
      if (!active) return;
      const def = GRID_COLUMNS.find((column) => column.id === active.column);
      const minWidth = def?.minWidth ?? 80;
      const width = Math.max(minWidth, Math.min(700, Math.floor(active.startWidth + (ev.clientX - active.startX))));
      setColumnWidths((current) => ({
        ...current,
        [active.column]: width
      }));
    }
    function onUp() {
      setResizingColumn(null);
      columnResizeRef.current = null;
    }
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    return () => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
  }, [resizingColumn]);

  useEffect(() => {
    let mounted = true;
    if (!watchlistOnly) {
      setWatchlistRows([]);
      setWatchlistLoading(false);
      return;
    }

    const ids = currentWatchlistIds;
    if (ids.length === 0) {
      setWatchlistRows([]);
      setWatchlistLoading(false);
      return;
    }

    setWatchlistLoading(true);
    Promise.all(
      ids.map(async (identifier) => {
        try {
          const detail = await getFixedIncomeBondDetail(bondType, identifier);
          return detail.bond;
        } catch {
          return null;
        }
      })
    )
      .then((rows) => {
        if (!mounted) return;
        const nextRows = rows.filter((row): row is FixedIncomeBondRow => row !== null);
        setWatchlistRows(nextRows);
      })
      .finally(() => {
        if (mounted) setWatchlistLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [watchlistOnly, currentWatchlistIds, bondType]);

  useEffect(() => {
    let mounted = true;
    setTreasuryLoading(true);
    setTreasuryError("");

    getFixedIncomeBonds({
      bond_type: "TS",
      page: 1,
      page_size: 200,
      sort: "maturityDate",
      sort_order: "asc"
    })
      .then((out) => {
        if (!mounted) return;
        const candidates = out.rows
          .map((row) => ({
            identifier: rowIdentifier(row),
            maturityDate: row.maturity_date ?? "",
            latestYield: row.last_sale_yield ?? null
          }))
          .filter((item) => item.identifier && item.maturityDate);

        const withYield = candidates.filter(
          (item) => item.latestYield !== null && item.latestYield !== undefined && Number.isFinite(item.latestYield) && item.latestYield > 0
        );
        const selected = (withYield.length > 0 ? withYield : candidates).slice(0, 10);
        setTreasuryBenchmarks(selected);
      })
      .catch((err) => {
        if (!mounted) return;
        setTreasuryBenchmarks([]);
        setTreasuryError(String(err));
      })
      .finally(() => {
        if (mounted) setTreasuryLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    setCompareActiveIndex(-1);
  }, [compareDraft, compareSuggestions.length]);

  useEffect(() => {
    const query = compareDraft.trim();
    if (!selectedBond || query.length < 2) {
      setCompareSuggestions([]);
      setCompareSuggestLoading(false);
      return;
    }

    let mounted = true;
    const timer = window.setTimeout(async () => {
      try {
        setCompareSuggestLoading(true);
        const rows = await searchFixedIncomeBonds(query, {
          bond_type: selectedBond.bondType,
          limit: 10
        });
        if (!mounted) return;

        const selectedId = normalizeIdentifier(selectedBond.identifier);
        const seen = new Set<string>();
        const deduped: FixedIncomeBondSearchItem[] = [];

        for (const row of rows ?? []) {
          const identifier = searchItemIdentifier(row);
          if (!identifier) continue;
          if (identifier === selectedId) continue;
          if (compareIdentifiers.some((item) => item.toLowerCase() === identifier.toLowerCase())) continue;
          if (seen.has(identifier.toLowerCase())) continue;
          seen.add(identifier.toLowerCase());
          deduped.push(row);
        }

        setCompareSuggestions(deduped);
        setCompareSuggestOpen(true);
      } catch {
        if (!mounted) return;
        setCompareSuggestions([]);
      } finally {
        if (mounted) setCompareSuggestLoading(false);
      }
    }, 250);

    return () => {
      mounted = false;
      window.clearTimeout(timer);
    };
  }, [compareDraft, selectedBond, compareIdentifiers]);

  useEffect(() => {
    if (!selectedBond || compareIdentifiers.length === 0) {
      setCompareHistoryById({});
      setCompareDetailById({});
      setCompareError("");
      setCompareLoading(false);
      return;
    }

    let mounted = true;
    setCompareLoading(true);
    setCompareError("");

    Promise.all(
      compareIdentifiers.map(async (identifier) => {
        try {
          const [history, detail] = await Promise.all([
            getFixedIncomeBondHistory(selectedBond.bondType, identifier),
            getFixedIncomeBondDetail(selectedBond.bondType, identifier)
          ]);
          return { identifier, history, detail, error: null as string | null };
        } catch (err) {
          return {
            identifier,
            history: null as FixedIncomeBondHistoryResponse | null,
            detail: null as FixedIncomeBondDetailResponse | null,
            error: String(err)
          };
        }
      })
    )
      .then((results) => {
        if (!mounted) return;
        const nextHistory: Record<string, FixedIncomeBondHistoryResponse> = {};
        const nextDetail: Record<string, FixedIncomeBondDetailResponse> = {};
        const failed: string[] = [];

        for (const row of results) {
          if (row.history && row.detail) {
            nextHistory[row.identifier] = row.history;
            nextDetail[row.identifier] = row.detail;
          } else {
            failed.push(row.identifier);
          }
        }

        setCompareHistoryById(nextHistory);
        setCompareDetailById(nextDetail);
        if (failed.length > 0) {
          setCompareError(`Falha ao carregar comparativo para: ${failed.join(", ")}`);
        }
      })
      .finally(() => {
        if (mounted) setCompareLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [compareIdentifiers, selectedBond]);

  useEffect(() => {
    return () => {
      if (copyTimeoutRef.current !== null) {
        window.clearTimeout(copyTimeoutRef.current);
      }
    };
  }, []);

  useEffect(() => {
    const tasks = tableRows
      .map((row) => {
        const identifier = rowIdentifier(row);
        if (!identifier) return null;
        return {
          identifier,
          bondType: row.bond_type,
          last: row.last_sale_price ?? null
        };
      })
      .filter((item): item is { identifier: string; bondType: FixedIncomeBondType; last: number | null } => item !== null);

    if (tasks.length === 0) {
      setPriceBandById({});
      setPriceBandLoading(false);
      return;
    }

    let mounted = true;
    setPriceBandLoading(true);
    const nextById: Record<string, PriceBandStats> = {};

    async function runWorker(queue: Array<{ identifier: string; bondType: FixedIncomeBondType; last: number | null }>) {
      while (mounted && queue.length > 0) {
        const current = queue.shift();
        if (!current) return;
        try {
          const history = await getFixedIncomeBondHistory(current.bondType, current.identifier, { from: priceRangeFrom });
          const validPrices = history.rows
            .map((point) => point.last_sale_price)
            .filter((value): value is number => value !== null && value !== undefined && Number.isFinite(value) && value > 0);

          if (validPrices.length === 0) {
            nextById[current.identifier] = { min: null, max: null, last: current.last };
            continue;
          }

          const fallbackLast = validPrices[validPrices.length - 1] ?? null;
          const currentLast =
            current.last !== null && current.last !== undefined && Number.isFinite(current.last) && current.last > 0
              ? current.last
              : fallbackLast;

          nextById[current.identifier] = {
            min: Math.min(...validPrices),
            max: Math.max(...validPrices),
            last: currentLast
          };
        } catch {
          nextById[current.identifier] = { min: null, max: null, last: current.last };
        }
      }
    }

    const queue = [...tasks];
    const workers = Array.from({ length: Math.min(6, queue.length) }, () => runWorker(queue));
    Promise.all(workers)
      .then(() => {
        if (!mounted) return;
        setPriceBandById(nextById);
      })
      .finally(() => {
        if (mounted) setPriceBandLoading(false);
      });

    return () => {
      mounted = false;
    };
  }, [tableRows, priceRangeFrom]);

  const chartSeries = useMemo(() => {
    const selectedId = normalizeIdentifier(selectedBond?.identifier ?? "");
    const rows = bondHistory?.rows ?? [];
    const baseColor = chartMode === "yield" ? "#ff8b1a" : "#2ec4b6";

    const base = [] as Array<{ name: string; x: string[]; y: Array<number | null>; color: string; dash?: "dot" }>;
    if (rows.length > 0) {
      base.push({
        name: detailLabel(bondDetail ?? undefined, selectedId || "Selecionado"),
        x: rows.map((row) => row.trade_date),
        y: applyCarryForward(rows.map((row) => (chartMode === "yield" ? row.last_sale_yield : row.last_sale_price))),
        color: baseColor
      });
    }

    for (let idx = 0; idx < compareIdentifiers.length; idx += 1) {
      const identifier = compareIdentifiers[idx];
      const history = compareHistoryById[identifier];
      if (!history || history.rows.length === 0) continue;
      base.push({
        name: detailLabel(compareDetailById[identifier], identifier),
        x: history.rows.map((row) => row.trade_date),
        y: applyCarryForward(history.rows.map((row) => (chartMode === "yield" ? row.last_sale_yield : row.last_sale_price))),
        color: CHART_COMPARE_COLORS[idx % CHART_COMPARE_COLORS.length]
      });
    }

    if (!maEnabled) return base;
    const safePeriod = Math.max(2, Math.min(252, Math.floor(maPeriod || 21)));
    const withAverage = [...base];
    for (const series of base) {
      withAverage.push({
        name: `${series.name} MA(${safePeriod})`,
        x: series.x,
        y: movingAverage(series.y, safePeriod),
        color: series.color,
        dash: "dot"
      });
    }
    return withAverage;
  }, [bondHistory, bondDetail, chartMode, compareIdentifiers, compareHistoryById, compareDetailById, selectedBond, maEnabled, maPeriod]);

  const selectedIdentifier = selectedBond?.identifier ?? "";
  const layoutStyle = useMemo(() => ({ "--fi-left-size": `${leftSizePct}%` } as CSSProperties), [leftSizePct]);

  function applySearch() {
    setPage(1);
    setSearchQuery(searchDraft.trim());
  }

  function clearFilters() {
    setPage(1);
    setSearchDraft("");
    setSearchQuery("");
    setIssuerInput("");
    setIssuerFilter("");
    setIssuerExact(false);
    setIssuerList([]);
    setMaturityYear("");
    setNotMaturedOnly(true);
    setExcludeEmptyPrice(true);
    setExcludeEmptyYield(true);
    setWatchlistOnly(false);
    setSortField("lastTradeDate");
    setSortOrder("desc");
  }

  function onIssuerCommit(value: string, exact: boolean) {
    const normalized = value.trim();
    if (!normalized) return;
    setPage(1);

    const splitCandidates = normalized
      .split(/[;,|]+/)
      .map((item) => item.trim())
      .filter((item) => item.length > 0);

    if (!exact && splitCandidates.length > 1) {
      setIssuerList((current) => mergeIssuerValues(current, splitCandidates));
      setIssuerFilter("");
      setIssuerExact(false);
      setIssuerInput("");
      return;
    }

    if (exact) {
      setIssuerList((current) => mergeIssuerValues(current, [normalized]));
      setIssuerFilter("");
      setIssuerExact(false);
      setIssuerInput("");
      return;
    }

    setIssuerList([]);
    setIssuerFilter(normalized);
    setIssuerExact(false);
  }

  function removeIssuer(issuer: string) {
    setPage(1);
    setIssuerList((current) => current.filter((item) => item !== issuer));
  }

  function toggleSort(field: string) {
    if (!sortFieldSet.has(field)) return;
    setPage(1);
    if (sortField === field) {
      setSortOrder((current) => (current === "asc" ? "desc" : "asc"));
      return;
    }
    setSortField(field);
    setSortOrder("desc");
  }

  function sortLabel(field: string): string {
    if (sortField !== field) return "";
    return sortOrder === "asc" ? " (asc)" : " (desc)";
  }

  function addCompareIdentifiers(rawValue: string) {
    const selectedId = normalizeIdentifier(selectedBond?.identifier ?? "");
    const tokens = rawValue
      .split(/[;,|]+/)
      .map((item) => normalizeIdentifier(item))
      .filter((item) => item.length > 0 && item !== selectedId);
    if (tokens.length === 0) return;
    setCompareIdentifiers((current) => mergeIdentifiers(current, tokens));
    setCompareDraft("");
    setCompareSuggestOpen(false);
    setCompareActiveIndex(-1);
  }

  function removeCompareIdentifier(identifier: string) {
    setCompareIdentifiers((current) => current.filter((item) => item !== identifier));
    setCompareHistoryById((current) => {
      const next = { ...current };
      delete next[identifier];
      return next;
    });
    setCompareDetailById((current) => {
      const next = { ...current };
      delete next[identifier];
      return next;
    });
  }

  function selectCompareSuggestion(item: FixedIncomeBondSearchItem) {
    const identifier = searchItemIdentifier(item);
    if (!identifier) return;
    addCompareIdentifiers(identifier);
  }

  async function copyCode(text: string) {
    const value = String(text || "").trim();
    if (!value) return;
    try {
      if (navigator?.clipboard?.writeText) {
        await navigator.clipboard.writeText(value);
      } else {
        throw new Error("clipboard_unavailable");
      }
    } catch {
      const area = document.createElement("textarea");
      area.value = value;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.focus();
      area.select();
      document.execCommand("copy");
      document.body.removeChild(area);
    }
    setCopiedCode(value);
    if (copyTimeoutRef.current !== null) {
      window.clearTimeout(copyTimeoutRef.current);
    }
    copyTimeoutRef.current = window.setTimeout(() => setCopiedCode(""), 1200);
  }

  function renderCodeCell(value: string | null | undefined, label: string) {
    const text = String(value || "").trim();
    const copied = copiedCode === text;
    return (
      <div className="fixed-income-code-cell">
        <span>{toText(text)}</span>
        {text && (
          <button
            type="button"
            className={`copy-code-btn${copied ? " copied" : ""}`}
            onClick={(ev) => {
              ev.preventDefault();
              ev.stopPropagation();
              void copyCode(text);
            }}
            title={`Copiar ${label}`}
          >
            {copied ? "OK" : "Copiar"}
          </button>
        )}
      </div>
    );
  }

  function renderPriceBand(row: FixedIncomeBondRow) {
    const identifier = rowIdentifier(row);
    if (!identifier) return <span className="muted-text">-</span>;
    const stats = priceBandById[identifier];
    if (!stats || stats.min === null || stats.max === null || stats.last === null) {
      return <span className="muted-text">-</span>;
    }

    const span = stats.max - stats.min;
    const ratio = span <= 0 ? 0.5 : (stats.last - stats.min) / span;
    const clamped = Math.max(0, Math.min(1, ratio));

    return (
      <div className="fixed-income-price-band" title={`Min ${stats.min.toFixed(2)} | Max ${stats.max.toFixed(2)}`}>
        <span className="fixed-income-price-band-min">{stats.min.toFixed(1)}</span>
        <div className="fixed-income-price-band-track">
          <div className="fixed-income-price-band-fill" style={{ width: `${clamped * 100}%` }} />
          <span className="fixed-income-price-band-marker" style={{ left: `${clamped * 100}%` }} />
        </div>
        <span className="fixed-income-price-band-max">{stats.max.toFixed(1)}</span>
      </div>
    );
  }

  function isWatchlisted(row: FixedIncomeBondRow): boolean {
    const identifier = rowIdentifier(row);
    if (!identifier) return false;
    return currentWatchlistIds.some((item) => item.toLowerCase() === identifier.toLowerCase());
  }

  function toggleWatchlist(row: FixedIncomeBondRow) {
    const identifier = rowIdentifier(row);
    if (!identifier) return;
    setWatchlistByType((current) => {
      const next = { ...current };
      const values = [...(next[bondType] ?? [])];
      const exists = values.some((item) => item.toLowerCase() === identifier.toLowerCase());
      next[bondType] = exists ? values.filter((item) => item.toLowerCase() !== identifier.toLowerCase()) : [...values, identifier];
      return next;
    });
  }

  function startColumnResize(column: GridColumnId, event: ReactMouseEvent<HTMLSpanElement>) {
    event.preventDefault();
    event.stopPropagation();
    const currentWidth = columnWidths[column] ?? DEFAULT_COLUMN_WIDTHS[column];
    columnResizeRef.current = {
      column,
      startX: event.clientX,
      startWidth: currentWidth
    };
    setResizingColumn(column);
  }

  function toggleVisibleColumn(column: GridColumnId) {
    setVisibleColumns((current) => {
      const exists = current.includes(column);
      if (exists && current.length <= 1) return current;
      if (exists) return current.filter((item) => item !== column);
      const order = GRID_COLUMNS.map((item) => item.id);
      return [...current, column].sort((a, b) => order.indexOf(a) - order.indexOf(b));
    });
  }

  function resetGridColumns() {
    setVisibleColumns([...DEFAULT_VISIBLE_COLUMNS]);
    setColumnWidths(defaultColumnWidths());
  }

  function renderWatchlistCell(row: FixedIncomeBondRow) {
    const active = isWatchlisted(row);
    return (
      <button
        type="button"
        className={`watchlist-cell-btn${active ? " active" : ""}`}
        onClick={(event) => {
          event.preventDefault();
          event.stopPropagation();
          toggleWatchlist(row);
        }}
        title={active ? "Remover da watchlist" : "Adicionar na watchlist"}
      >
        {active ? "ON" : "OFF"}
      </button>
    );
  }

  function renderColumnHeader(column: GridColumnId): ReactNode {
    switch (column) {
      case "symbol":
        return renderSortButton("issueSymbolIdentifier", "Symbol");
      case "cusip":
        return renderSortButton("cusip", "CUSIP");
      case "issuer":
        return renderSortButton("issuerName", "Issuer");
      case "ytm":
        return renderSortButton("lastSaleYield", "YTM %");
      case "price":
        return renderSortButton("lastSalePrice", "Price");
      case "coupon":
        return renderSortButton("couponRate", "Coupon %");
      case "maturity":
        return renderSortButton("maturityDate", "Maturity");
      case "lastTrade":
        return renderSortButton("lastTradeDate", "Last Trade");
      case "sp":
        return renderSortButton("standardAndPoorsRating", "S&P");
      case "moodys":
        return renderSortButton("moodysRating", "Moody's");
      case "callable":
        return renderSortButton("isCallable", "Callable");
      case "type":
        return renderSortButton("productSubTypeCode", "Type");
      case "priceBand":
        return `Price ${priceRangeWindow}`;
      case "spread":
        return "Spread";
      case "watchlist":
        return "WL";
      default:
        return GRID_COLUMNS.find((item) => item.id === column)?.label ?? column;
    }
  }

  function renderColumnCell(column: GridColumnId, row: FixedIncomeBondRow): ReactNode {
    const identifier = rowIdentifier(row);
    switch (column) {
      case "watchlist":
        return renderWatchlistCell(row);
      case "symbol":
        return renderCodeCell(row.issue_symbol_identifier, "symbol");
      case "cusip":
        return renderCodeCell(row.cusip, "CUSIP");
      case "issuer":
        return toText(row.issuer_name);
      case "ytm":
        return formatPct(row.last_sale_yield);
      case "spread":
        return formatSpread(identifier ? spreadByIdentifier[identifier] : null);
      case "price":
        return formatPrice(row.last_sale_price);
      case "priceBand":
        return renderPriceBand(row);
      case "coupon":
        return formatPct(row.coupon_rate);
      case "maturity":
        return toText(row.maturity_date);
      case "lastTrade":
        return toText(row.last_trade_date);
      case "sp":
        return toText(row.standard_and_poors_rating);
      case "moodys":
        return toText(row.moodys_rating);
      case "callable":
        return formatFlag(row.is_callable);
      case "type":
        return toText(row.product_sub_type_code ?? row.bond_type);
      default:
        return "-";
    }
  }

  useEffect(() => {
    if (!resizing) return;
    function onMouseMove(ev: MouseEvent) {
      if (!layoutRef.current) return;
      const rect = layoutRef.current.getBoundingClientRect();
      const ratio = ((ev.clientX - rect.left) / rect.width) * 100;
      const clamped = Math.max(40, Math.min(78, ratio));
      setLeftSizePct(clamped);
    }
    function onMouseUp() {
      setResizing(false);
    }
    window.addEventListener("mousemove", onMouseMove);
    window.addEventListener("mouseup", onMouseUp);
    return () => {
      window.removeEventListener("mousemove", onMouseMove);
      window.removeEventListener("mouseup", onMouseUp);
    };
  }, [resizing]);

  useEffect(() => {
    setPage(1);
  }, [bondType]);

  useEffect(() => {
    if (!watchlistOnly) return;
    setPage(1);
  }, [watchlistOnly]);

  useEffect(() => {
    if (sortFieldSet.has(sortField)) return;
    setSortField("lastTradeDate");
    setSortOrder("desc");
  }, [sortField, sortFieldSet]);

  useEffect(() => {
    setActiveRowIdentifier("");
    setSelectedBond(null);
    setBondDetail(null);
    setBondHistory(null);
    setChartFullscreen(false);
  }, [bondType, searchQuery, issuerFilter, issuerList, maturityYear, notMaturedOnly, excludeEmptyPrice, excludeEmptyYield, watchlistOnly]);

  useEffect(() => {
    setIssuerInput("");
  }, [bondType]);

  function renderSortButton(field: string, label: string) {
    const disabled = !sortFieldSet.has(field);
    return (
      <button
        type="button"
        className={`fixed-income-sort-btn${disabled ? " disabled" : ""}`}
        onClick={() => toggleSort(field)}
        disabled={disabled}
      >
        {label}
        {sortLabel(field)}
      </button>
    );
  }

  function renderFullscreenChart() {
    if (!chartFullscreen) return null;
    return (
      <div className="chart-fullscreen-overlay" onClick={() => setChartFullscreen(false)}>
        <div className="chart-fullscreen-card" onClick={(ev) => ev.stopPropagation()}>
          <div className="chart-fullscreen-head">
            <div className="chart-fullscreen-title">Historico comparativo ({chartMode === "yield" ? "Yield" : "Price"})</div>
            <button className="primary-btn" type="button" onClick={() => setChartFullscreen(false)}>
              Fechar
            </button>
          </div>
          <PlotlyLineChart
            series={chartSeries}
            yaxisTitle={chartMode === "yield" ? "Yield (%)" : "Price"}
            height={620}
            connectGaps={false}
          />
        </div>
      </div>
    );
  }

  return (
    <section className="fixed-income-shell">
      <div className="quotes-wei-head">
        <div>
          <h2>Fixed Income</h2>
          <p className="muted-text">Busca de bonds por emissor, simbolo e CUSIP com painel descritivo e grafico.</p>
        </div>
        <div className="quotes-wei-meta">
          <div>{watchlistOnly ? tableRows.length : payload?.total ?? 0} bonds</div>
          <div>Fonte: {payload?.source ?? "-"}</div>
        </div>
      </div>

      <div className="card fixed-income-controls">
        <div className="bonds-chip-row">
          {BOND_TYPE_OPTIONS.map((option) => (
            <button
              key={option.value}
              type="button"
              className={`bonds-chip${bondType === option.value ? " active" : ""}`}
              onClick={() => {
                setBondType(option.value);
                setPage(1);
                setSelectedBond(null);
              }}
            >
              {option.label}
            </button>
          ))}
        </div>

        <div className="fixed-income-filter-grid">
          <label className="form-label">
            <span>Busca rapida</span>
            <input
              className="text-input"
              value={searchDraft}
              onChange={(e) => setSearchDraft(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  applySearch();
                }
              }}
              placeholder="CUSIP, simbolo ou emissor"
            />
          </label>

          <label className="form-label">
            <span>Emissor</span>
            <IssuerAutocomplete
              value={issuerInput}
              bondType={bondType}
              onValueChange={setIssuerInput}
              onCommit={onIssuerCommit}
              placeholder="Digite emissor (use virgula para varios)"
            />
          </label>

          <label className="form-label">
            <span>Linhas</span>
            <select
              className="text-input"
              value={pageSize}
              onChange={(e) => {
                setPage(1);
                setPageSize(Number(e.target.value));
              }}
            >
              {[25, 50, 100].map((size) => (
                <option key={`size-${size}`} value={size}>
                  {size}
                </option>
              ))}
            </select>
          </label>

          <label className="form-label">
            <span>Maturity (ano)</span>
            <input
              className="text-input"
              inputMode="numeric"
              pattern="[0-9]*"
              maxLength={4}
              placeholder="2029"
              value={maturityYear}
              onChange={(e) => {
                const next = e.target.value.replace(/\D+/g, "").slice(0, 4);
                setPage(1);
                setMaturityYear(next);
              }}
            />
          </label>

          <label className="form-label">
            <span>Range barra</span>
            <select className="text-input" value={priceRangeWindow} onChange={(e) => setPriceRangeWindow(e.target.value as PriceRangeWindow)}>
              <option value="1W">1W</option>
              <option value="1M">1M</option>
              <option value="1Y">1Y</option>
            </select>
          </label>

          <div className="form-label">
            <span>Filtros extras</span>
            <label className="checkbox-label">
              <input type="checkbox" checked={notMaturedOnly} onChange={(e) => setNotMaturedOnly(e.target.checked)} />
              Nao vencidos
            </label>
            <label className="checkbox-label">
              <input type="checkbox" checked={excludeEmptyPrice} onChange={(e) => setExcludeEmptyPrice(e.target.checked)} />
              Remover sem Price
            </label>
            <label className="checkbox-label">
              <input type="checkbox" checked={excludeEmptyYield} onChange={(e) => setExcludeEmptyYield(e.target.checked)} />
              Remover sem YTM
            </label>
            <label className="checkbox-label">
              <input type="checkbox" checked={watchlistOnly} onChange={(e) => setWatchlistOnly(e.target.checked)} />
              Somente watchlist
            </label>
          </div>

          <div className="form-actions fixed-income-actions">
            <button type="button" className="primary-btn" onClick={applySearch}>
              Pesquisar
            </button>
            <button type="button" className="primary-btn" onClick={clearFilters}>
              Limpar
            </button>
            <div className="fixed-income-column-picker" ref={columnMenuRef}>
              <button type="button" className="chart-action-btn" onClick={() => setColumnMenuOpen((current) => !current)}>
                + Colunas
              </button>
              {columnMenuOpen && (
                <div className="fixed-income-column-menu">
                  <div className="fixed-income-column-head">
                    <span>Colunas visiveis</span>
                    <button type="button" className="ghost-btn" onClick={resetGridColumns}>
                      Resetar
                    </button>
                  </div>
                  {GRID_COLUMNS.map((column) => (
                    <label key={`col-opt-${column.id}`} className="checkbox-label fixed-income-column-option">
                      <input
                        type="checkbox"
                        checked={visibleColumns.includes(column.id)}
                        onChange={() => toggleVisibleColumn(column.id)}
                      />
                      {column.label}
                    </label>
                  ))}
                </div>
              )}
            </div>
          </div>
        </div>

        <div className="chip-row">
          {searchQuery && <span className="asset-chip">Busca: {searchQuery}</span>}
          {maturityYear && <span className="asset-chip">Maturity: {maturityYear}</span>}
          <span className="asset-chip">Range: {priceRangeWindow}</span>
          <span className="asset-chip">Watchlist: {currentWatchlistIds.length}</span>
          {priceBandLoading && <span className="asset-chip">Atualizando barras...</span>}
          {watchlistLoading && <span className="asset-chip">Atualizando watchlist...</span>}
          {treasuryLoading && <span className="asset-chip">Atualizando curva Treasury...</span>}
          {issuerFilter && (
            <button
              type="button"
              className="asset-chip active"
              onClick={() => {
                setPage(1);
                setIssuerFilter("");
                setIssuerExact(false);
              }}
            >
              Emissor: {issuerFilter} x
            </button>
          )}
          {issuerList.map((issuer) => (
            <button key={`issuer-chip-${issuer}`} type="button" className="asset-chip active" onClick={() => removeIssuer(issuer)}>
              {issuer} x
            </button>
          ))}
        </div>
      </div>

      {loading && <p>Carregando bonds...</p>}
      {error && <p className="error-text">{error}</p>}
      {treasuryError && <p className="error-text">Curva Treasury indisponivel: {treasuryError}</p>}

      <div className={`fixed-income-layout${resizing ? " resizing" : ""}`} ref={layoutRef} style={layoutStyle}>
        <div className="card fixed-income-grid-card">
          <div className="table-wrap fixed-income-table-wrap">
            <table className="data-table fixed-income-table">
              <thead>
                <tr>
                  {visibleColumns.map((column) => {
                    const width = columnWidths[column] ?? DEFAULT_COLUMN_WIDTHS[column];
                    return (
                      <th key={`fi-head-${column}`} style={{ width, minWidth: width }}>
                        <div className="fixed-income-head-cell">
                          {renderColumnHeader(column)}
                          <span
                            className={`fixed-income-col-resizer${resizingColumn === column ? " active" : ""}`}
                            onClick={(event) => {
                              event.preventDefault();
                              event.stopPropagation();
                            }}
                            onMouseDown={(event) => startColumnResize(column, event)}
                          />
                        </div>
                      </th>
                    );
                  })}
                </tr>
              </thead>
              <tbody>
                {tableRows.length === 0 ? (
                  <tr className="quotes-empty-row">
                    <td colSpan={visibleColumns.length}>Sem bonds para os filtros atuais.</td>
                  </tr>
                ) : (
                  tableRows.map((row, idx) => {
                    const identifier = rowIdentifier(row);
                    const selected =
                      identifier && ((selectedIdentifier && identifier === selectedIdentifier) || identifier === activeRowIdentifier);
                    return (
                      <tr
                        key={`${identifier || "row"}-${idx}`}
                        className={`quotes-row fixed-income-row${selected ? " fixed-income-row-selected" : ""}`}
                        onClick={() => {
                          if (!identifier) return;
                          setActiveRowIdentifier(identifier);
                        }}
                        onDoubleClick={() => {
                          if (!identifier) return;
                          setActiveRowIdentifier(identifier);
                          setSelectedBond({ bondType: row.bond_type, identifier });
                        }}
                      >
                        {visibleColumns.map((column) => {
                          const width = columnWidths[column] ?? DEFAULT_COLUMN_WIDTHS[column];
                          return (
                            <td key={`fi-cell-${column}-${identifier || idx}`} style={{ width, minWidth: width }}>
                              {renderColumnCell(column, row)}
                            </td>
                          );
                        })}
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>

          <div className="fixed-income-pagination">
            {watchlistOnly ? (
              <span className="muted-text">Modo watchlist | {tableRows.length} ativos</span>
            ) : (
              <>
                <button type="button" className="primary-btn" onClick={() => setPage((prev) => Math.max(1, prev - 1))} disabled={page <= 1}>
                  Anterior
                </button>
                <span className="muted-text">Pagina {page} | Total {payload?.total ?? 0}</span>
                <button type="button" className="primary-btn" onClick={() => setPage((prev) => prev + 1)} disabled={!payload?.has_next}>
                  Proxima
                </button>
              </>
            )}
          </div>
        </div>

        <div
          className="fixed-income-splitter"
          role="separator"
          aria-label="Redimensionar painel"
          aria-orientation="vertical"
          onMouseDown={(ev) => {
            ev.preventDefault();
            setResizing(true);
          }}
        />

        <aside className="card fixed-income-detail-card">
          {!selectedBond && <p className="muted-text">DÃª dois cliques em um bond da grade para abrir o descritivo.</p>}

          {selectedBond && (
            <>
              {detailLoading && <p>Carregando descritivo...</p>}
              {detailError && <p className="error-text">{detailError}</p>}

              {bondDetail?.bond && (
                <div className="fixed-income-detail-body">
                  <div className="card-title-row">
                    <div className="card-title">
                      {toText(bondDetail.bond.issue_symbol_identifier)} | {toText(bondDetail.bond.cusip)}
                    </div>
                  </div>
                  <div className="muted-text">{toText(bondDetail.bond.issuer_name)}</div>
                  <div className="fixed-income-detail-grid">
                    <div>
                      <b>Maturity</b>
                      <span>{toText(bondDetail.bond.maturity_date)}</span>
                    </div>
                    <div>
                      <b>Coupon</b>
                      <span>{formatPct(bondDetail.bond.coupon_rate)}</span>
                    </div>
                    <div>
                      <b>Yield</b>
                      <span>{formatPct(bondDetail.bond.last_sale_yield)}</span>
                    </div>
                    <div>
                      <b>Spread</b>
                      <span>
                        {formatSpread(
                          spreadBpsFromCurve(
                            bondDetail.bond.last_sale_yield,
                            bondDetail.bond.maturity_date,
                            bondDetail.bond.last_trade_date ? parseDateText(bondDetail.bond.last_trade_date) ?? new Date() : new Date(),
                            treasuryCurveCurrent
                          )
                        )}
                      </span>
                    </div>
                    <div>
                      <b>Price</b>
                      <span>{formatPrice(bondDetail.bond.last_sale_price)}</span>
                    </div>
                    <div>
                      <b>Callable</b>
                      <span>{formatFlag(bondDetail.bond.is_callable)}</span>
                    </div>
                    <div>
                      <b>Next Call Date</b>
                      <span>{toText(bondDetail.bond.next_call_date)}</span>
                    </div>
                    <div>
                      <b>Last trade</b>
                      <span>{toText(bondDetail.bond.last_trade_date)}</span>
                    </div>
                    <div>
                      <b>S&P</b>
                      <span>{toText(bondDetail.bond.standard_and_poors_rating)}</span>
                    </div>
                    <div>
                      <b>Moody's</b>
                      <span>{toText(bondDetail.bond.moodys_rating)}</span>
                    </div>
                  </div>
                </div>
              )}

              <div className="card fixed-income-chart-card">
                <div className="card-title-row">
                  <div className="card-title">Historico</div>
                  <div className="chip-row">
                    <button
                      type="button"
                      className={`asset-chip${chartMode === "yield" ? " active" : ""}`}
                      onClick={() => setChartMode("yield")}
                    >
                      Yield
                    </button>
                    <button
                      type="button"
                      className={`asset-chip${chartMode === "price" ? " active" : ""}`}
                      onClick={() => setChartMode("price")}
                    >
                      Price
                    </button>
                    <button type="button" className="chart-action-btn" onClick={() => setChartFullscreen(true)}>
                      Tela cheia
                    </button>
                  </div>
                </div>

                <div className="fixed-income-chart-controls">
                  <label className="form-label">
                    <span>Media movel</span>
                    <div className="fixed-income-ma-row">
                      <label className="checkbox-label">
                        <input type="checkbox" checked={maEnabled} onChange={(e) => setMaEnabled(e.target.checked)} />
                        Ativar
                      </label>
                      <input
                        className="text-input"
                        type="number"
                        min={2}
                        max={252}
                        value={maPeriod}
                        disabled={!maEnabled}
                        onChange={(e) => {
                          const parsed = Number(e.target.value);
                          if (!Number.isFinite(parsed)) return;
                          setMaPeriod(Math.max(2, Math.min(252, Math.floor(parsed))));
                        }}
                      />
                    </div>
                  </label>

                  <label className="form-label">
                    <span>Comparar com outros bonds</span>
                    <div className="fixed-income-compare-wrap" ref={compareWrapRef}>
                      <input
                        className="text-input"
                        value={compareDraft}
                        onChange={(e) => {
                          setCompareDraft(e.target.value);
                          setCompareSuggestOpen(true);
                        }}
                        onFocus={() => setCompareSuggestOpen(true)}
                        onKeyDown={(e) => {
                          if (e.key === "ArrowDown") {
                            if (compareSuggestions.length === 0) return;
                            e.preventDefault();
                            setCompareSuggestOpen(true);
                            setCompareActiveIndex((prev) => (prev + 1 >= compareSuggestions.length ? 0 : prev + 1));
                            return;
                          }
                          if (e.key === "ArrowUp") {
                            if (compareSuggestions.length === 0) return;
                            e.preventDefault();
                            setCompareSuggestOpen(true);
                            setCompareActiveIndex((prev) => (prev <= 0 ? compareSuggestions.length - 1 : prev - 1));
                            return;
                          }
                          if (e.key === "Escape") {
                            setCompareSuggestOpen(false);
                            setCompareActiveIndex(-1);
                            return;
                          }
                          if (e.key === "Enter") {
                            e.preventDefault();
                            if (compareActiveIndex >= 0 && compareActiveIndex < compareSuggestions.length) {
                              selectCompareSuggestion(compareSuggestions[compareActiveIndex]);
                              return;
                            }
                            addCompareIdentifiers(compareDraft);
                          }
                        }}
                        placeholder="CUSIP ou simbolo (use virgula para varios)"
                      />

                      {compareSuggestOpen && (
                        <div className="fixed-income-compare-menu">
                          {compareSuggestLoading && <div className="fixed-income-compare-item muted-text">Buscando bonds...</div>}
                          {!compareSuggestLoading && compareDraft.trim().length >= 2 && compareSuggestions.length === 0 && (
                            <div className="fixed-income-compare-item muted-text">Sem sugestoes.</div>
                          )}
                          {!compareSuggestLoading &&
                            compareSuggestions.map((item, idx) => {
                              const identifier = searchItemIdentifier(item);
                              return (
                                <button
                                  key={`${identifier}-${item.bond_type ?? ""}`}
                                  type="button"
                                  className={`fixed-income-compare-item${compareActiveIndex === idx ? " active" : ""}`}
                                  onMouseDown={(ev) => ev.preventDefault()}
                                  onMouseEnter={() => setCompareActiveIndex(idx)}
                                  onClick={() => selectCompareSuggestion(item)}
                                >
                                  <span>{searchItemLabel(item)}</span>
                                </button>
                              );
                            })}
                        </div>
                      )}
                    </div>
                  </label>
                </div>

                <div className="chip-row">
                  {compareIdentifiers.map((identifier) => (
                    <button
                      key={`cmp-${identifier}`}
                      type="button"
                      className="asset-chip active"
                      onClick={() => removeCompareIdentifier(identifier)}
                    >
                      {detailLabel(compareDetailById[identifier], identifier)} x
                    </button>
                  ))}
                </div>

                {historyLoading && <p>Carregando serie historica...</p>}
                {historyError && <p className="error-text">{historyError}</p>}
                {compareLoading && <p>Carregando comparativos...</p>}
                {compareError && <p className="error-text">{compareError}</p>}
                {!historyLoading && !historyError && !compareLoading && chartSeries.length === 0 && <p className="muted-text">Sem dados historicos.</p>}
                {!historyLoading && chartSeries.length > 0 && (
                  <PlotlyLineChart
                    series={chartSeries}
                    yaxisTitle={chartMode === "yield" ? "Yield (%)" : "Price"}
                    height={320}
                    connectGaps={false}
                  />
                )}
              </div>
            </>
          )}
        </aside>
      </div>
      {renderFullscreenChart()}
    </section>
  );
}

