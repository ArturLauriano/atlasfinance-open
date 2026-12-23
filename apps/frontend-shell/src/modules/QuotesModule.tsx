import { Fragment, useEffect, useMemo, useRef, useState } from "react";

import {
  getBondCurves,
  getBondYieldTable,
  getCommodities,
  getMarketMoverSets,
  getMarketMovers,
  getQuotes
} from "../api/services";
import { PlotlyBondCurveChart, type BondCurveTrace } from "../components/PlotlyBondCurveChart";
import type {
  BondCurvesResponse,
  BondYieldTableResponse,
  BondYieldTableRow,
  CommodityRow,
  CommoditiesResponse,
  MarketMoverRow,
  MarketMoversResponse,
  MarketMoverSetOption,
  QuoteRow,
  QuotesResponse
} from "../types/contracts";

const QUOTES_TABS = [
  { id: "wei", label: "WEI" },
  { id: "commodities", label: "Commodities" },
  { id: "movers", label: "Market Movers" },
  { id: "bonds", label: "Bonds" }
] as const;

const QUOTES_REFRESH_MS = 3000;
const QUOTES_FLASH_MS = 850;

type QuotesTabId = (typeof QUOTES_TABS)[number]["id"];
type Trend = "up" | "down" | "flat";
type BondSnapshot = "latest" | "one_week" | "one_month";
type BondMode = "curve" | "spread";

const WEI_REGIONS = [
  { key: "global", label: "Global" },
  { key: "americas", label: "Americas" },
  { key: "europeandafrica", label: "Europe & Africa (EMEA)" },
  { key: "asiapacific", label: "Asia-Pacific" }
];

const BOND_REGION_OPTIONS = [
  { code: "US", label: "United States" },
  { code: "UK", label: "United Kingdom" },
  { code: "JP", label: "Japan" },
  { code: "EUR", label: "Eurozone" }
];

const BOND_SNAPSHOT_OPTIONS: Array<{
  id: BondSnapshot;
  label: string;
  dash: NonNullable<BondCurveTrace["dash"]>;
}> = [
  { id: "latest", label: "Latest", dash: "solid" },
  { id: "one_week", label: "1W", dash: "dot" },
  { id: "one_month", label: "1M", dash: "dash" }
];

const BOND_TRACE_COLORS = ["#ff8b1a", "#4cc9f0", "#2ec4b6", "#f45d48", "#ffd166", "#90be6d"];

interface RegionDataMap {
  [regionKey: string]: QuotesResponse;
}

function toFloat(value: string | null | undefined): number | null {
  const text = String(value ?? "").trim();
  if (!text) return null;
  const compact = text.replace(/,/g, "").replace(/[^0-9+\-.]/g, "");
  if (!compact || compact === "+" || compact === "-" || compact === "." || compact === "+." || compact === "-.") {
    return null;
  }
  const parsed = Number(compact);
  return Number.isFinite(parsed) ? parsed : null;
}

function formatOrDash(value: string | null | undefined): string {
  const text = String(value ?? "").trim();
  return text || "-";
}

function signatureFromParts(parts: Array<string | number | null | undefined>): string {
  return parts.map((part) => String(part ?? "")).join("|");
}

function weiRowKey(regionKey: string, row: QuoteRow): string {
  return `${regionKey}-${row.index}-${row.symbol ?? ""}`;
}

function weiRowSignature(row: QuoteRow): string {
  return signatureFromParts([row.last, row.change, row.change_pct, row.low_52w, row.high_52w, row.session]);
}

function commodityRowKey(sectionId: string, row: CommodityRow): string {
  return `${sectionId}-${row.commodity}`;
}

function commodityRowSignature(row: CommodityRow): string {
  return signatureFromParts([
    row.last,
    row.change,
    row.change_pct,
    row.low_52w,
    row.high_52w,
    row.position_52w_pct,
    row.as_of
  ]);
}

function moverRowKey(rankingType: string, row: MarketMoverRow): string {
  return `${rankingType}-${row.symbol ?? row.name ?? ""}`;
}

function moverRowSignature(row: MarketMoverRow): string {
  return signatureFromParts([row.last, row.change, row.change_pct, row.volume]);
}

function bondRowKey(row: BondYieldTableRow): string {
  return `bond-${row.maturity}`;
}

function bondRowSignature(row: BondYieldTableRow): string {
  return signatureFromParts([row.current, row.today_change, row.one_week_ago, row.one_month_ago]);
}

function trendFromValues(change?: string | null, changePct?: string | null): Trend {
  const ref = String(changePct ?? "").trim() || String(change ?? "").trim();
  if (ref.startsWith("+")) return "up";
  if (ref.startsWith("-")) return "down";
  return "flat";
}

function rangePosition(last?: string | null, low52w?: string | null, high52w?: string | null): number | null {
  const lastNum = toFloat(last);
  const lowNum = toFloat(low52w);
  const highNum = toFloat(high52w);
  if (lastNum === null || lowNum === null || highNum === null || highNum <= lowNum) return null;
  const pct = ((lastNum - lowNum) / (highNum - lowNum)) * 100;
  return Math.max(0, Math.min(100, pct));
}

