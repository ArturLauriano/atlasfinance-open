import type { components } from "./generated/openapi";

export type ThemeMode = "dark" | "light" | "terminal";

type Schema<T extends keyof components["schemas"]> = components["schemas"][T];
type Replace<T, K extends keyof T, V> = Omit<T, K> & { [P in K]-?: V };

export type ModuleId = NonNullable<Schema<"ModuleDescriptor">["id"]>;
export type ModuleStatus = NonNullable<Schema<"ModuleDescriptor">["status"]>;
export type FixedIncomeBondType = NonNullable<Schema<"FixedIncomeBondRow">["bond_type"]>;
export type ChartAssetType = NonNullable<Schema<"ChartSearchItem">["asset_type"]>;
export type ChartSource = NonNullable<Schema<"ChartSearchItem">["source"]>;
export type ChartMetric = NonNullable<Schema<"ChartSeriesRequest">["metric"]>;
export type ChartRange = NonNullable<Schema<"ChartSeriesRequest">["range"]>;
export type ChartInterval = NonNullable<Schema<"ChartSeriesRequest">["interval"]>;
export type ChartFeed = NonNullable<Schema<"ChartSeriesRequest">["feed"]>;

export type ModuleDescriptor = Replace<Schema<"ModuleDescriptor">, "aliases", string[]>;
export type AssetSuggestion = Schema<"AssetSuggestion">;
export type AssetClassResponse = Schema<"AssetClassResponse">;
export type CommandParseResult = Omit<Schema<"CommandParseResult">, "args" | "errors"> & {
  args: string[];
  errors: string[];
};
export type CommandExecuteResponse = Replace<Schema<"CommandExecuteResponse">, "parse", CommandParseResult>;
export type CommandSuggestionItem = Schema<"CommandSuggestionItem">;
export type CommandSuggestResponse = Replace<Schema<"CommandSuggestResponse">, "items", CommandSuggestionItem[]>;

export type QuoteRow = Schema<"QuoteRow">;
export type QuotesResponse = Replace<Schema<"QuotesResponse">, "rows", QuoteRow[]>;

export type CommodityRow = Schema<"CommodityRow">;
export type CommoditySection = Replace<Schema<"CommoditySection">, "rows", CommodityRow[]>;
export type CommoditiesResponse = Replace<Schema<"CommoditiesResponse">, "sections", CommoditySection[]>;

export type MarketMoverSetOption = Schema<"MarketMoverSetOption">;
export type MarketMoverRow = Schema<"MarketMoverRow">;
export type MarketMoverTable = Replace<Schema<"MarketMoverTable">, "rows", MarketMoverRow[]>;
export type MarketMoversResponse = Replace<Schema<"MarketMoversResponse">, "tables", MarketMoverTable[]>;

export type BondCurveSeries = Omit<Schema<"BondCurveSeries">, "categories" | "latest" | "one_week" | "one_month"> & {
  categories: string[];
  latest: Array<number | null>;
  one_week: Array<number | null>;
  one_month: Array<number | null>;
};
export type BondCurvesResponse = Replace<Schema<"BondCurvesResponse">, "regions", BondCurveSeries[]>;

export type BondYieldTableRow = Schema<"BondYieldTableRow">;
export type BondYieldTableResponse = Replace<Schema<"BondYieldTableResponse">, "rows", BondYieldTableRow[]>;

export type FixedIncomeBondRow = Schema<"FixedIncomeBondRow">;
export type FixedIncomeBondsResponse = Replace<Schema<"FixedIncomeBondsResponse">, "rows", FixedIncomeBondRow[]>;

export type FixedIncomeIssuerSuggestion = Schema<"FixedIncomeIssuerSuggestion">;
export type FixedIncomeIssuerSuggestResponse = Replace<
  Schema<"FixedIncomeIssuerSuggestResponse">,
  "items",
  FixedIncomeIssuerSuggestion[]
>;
export type FixedIncomeBondSearchItem = Schema<"FixedIncomeBondSearchItem">;
export type FixedIncomeBondDetailResponse = Schema<"FixedIncomeBondDetailResponse">;
export type FixedIncomeBondHistoryPoint = Schema<"FixedIncomeBondHistoryPoint">;
export type FixedIncomeBondHistoryResponse = Replace<
  Schema<"FixedIncomeBondHistoryResponse">,
  "rows",
  FixedIncomeBondHistoryPoint[]
>;

export type ChartSearchItem = Schema<"ChartSearchItem">;
export type ChartSearchResponse = Replace<Schema<"ChartSearchResponse">, "items", ChartSearchItem[]>;
export type ChartInstrumentRequest = Schema<"ChartInstrumentRequest">;
export type ChartSeriesPoint = Schema<"ChartSeriesPoint">;
export type ChartSeriesItem = Omit<Schema<"ChartSeriesItem">, "points" | "monthly_returns" | "annual_returns"> & {
  points: ChartSeriesPoint[];
  monthly_returns?: MonthlyReturnCell[];
  annual_returns?: YearReturn[];
};
export type ChartSeriesRequest = Schema<"ChartSeriesRequest">;
export type ChartSeriesResponse = Replace<Schema<"ChartSeriesResponse">, "series", ChartSeriesItem[]>;

