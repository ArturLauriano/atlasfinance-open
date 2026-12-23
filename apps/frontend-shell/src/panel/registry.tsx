import { ChartWidget } from "./widgets/ChartWidget";
import { FixedIncomeWidget } from "./widgets/FixedIncomeWidget";
import { MarketsWidget } from "./widgets/MarketsWidget";
import { NewsListWidget } from "./widgets/NewsListWidget";
import { NewsTvWidget } from "./widgets/NewsTvWidget";
import type { PanelWidgetDefinition, PanelWidgetType } from "./types";

export const PANEL_WIDGET_DEFINITIONS: Record<PanelWidgetType, PanelWidgetDefinition> = {
  chart: {
    type: "chart",
    title: "Grafico",
    description: "Grafico rapido com busca de ativo e persistencia do contexto.",
    supportsLinkGroup: true,
    defaultLayout: { x: 0, y: 0, w: 6, h: 8, min_w: 4, min_h: 6, max_w: null, max_h: null },
    component: ChartWidget
  },
  news_list: {
    type: "news_list",
    title: "Noticias",
    description: "Headlines, lead preview e filtro local (com link group).",
    supportsLinkGroup: true,
    defaultLayout: { x: 0, y: 0, w: 6, h: 8, min_w: 4, min_h: 5, max_w: null, max_h: null },
    component: NewsListWidget
  },
  news_tv: {
    type: "news_tv",
    title: "TV",
    description: "Feed de video/TV separado do news list.",
    supportsLinkGroup: false,
    defaultLayout: { x: 0, y: 0, w: 4, h: 6, min_w: 3, min_h: 4, max_w: null, max_h: null },
    component: NewsTvWidget
  },
  markets: {
    type: "markets",
    title: "Markets",
    description: "Indices, commodities, movers e bonds em tabs compactas.",
    supportsLinkGroup: true,
    defaultLayout: { x: 0, y: 0, w: 6, h: 8, min_w: 4, min_h: 5, max_w: null, max_h: null },
    component: MarketsWidget
  },
  fixed_income: {
    type: "fixed_income",
    title: "Fixed Income",
    description: "Screener resumido de bonds com detalhe e mini-chart.",
    supportsLinkGroup: true,
    defaultLayout: { x: 0, y: 0, w: 8, h: 9, min_w: 5, min_h: 6, max_w: null, max_h: null },
    component: FixedIncomeWidget
  }
};

export const PANEL_WIDGET_DEFINITION_LIST = (Object.keys(PANEL_WIDGET_DEFINITIONS) as PanelWidgetType[]).map(
  (type) => PANEL_WIDGET_DEFINITIONS[type]
);