function rowClassByTrend(trend: Trend): string {
  if (trend === "up") return "quotes-row-up";
  if (trend === "down") return "quotes-row-down";
  return "quotes-row-flat";
}

function trendFromCommodity(row: CommodityRow): Trend {
  if (row.direction === "pos") return "up";
  if (row.direction === "neg") return "down";
  return trendFromValues(row.change, row.change_pct);
}

function maturityRank(value: string): number {
  const normalized = String(value || "").toUpperCase().replace(/\s+/g, "");
  const hardcoded: Record<string, number> = {
    "1M": 1,
    "3M": 3,
    "6M": 6,
    "1Y": 12,
    "2Y": 24,
    "3Y": 36,
    "5Y": 60,
    "7Y": 84,
    "10Y": 120,
    "15Y": 180,
    "20Y": 240,
    "30Y": 360
  };
  if (hardcoded[normalized] !== undefined) return hardcoded[normalized];
  const match = normalized.match(/^([0-9]+)([MY])$/);
  if (!match) return 9999;
  const amount = Number(match[1]);
  const unit = match[2];
  if (!Number.isFinite(amount)) return 9999;
  return unit === "Y" ? amount * 12 : amount;
}

function extractSeriesBySnapshot(
  snapshot: BondSnapshot,
  region: BondCurvesResponse["regions"][number]
): Array<number | null> {
  if (snapshot === "one_week") return region.one_week;
  if (snapshot === "one_month") return region.one_month;
  return region.latest;
}

function snapshotLabel(snapshot: BondSnapshot): string {
  return BOND_SNAPSHOT_OPTIONS.find((option) => option.id === snapshot)?.label ?? snapshot;
}

function snapshotDash(snapshot: BondSnapshot): NonNullable<BondCurveTrace["dash"]> {
  return BOND_SNAPSHOT_OPTIONS.find((option) => option.id === snapshot)?.dash ?? "solid";
}

function interpolateSeries(values: Array<number | null>): Array<number | null> {
  const result = [...values];
  const knownPoints: Array<{ index: number; value: number }> = [];

  result.forEach((value, index) => {
    if (typeof value === "number" && Number.isFinite(value)) {
      knownPoints.push({ index, value });
    }
  });

  if (knownPoints.length === 0) return result;

  const first = knownPoints[0];
  for (let index = 0; index < first.index; index += 1) {
    result[index] = first.value;
  }

  const last = knownPoints[knownPoints.length - 1];
  for (let index = last.index + 1; index < result.length; index += 1) {
    result[index] = last.value;
  }

  for (let pointIndex = 0; pointIndex < knownPoints.length - 1; pointIndex += 1) {
    const left = knownPoints[pointIndex];
    const right = knownPoints[pointIndex + 1];
    const gap = right.index - left.index;
    if (gap <= 1) continue;

    for (let step = 1; step < gap; step += 1) {
      const ratio = step / gap;
      result[left.index + step] = left.value + (right.value - left.value) * ratio;
    }
  }

  return result;
}

function buildAlignedValues(
  categories: string[],
  rawCategories: string[],
  rawValues: Array<number | null>
): Array<number | null> {
  const map = new Map<string, number | null>();
  rawCategories.forEach((category, idx) => {
    map.set(category, rawValues[idx] ?? null);
  });
  return categories.map((category) => map.get(category) ?? null);
}

function buildAlignedInterpolatedValues(
  categories: string[],
  rawCategories: string[],
  rawValues: Array<number | null>
): Array<number | null> {
  return interpolateSeries(buildAlignedValues(categories, rawCategories, rawValues));
}

function computeWeiChanges(next: RegionDataMap, prev: Map<string, string>) {
  const signatures = new Map<string, string>();
  const changed = new Set<string>();
  for (const [regionKey, payload] of Object.entries(next)) {
    for (const row of payload.rows ?? []) {
      const key = weiRowKey(regionKey, row);
      const signature = weiRowSignature(row);
      signatures.set(key, signature);
      const prevSignature = prev.get(key);
      if (prevSignature !== undefined && prevSignature !== signature) {
        changed.add(key);
      }
    }
  }
  return { signatures, changed };
}

function computeCommodityChanges(next: CommoditiesResponse | null, prev: Map<string, string>) {
  const signatures = new Map<string, string>();
  const changed = new Set<string>();
  for (const section of next?.sections ?? []) {
    for (const row of section.rows ?? []) {
      const key = commodityRowKey(section.id, row);
      const signature = commodityRowSignature(row);
      signatures.set(key, signature);
      const prevSignature = prev.get(key);
      if (prevSignature !== undefined && prevSignature !== signature) {
        changed.add(key);
      }
    }
  }
  return { signatures, changed };
}

function computeMoverChanges(next: MarketMoversResponse | null, prev: Map<string, string>) {
  const signatures = new Map<string, string>();
  const changed = new Set<string>();
  for (const table of next?.tables ?? []) {
    for (const row of table.rows ?? []) {
      const key = moverRowKey(table.ranking_type, row);
      const signature = moverRowSignature(row);
      signatures.set(key, signature);
      const prevSignature = prev.get(key);
      if (prevSignature !== undefined && prevSignature !== signature) {
        changed.add(key);
      }
    }
  }
  return { signatures, changed };
}