export type FredSearchItem = Schema<"FredSearchItem">;
export type FredSearchResponse = Replace<Schema<"FredSearchResponse">, "items", FredSearchItem[]>;
export type FredSeriesPoint = Schema<"FredSeriesPoint">;
export type FredSeriesItem = Replace<Schema<"FredSeriesItem">, "points", FredSeriesPoint[]>;
export type FredSeriesRequest = Schema<"FredSeriesRequest">;
export type FredSeriesResponse = Replace<Schema<"FredSeriesResponse">, "series", FredSeriesItem[]>;
export type FredUnits = NonNullable<Schema<"FredSeriesRequest">["units"]>;
export type FredFrequency = NonNullable<Schema<"FredSeriesRequest">["frequency"]>;
export type FredAggregationMethod = NonNullable<Schema<"FredSeriesRequest">["aggregation_method"]>;

export type HelpFunctionItem = Replace<Schema<"HelpFunctionItem">, "aliases", string[]>;
export type HelpFaqResponse = Replace<Schema<"HelpFaqResponse">, "functions", HelpFunctionItem[]>;

export type NewsItem = Replace<Schema<"NewsItem">, "tags", string[]>;
export type NewsLeadPreview = Schema<"NewsLeadPreview">;

export type SimulatorRunResponse = Schema<"SimulatorRunResponse">;
export type ComparatorAssetMetrics = Schema<"ComparatorAssetMetrics">;

export type PortfolioAssetInput = Schema<"PortfolioAssetInput">;
export type PortfolioSaveRequest = Schema<"PortfolioSaveRequest">;
export type PortfolioRenameRequest = Schema<"PortfolioRenameRequest">;
export type PortfolioSummary = Schema<"PortfolioSummary">;

export type LaunchpadWidgetType = NonNullable<Schema<"LaunchpadWidgetInstance">["type"]>;
export type LaunchpadLinkGroup = NonNullable<Schema<"LaunchpadWidgetInstance">["link_group"]>;
export type LaunchpadWidgetLayout = Schema<"LaunchpadWidgetLayout">;
export type LaunchpadWidgetInstance = Replace<Schema<"LaunchpadWidgetInstance">, "state", Record<string, unknown>>;
export type LaunchpadSnapshot = Replace<Schema<"LaunchpadSnapshot">, "widgets", LaunchpadWidgetInstance[]>;
export type LaunchpadSummary = Schema<"LaunchpadSummary">;
export type LaunchpadListResponse = Replace<Schema<"LaunchpadListResponse">, "items", LaunchpadSummary[]>;
export type LaunchpadOperationResponse = Schema<"LaunchpadOperationResponse">;
export type LaunchpadCreateRequest = Replace<Schema<"LaunchpadCreateRequest">, "widgets", LaunchpadWidgetInstance[]>;
export type LaunchpadUpdateRequest = Replace<Schema<"LaunchpadUpdateRequest">, "widgets", LaunchpadWidgetInstance[]>;
export type LaunchpadDuplicateRequest = Schema<"LaunchpadDuplicateRequest">;

export type MonthlyReturnCell = Replace<Schema<"MonthlyReturnCell">, "value", number | null>;
export type YearReturn = Replace<Schema<"YearReturn">, "value", number | null>;
export type CorrelationMatrix = Omit<Schema<"CorrelationMatrix">, "labels" | "values"> & {
  labels: string[];
  values: Array<Array<number | null>>;
};
export type AllocationBucket = Schema<"AllocationBucket">;

export type SimulatorFtRunRequest = Schema<"SimulatorFtRunRequest">;

export type AssetLinkRow = Schema<"AssetLinkRow">;
export type ComparatorSeriesPoint = Omit<Schema<"ComparatorSeriesPoint">, "values"> & {
  values: Record<string, number>;
};
export type SimulatorFtRunResponse = Omit<
  Schema<"SimulatorFtRunResponse">,
  | "series"
  | "drawdown_series"
  | "prices_monthly"
  | "performance_base100"
  | "annual_returns"
  | "monthly_returns"
  | "trailing_returns"
  | "allocations_by_asset"
  | "allocations_by_class"
  | "links"
  | "dropped_assets"
  | "correlation_monthly"
  | "correlation_annual"
> & {
  series: Array<{ date: string; value: number }>;
  drawdown_series: Array<{ date: string; value: number }>;
  prices_monthly: ComparatorSeriesPoint[];
  performance_base100: ComparatorSeriesPoint[];
  annual_returns: YearReturn[];
  monthly_returns: MonthlyReturnCell[];
  trailing_returns: Record<string, number | null>;
  allocations_by_asset: AllocationBucket[];
  allocations_by_class: AllocationBucket[];
  links: Array<{
    identifier: string;
    asset: string;
    category?: string | null;
    roa?: number | null;
    summary_url?: string | null;
    risk_url?: string | null;
  }>;
  correlation_monthly?: CorrelationMatrix | null;
  correlation_annual?: CorrelationMatrix | null;
  dropped_assets: string[];
};

export type ComparatorFtRequest = Schema<"ComparatorFtRequest">;
export type ComparatorRiskRow = Schema<"ComparatorRiskRow">;
export type ComparatorFtRunResponse = Omit<Schema<"ComparatorFtResponse">, "metrics" | "risk" | "base100" | "dropped_assets"> & {
  metrics: ComparatorAssetMetrics[];
  risk: ComparatorRiskRow[];
  base100: ComparatorSeriesPoint[];
  dropped_assets: string[];
};

export type SimulatorPdfExportRequest = Schema<"SimulatorPdfExportRequest">;