function computeBondChanges(next: BondYieldTableResponse | null, prev: Map<string, string>) {
  const signatures = new Map<string, string>();
  const changed = new Set<string>();
  for (const row of next?.rows ?? []) {
    const key = bondRowKey(row);
    const signature = bondRowSignature(row);
    signatures.set(key, signature);
    const prevSignature = prev.get(key);
    if (prevSignature !== undefined && prevSignature !== signature) {
      changed.add(key);
    }
  }
  return { signatures, changed };
}

export function QuotesModule() {
  const [activeTab, setActiveTab] = useState<QuotesTabId>("wei");

  const [weiDataByRegion, setWeiDataByRegion] = useState<RegionDataMap>({});
  const [weiLoading, setWeiLoading] = useState(false);
  const [weiError, setWeiError] = useState("");

  const [commoditiesData, setCommoditiesData] = useState<CommoditiesResponse | null>(null);
  const [commoditiesLoading, setCommoditiesLoading] = useState(false);
  const [commoditiesError, setCommoditiesError] = useState("");

  const [moverSetOptions, setMoverSetOptions] = useState<MarketMoverSetOption[]>([]);
  const [selectedRankingSet, setSelectedRankingSet] = useState("SP500");
  const [moversData, setMoversData] = useState<MarketMoversResponse | null>(null);
  const [moversLoading, setMoversLoading] = useState(false);
  const [moversError, setMoversError] = useState("");

  const [bondCurves, setBondCurves] = useState<BondCurvesResponse | null>(null);
  const [bondTable, setBondTable] = useState<BondYieldTableResponse | null>(null);
  const [bondRegionsSelected, setBondRegionsSelected] = useState<string[]>(["US"]);
  const [bondBaseRegion, setBondBaseRegion] = useState("US");
  const [bondSnapshotsSelected, setBondSnapshotsSelected] = useState<BondSnapshot[]>(["latest"]);
  const [bondMode, setBondMode] = useState<BondMode>("curve");
  const [bondTableRegion, setBondTableRegion] = useState("US");
  const [bondCurvesLoading, setBondCurvesLoading] = useState(false);
  const [bondTableLoading, setBondTableLoading] = useState(false);
  const [bondCurvesError, setBondCurvesError] = useState("");
  const [bondTableError, setBondTableError] = useState("");

  const [weiFlashKeys, setWeiFlashKeys] = useState<Set<string>>(new Set());
  const [commoditiesFlashKeys, setCommoditiesFlashKeys] = useState<Set<string>>(new Set());
  const [moversFlashKeys, setMoversFlashKeys] = useState<Set<string>>(new Set());
  const [bondFlashKeys, setBondFlashKeys] = useState<Set<string>>(new Set());

  const weiPrevSignaturesRef = useRef<Map<string, string>>(new Map());
  const commoditiesPrevSignaturesRef = useRef<Map<string, string>>(new Map());
  const moversPrevSignaturesRef = useRef<Map<string, string>>(new Map());
  const bondPrevSignaturesRef = useRef<Map<string, string>>(new Map());

  const weiFlashTimerRef = useRef<number | null>(null);
  const commoditiesFlashTimerRef = useRef<number | null>(null);
  const moversFlashTimerRef = useRef<number | null>(null);
  const bondFlashTimerRef = useRef<number | null>(null);

  const weiHasDataRef = useRef(false);
  const commoditiesHasDataRef = useRef(false);
  const moversHasDataRef = useRef(false);
  const bondCurvesHasDataRef = useRef(false);
  const bondTableHasDataRef = useRef(false);

  const weiPollingRef = useRef(false);
  const commoditiesPollingRef = useRef(false);
  const moversPollingRef = useRef(false);
  const bondCurvesPollingRef = useRef(false);
  const bondTablePollingRef = useRef(false);

  function triggerFlash(
    keys: Set<string>,
    setKeys: (value: Set<string>) => void,
    timerRef: { current: number | null }
  ) {
    if (keys.size === 0) return;
    if (timerRef.current) {
      window.clearTimeout(timerRef.current);
    }
    setKeys(new Set(keys));
    timerRef.current = window.setTimeout(() => {
      setKeys(new Set());
      timerRef.current = null;
    }, QUOTES_FLASH_MS);
  }

  useEffect(() => {
    return () => {
      const timers = [weiFlashTimerRef, commoditiesFlashTimerRef, moversFlashTimerRef, bondFlashTimerRef];
      timers.forEach((ref) => {
        if (ref.current) {
          window.clearTimeout(ref.current);
        }
      });
    };
  }, []);

  useEffect(() => {
    if (activeTab !== "wei") return;
    let mounted = true;

    const refreshWei = async (silent = false) => {
      if (weiPollingRef.current) return;
      weiPollingRef.current = true;
      if (!silent && !weiHasDataRef.current) {
        setWeiLoading(true);
      }
      if (!silent) {
        setWeiError("");
      }
      try {
        const results = await Promise.allSettled(WEI_REGIONS.map((region) => getQuotes(region.key)));
        if (!mounted) return;
        const next: RegionDataMap = {};
        const failed: string[] = [];
        results.forEach((result, idx) => {
          if (result.status === "fulfilled") {
            next[WEI_REGIONS[idx].key] = result.value;
          } else {
            failed.push(WEI_REGIONS[idx].label);
          }
        });
        setWeiDataByRegion(next);
        const canFlash = weiPrevSignaturesRef.current.size > 0;
        const { signatures, changed } = computeWeiChanges(next, weiPrevSignaturesRef.current);
        weiPrevSignaturesRef.current = signatures;
        if (canFlash) {
          triggerFlash(changed, setWeiFlashKeys, weiFlashTimerRef);
        }
        if (failed.length === WEI_REGIONS.length) {
          setWeiError("Falha ao carregar WEI.");
        } else if (failed.length > 0) {
          setWeiError(`Falha parcial em: ${failed.join(", ")}`);
        } else {
          setWeiError("");
        }
        weiHasDataRef.current = Object.keys(next).length > 0;
      } catch (err) {
        if (mounted) setWeiError(String(err));
      } finally {
        weiPollingRef.current = false;
        if (mounted) setWeiLoading(false);
      }
    };

    void refreshWei();
    const interval = window.setInterval(() => {
      void refreshWei(true);
    }, QUOTES_REFRESH_MS);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [activeTab]);

  useEffect(() => {
    let mounted = true;
    getMarketMoverSets()
      .then((rows) => {
        if (!mounted) return;
        setMoverSetOptions(rows);
        if (rows.length === 0) return;
        setSelectedRankingSet((prev) => (rows.some((row) => row.value === prev) ? prev : rows[0].value));
      })
      .catch(() => {
        if (!mounted) return;
        setMoverSetOptions([{ value: "SP500", label: "United States" }]);
      });
    return () => {
      mounted = false;
    };
  }, []);

  useEffect(() => {
    if (activeTab !== "commodities") return;
    let mounted = true;

    const refreshCommodities = async (silent = false) => {
      if (commoditiesPollingRef.current) return;
      commoditiesPollingRef.current = true;
      if (!silent && !commoditiesHasDataRef.current) {
        setCommoditiesLoading(true);
      }
      if (!silent) {
        setCommoditiesError("");
      }
      try {
        const payload = await getCommodities();
        if (!mounted) return;
        setCommoditiesData(payload);
        const canFlash = commoditiesPrevSignaturesRef.current.size > 0;
        const { signatures, changed } = computeCommodityChanges(payload, commoditiesPrevSignaturesRef.current);
        commoditiesPrevSignaturesRef.current = signatures;
        if (canFlash) {
          triggerFlash(changed, setCommoditiesFlashKeys, commoditiesFlashTimerRef);
        }
        setCommoditiesError("");
        commoditiesHasDataRef.current = true;
      } catch (err) {
        if (mounted) setCommoditiesError(String(err));
      } finally {
        commoditiesPollingRef.current = false;
        if (mounted) setCommoditiesLoading(false);
      }
    };

    void refreshCommodities();
    const interval = window.setInterval(() => {
      void refreshCommodities(true);
    }, QUOTES_REFRESH_MS);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [activeTab]);

  useEffect(() => {
    if (activeTab !== "movers" || !selectedRankingSet) return;
    let mounted = true;

    const refreshMovers = async (silent = false) => {
      if (moversPollingRef.current) return;
      moversPollingRef.current = true;
      if (!silent && !moversHasDataRef.current) {
        setMoversLoading(true);
      }
      if (!silent) {
        setMoversError("");
      }
      try {
        const payload = await getMarketMovers(selectedRankingSet);
        if (!mounted) return;
        setMoversData(payload);
        const canFlash = moversPrevSignaturesRef.current.size > 0;
        const { signatures, changed } = computeMoverChanges(payload, moversPrevSignaturesRef.current);
        moversPrevSignaturesRef.current = signatures;
        if (canFlash) {
          triggerFlash(changed, setMoversFlashKeys, moversFlashTimerRef);
        }
        setMoversError("");
        moversHasDataRef.current = true;
      } catch (err) {
        if (mounted) setMoversError(String(err));
      } finally {
        moversPollingRef.current = false;
        if (mounted) setMoversLoading(false);
      }
    };

    void refreshMovers();
    const interval = window.setInterval(() => {
      void refreshMovers(true);
    }, QUOTES_REFRESH_MS);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [activeTab, selectedRankingSet]);

  useEffect(() => {
    if (activeTab !== "bonds") return;
    let mounted = true;

    const refreshBondCurves = async (silent = false) => {
      if (bondCurvesPollingRef.current) return;
      bondCurvesPollingRef.current = true;
      if (!silent && !bondCurvesHasDataRef.current) {
        setBondCurvesLoading(true);
      }
      if (!silent) {
        setBondCurvesError("");
      }
      try {
        const payload = await getBondCurves(bondRegionsSelected);
        if (!mounted) return;
        setBondCurves(payload);
        setBondCurvesError("");
        bondCurvesHasDataRef.current = true;
      } catch (err) {
        if (mounted) setBondCurvesError(String(err));
      } finally {
        bondCurvesPollingRef.current = false;
        if (mounted) setBondCurvesLoading(false);
      }
    };

    void refreshBondCurves();
    const interval = window.setInterval(() => {
      void refreshBondCurves(true);
    }, QUOTES_REFRESH_MS);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [activeTab, bondRegionsSelected]);

  useEffect(() => {
    if (activeTab !== "bonds") return;
    let mounted = true;

    const refreshBondTable = async (silent = false) => {
      if (bondTablePollingRef.current) return;
      bondTablePollingRef.current = true;
      if (!silent && !bondTableHasDataRef.current) {
        setBondTableLoading(true);
      }
      if (!silent) {
        setBondTableError("");
      }
      try {
        const payload = await getBondYieldTable(bondTableRegion);
        if (!mounted) return;
        setBondTable(payload);
        const canFlash = bondPrevSignaturesRef.current.size > 0;
        const { signatures, changed } = computeBondChanges(payload, bondPrevSignaturesRef.current);
        bondPrevSignaturesRef.current = signatures;
        if (canFlash) {
          triggerFlash(changed, setBondFlashKeys, bondFlashTimerRef);
        }
        setBondTableError("");
        bondTableHasDataRef.current = true;
      } catch (err) {
        if (mounted) setBondTableError(String(err));
      } finally {
        bondTablePollingRef.current = false;
        if (mounted) setBondTableLoading(false);
      }
    };

    void refreshBondTable();
    const interval = window.setInterval(() => {
      void refreshBondTable(true);
    }, QUOTES_REFRESH_MS);
    return () => {
      mounted = false;
      window.clearInterval(interval);
    };
  }, [activeTab, bondTableRegion]);

  useEffect(() => {
    if (!bondRegionsSelected.includes(bondBaseRegion)) {
      setBondBaseRegion(bondRegionsSelected[0] ?? "US");
    }
    if (!bondRegionsSelected.includes(bondTableRegion)) {
      setBondTableRegion(bondRegionsSelected[0] ?? "US");
    }
  }, [bondRegionsSelected, bondBaseRegion, bondTableRegion]);

  const weiAsOf = useMemo(() => {
    for (const region of WEI_REGIONS) {
      const value = weiDataByRegion[region.key]?.as_of;
      if (value) return value;
    }
    return "";
  }, [weiDataByRegion]);

  const weiTotalRows = useMemo(() => {
    return WEI_REGIONS.reduce((sum, region) => sum + (weiDataByRegion[region.key]?.rows.length ?? 0), 0);
  }, [weiDataByRegion]);

  const moversRankingLabel = useMemo(() => {
    const found = moverSetOptions.find((row) => row.value === selectedRankingSet);
    return found?.label ?? selectedRankingSet;
  }, [moverSetOptions, selectedRankingSet]);

  const bondCategories = useMemo(() => {
    const union = new Set<string>();
    for (const region of bondCurves?.regions ?? []) {
      for (const category of region.categories) {
        union.add(category);
      }
    }
    return Array.from(union).sort((a, b) => maturityRank(a) - maturityRank(b));
  }, [bondCurves]);

  const bondTraces = useMemo<BondCurveTrace[]>(() => {
    if (!bondCurves || bondCategories.length === 0) return [];
    const selectedSeries = bondCurves.regions.filter((region) => bondRegionsSelected.includes(region.region_code));
    if (selectedSeries.length === 0) return [];
    const selectedSnapshots = BOND_SNAPSHOT_OPTIONS.map((option) => option.id).filter((snapshot) =>
      bondSnapshotsSelected.includes(snapshot)
    );
    if (selectedSnapshots.length === 0) return [];

    if (bondMode === "curve") {
      const traces: BondCurveTrace[] = [];
      const includeSnapshotInLabel = selectedSnapshots.length > 1;
      selectedSeries.forEach((region, idx) => {
        const color = BOND_TRACE_COLORS[idx % BOND_TRACE_COLORS.length];
        selectedSnapshots.forEach((snapshot) => {
          const raw = extractSeriesBySnapshot(snapshot, region);
          traces.push({
            name: includeSnapshotInLabel ? `${region.region_code} ${snapshotLabel(snapshot)}` : region.region_code,
            x: bondCategories,
            y: buildAlignedInterpolatedValues(bondCategories, region.categories, raw),
            color,
            dash: includeSnapshotInLabel ? snapshotDash(snapshot) : "solid"
          });
        });
      });
      return traces;
    }

    const base = selectedSeries.find((series) => series.region_code === bondBaseRegion) ?? selectedSeries[0];
    const includeSnapshotInLabel = selectedSnapshots.length > 1;
    const traces: BondCurveTrace[] = [];
    selectedSnapshots.forEach((snapshot) => {
      traces.push({
        name: includeSnapshotInLabel
          ? `${base.region_code} (base ${snapshotLabel(snapshot)})`
          : `${base.region_code} (base)`,
        x: bondCategories,
        y: bondCategories.map(() => 0),
        color: "#aeb5c1",
        dash: includeSnapshotInLabel ? snapshotDash(snapshot) : "dot"
      });
    });
    selectedSeries.forEach((region, idx) => {
      if (region.region_code === base.region_code) return;
      const color = BOND_TRACE_COLORS[idx % BOND_TRACE_COLORS.length];
      selectedSnapshots.forEach((snapshot) => {
        const baseAligned = buildAlignedInterpolatedValues(
          bondCategories,
          base.categories,
          extractSeriesBySnapshot(snapshot, base)
        );
        const aligned = buildAlignedInterpolatedValues(
          bondCategories,
          region.categories,
          extractSeriesBySnapshot(snapshot, region)
        );
        const spread = interpolateSeries(
          aligned.map((value, rowIdx) => {
            const baseValue = baseAligned[rowIdx];
            if (value === null || baseValue === null) return null;
            return (value - baseValue) * 100;
          })
        );
        traces.push({
          name: includeSnapshotInLabel
            ? `${region.region_code} - ${base.region_code} ${snapshotLabel(snapshot)}`
            : `${region.region_code} - ${base.region_code}`,
          x: bondCategories,
          y: spread,
          color,
          dash: includeSnapshotInLabel ? snapshotDash(snapshot) : "solid"
        });
      });
    });

    return traces;
  }, [bondCurves, bondCategories, bondMode, bondBaseRegion, bondRegionsSelected, bondSnapshotsSelected]);

  function toggleBondRegion(regionCode: string) {
    setBondRegionsSelected((prev) => {
      if (prev.includes(regionCode)) {
        if (prev.length === 1) return prev;
        return prev.filter((item) => item !== regionCode);
      }
      return [...prev, regionCode];
    });
  }

  function toggleBondSnapshot(snapshot: BondSnapshot) {
    setBondSnapshotsSelected((prev) => {
      if (prev.includes(snapshot)) {
        if (prev.length === 1) return prev;
        return prev.filter((item) => item !== snapshot);
      }
      return [...prev, snapshot];
    });
  }

  function renderWei() {
    return (
      <section className="quotes-wei">
        <div className="quotes-wei-head">
          <div>
            <h2>WEI - World Equity Indices</h2>
            <p className="muted-text">Painel global compacto com status de alta/queda e faixa 52W.</p>
          </div>
          <div className="quotes-wei-meta">
            {weiAsOf && <div>{weiAsOf}</div>}
            <div>{weiTotalRows} indices</div>
          </div>
        </div>

        {weiLoading && <p>Carregando WEI...</p>}
        {weiError && <p className="error-text">{weiError}</p>}

        <div className="table-wrap quotes-table-wrap">
          <table className="data-table quotes-table">
            <thead>
              <tr>
                <th>Index</th>
                <th>Last</th>
                <th>Chg</th>
                <th>Chg%</th>
                <th>52W Position</th>
                <th>Time</th>
              </tr>
            </thead>
            <tbody>
              {WEI_REGIONS.map((region) => {
                const rows = weiDataByRegion[region.key]?.rows ?? [];
                return (
                  <Fragment key={region.key}>
                    <tr className="quotes-region-row">
                      <td colSpan={6}>
                        <span>{region.label}</span>
                        <small>{rows.length} indices</small>
                      </td>
                    </tr>
                    {rows.length === 0 ? (
                      <tr className="quotes-empty-row">
                        <td colSpan={6}>Sem dados para esta regiao.</td>
                      </tr>
                    ) : (
                      rows.map((row) => {
                        const trend = trendFromValues(row.change, row.change_pct);
                        const pos = rangePosition(row.last, row.low_52w, row.high_52w);
                        const rowKey = weiRowKey(region.key, row);
                        const flash = weiFlashKeys.has(rowKey);
                        return (
                          <tr
                            key={rowKey}
                            className={`quotes-row ${rowClassByTrend(trend)}${flash ? " quote-flash" : ""}`}
                          >
                            <td>
                              {row.summary_url ? (
                                <a href={row.summary_url} target="_blank" rel="noreferrer">
                                  {row.index}
                                </a>
                              ) : (
                                row.index
                              )}
                              <div className="muted-text">{formatOrDash(row.symbol)}</div>
                            </td>
                            <td>{formatOrDash(row.last)}</td>
                            <td className="quote-change">{formatOrDash(row.change)}</td>
                            <td className="quote-change">{formatOrDash(row.change_pct)}</td>
                            <td>
                              {pos === null ? (
                                <span className="muted-text">-</span>
                              ) : (
                                <div className="quote-range">
                                  <div className="quote-range-values">
                                    <span>{formatOrDash(row.low_52w)}</span>
                                    <span>{formatOrDash(row.high_52w)}</span>
                                  </div>
                                  <div className="quote-range-track">
                                    <div className="quote-range-fill" style={{ width: `${pos}%` }} />
                                    <div className="quote-range-dot" style={{ left: `${pos}%` }} />
                                  </div>
                                </div>
                              )}
                            </td>
                            <td>{formatOrDash(row.session)}</td>
                          </tr>
                        );
                      })
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  function renderCommodities() {
    return (
      <section className="quotes-commodities">
        <div className="quotes-wei-head">
          <div>
            <h2>Commodities</h2>
            <p className="muted-text">Energy, Metals e Agriculture & lumber.</p>
          </div>
          <div className="quotes-wei-meta">
            {commoditiesData?.as_of && <div>{commoditiesData.as_of}</div>}
          </div>
        </div>
        {commoditiesLoading && <p>Carregando commodities...</p>}
        {commoditiesError && <p className="error-text">{commoditiesError}</p>}
        <div className="table-wrap quotes-table-wrap">
          <table className="data-table quotes-table commodities-table">
            <thead>
              <tr>
                <th>Commodity</th>
                <th>Last</th>
                <th>Chg</th>
                <th>Chg%</th>
                <th>52W Position</th>
                <th>As Of</th>
              </tr>
            </thead>
            <tbody>
              {(commoditiesData?.sections ?? []).map((section) => (
                <Fragment key={section.id}>
                  <tr className="quotes-region-row">
                    <td colSpan={6}>
                      <span>{section.title}</span>
                      <small>{section.rows.length} contratos</small>
                    </td>
                  </tr>
                  {section.rows.length === 0 ? (
                    <tr className="quotes-empty-row">
                      <td colSpan={6}>Sem dados nesta secao.</td>
                    </tr>
                  ) : (
                    section.rows.map((row) => {
                      const trend = trendFromCommodity(row);
                      const pos =
                        row.position_52w_pct !== null && row.position_52w_pct !== undefined
                          ? Math.max(0, Math.min(100, row.position_52w_pct))
                          : rangePosition(row.last, row.low_52w, row.high_52w);
                      const rowKey = commodityRowKey(section.id, row);
                      const flash = commoditiesFlashKeys.has(rowKey);
                      return (
                        <tr
                          key={rowKey}
                          className={`quotes-row ${rowClassByTrend(trend)}${flash ? " quote-flash" : ""}`}
                        >
                          <td>
                            {row.summary_url ? (
                              <a href={row.summary_url} target="_blank" rel="noreferrer">
                                {row.commodity}
                              </a>
                            ) : (
                              row.commodity
                            )}
                          </td>
                          <td>{formatOrDash(row.last)}</td>
                          <td className="quote-change">{formatOrDash(row.change)}</td>
                          <td className="quote-change">{formatOrDash(row.change_pct)}</td>
                          <td>
                            {pos === null ? (
                              <span className="muted-text">-</span>
                            ) : (
                              <div className="quote-range">
                                <div className="quote-range-values">
                                  <span>{formatOrDash(row.low_52w)}</span>
                                  <span>{formatOrDash(row.high_52w)}</span>
                                </div>
                                <div className="quote-range-track">
                                  <div className="quote-range-fill" style={{ width: `${pos}%` }} />
                                  <div className="quote-range-dot" style={{ left: `${pos}%` }} />
                                </div>
                              </div>
                            )}
                          </td>
                          <td>{formatOrDash(row.as_of)}</td>
                        </tr>
                      );
                    })
                  )}
                </Fragment>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  function renderMovers() {
    return (
      <section className="quotes-movers">
        <div className="quotes-wei-head">
          <div>
            <h2>US Gainers | Losers | Movers</h2>
            <p className="muted-text">Ranking set: {moversRankingLabel}</p>
          </div>
        </div>

        <div className="movers-controls">
          <label className="form-label">
            <span>Universe</span>
            <select
              className="text-input"
              value={selectedRankingSet}
              onChange={(e) => setSelectedRankingSet(e.target.value)}
            >
              {moverSetOptions.map((row) => (
                <option key={row.value} value={row.value}>
                  {row.label}
                </option>
              ))}
            </select>
          </label>
        </div>

        {moversLoading && <p>Carregando market movers...</p>}
        {moversError && <p className="error-text">{moversError}</p>}

        <div className="movers-grid">
          {(moversData?.tables ?? []).map((table) => (
            <div className="card movers-card" key={`mover-${table.ranking_type}`}>
              <div className="card-title">{table.title}</div>
              {table.caption && <div className="muted-text">{table.caption}</div>}
              <div className="table-wrap">
                <table className="data-table movers-table">
                  <thead>
                    <tr>
                      <th>Listing</th>
                      <th>Last</th>
                      <th>Chg</th>
                      <th>Chg%</th>
                      <th>Volume</th>
                    </tr>
                  </thead>
                  <tbody>
                    {table.rows.length === 0 ? (
                      <tr className="quotes-empty-row">
                        <td colSpan={5}>Sem dados.</td>
                      </tr>
                    ) : (
                      table.rows.map((row) => {
                        const trend =
                          row.direction === "pos" ? "up" : row.direction === "neg" ? "down" : trendFromValues(row.change, row.change_pct);
                        const rowKey = moverRowKey(table.ranking_type, row);
                        const flash = moversFlashKeys.has(rowKey);
                        return (
                          <tr
                            key={rowKey}
                            className={`quotes-row ${rowClassByTrend(trend)}${flash ? " quote-flash" : ""}`}
                          >
                            <td>
                              {row.summary_url ? (
                                <a href={row.summary_url} target="_blank" rel="noreferrer">
                                  {row.name}
                                </a>
                              ) : (
                                row.name
                              )}
                              <div className="muted-text">{formatOrDash(row.symbol)}</div>
                            </td>
                            <td>{formatOrDash(row.last)}</td>
                            <td className="quote-change">{formatOrDash(row.change)}</td>
                            <td className="quote-change">{formatOrDash(row.change_pct)}</td>
                            <td>{formatOrDash(row.volume)}</td>
                          </tr>
                        );
                      })
                    )}
                  </tbody>
                </table>
              </div>
            </div>
          ))}
        </div>
      </section>
    );
  }

  function renderBonds() {
    return (
      <section className="quotes-bonds">
        <div className="quotes-wei-head">
          <div>
            <h2>Bonds - Curvas e Spreads</h2>
            <p className="muted-text">Selecione um ou mais paises e compare curvas.</p>
          </div>
        </div>

        <div className="card bonds-controls">
          <div className="form-label">
            <span>Paises no grafico</span>
            <div className="bonds-chip-row">
              {BOND_REGION_OPTIONS.map((option) => (
                <button
                  key={option.code}
                  type="button"
                  className={`bonds-chip${bondRegionsSelected.includes(option.code) ? " active" : ""}`}
                  onClick={() => toggleBondRegion(option.code)}
                >
                  {option.code}
                </button>
              ))}
            </div>
          </div>

          <div className="bonds-inline-controls">
            <div className="form-label">
              <span>Snapshots no grafico</span>
              <div className="bonds-chip-row">
                {BOND_SNAPSHOT_OPTIONS.map((option) => (
                  <button
                    key={option.id}
                    type="button"
                    className={`bonds-chip${bondSnapshotsSelected.includes(option.id) ? " active" : ""}`}
                    onClick={() => toggleBondSnapshot(option.id)}
                  >
                    {option.label}
                  </button>
                ))}
              </div>
            </div>

            <label className="form-label">
              <span>Modo</span>
              <select className="text-input" value={bondMode} onChange={(e) => setBondMode(e.target.value as BondMode)}>
                <option value="curve">Curve</option>
                <option value="spread">Spread</option>
              </select>
            </label>

            <label className="form-label">
              <span>Pais base (spread)</span>
              <select
                className="text-input"
                value={bondBaseRegion}
                onChange={(e) => setBondBaseRegion(e.target.value)}
                disabled={bondMode !== "spread"}
              >
                {bondRegionsSelected.map((regionCode) => (
                  <option key={`base-${regionCode}`} value={regionCode}>
                    {regionCode}
                  </option>
                ))}
              </select>
            </label>

            <label className="form-label">
              <span>Tabela de yields</span>
              <select className="text-input" value={bondTableRegion} onChange={(e) => setBondTableRegion(e.target.value)}>
                {BOND_REGION_OPTIONS.map((option) => (
                  <option key={`table-${option.code}`} value={option.code}>
                    {option.code}
                  </option>
                ))}
              </select>
            </label>
          </div>
        </div>

        {bondCurvesLoading && <p>Carregando curvas...</p>}
        {bondCurvesError && <p className="error-text">{bondCurvesError}</p>}

        <div className="card bonds-chart-card">
          <PlotlyBondCurveChart
            traces={bondTraces}
            yaxisTitle={bondMode === "spread" ? "Spread (bps)" : "Yield (%)"}
            isSpread={bondMode === "spread"}
            height={650}
          />
        </div>

        {bondTableLoading && <p>Carregando tabela de yields...</p>}
        {bondTableError && <p className="error-text">{bondTableError}</p>}

        <div className="table-wrap bonds-table-wrap">
          <table className="data-table bonds-table">
            <thead>
              <tr>
                <th>Maturity</th>
                <th>Current</th>
                <th>Today Chg</th>
                <th>1W Ago</th>
                <th>1M Ago</th>
              </tr>
            </thead>
            <tbody>
              {(bondTable?.rows ?? []).length === 0 ? (
                <tr className="quotes-empty-row">
                  <td colSpan={5}>Sem dados.</td>
                </tr>
              ) : (
                bondTable?.rows.map((row) => {
                  const rowKey = bondRowKey(row);
                  const flash = bondFlashKeys.has(rowKey);
                  return (
                    <tr key={rowKey} className={`quotes-row${flash ? " quote-flash" : ""}`}>
                      <td>{formatOrDash(row.maturity)}</td>
                      <td>{formatOrDash(row.current)}</td>
                      <td>{formatOrDash(row.today_change)}</td>
                      <td>{formatOrDash(row.one_week_ago)}</td>
                      <td>{formatOrDash(row.one_month_ago)}</td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </section>
    );
  }

  return (
    <section className="quotes-shell">
      <div className="quotes-tabs">
        {QUOTES_TABS.map((tab) => (
          <button
            key={tab.id}
            type="button"
            className={`quotes-tab-btn${activeTab === tab.id ? " active" : ""}`}
            onClick={() => setActiveTab(tab.id)}
          >
            {tab.label}
          </button>
        ))}
      </div>

      <div className="quotes-panel">
        {activeTab === "wei" && renderWei()}
        {activeTab === "commodities" && renderCommodities()}
        {activeTab === "movers" && renderMovers()}
        {activeTab === "bonds" && renderBonds()}
      </div>
    </section>
  );
}

