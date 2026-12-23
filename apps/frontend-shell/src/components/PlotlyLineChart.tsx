import { useEffect, useMemo, useRef, useState } from "react";
import plotlyAssetUrl from "plotly.js-dist-min/plotly.min.js?url";

import { useAppStore } from "../store/appStore";

export interface PlotlySeries {
  name: string;
  x: Array<string | number | Date>;
  y: Array<number | null>;
  color?: string;
  dash?: "solid" | "dot" | "dash";
  width?: number;
}

interface PlotlyLineChartProps {
  title?: string;
  series: PlotlySeries[];
  yaxisTitle?: string;
  height?: number;
  yaxisType?: "linear" | "log";
  connectGaps?: boolean;
}

export function PlotlyLineChart({
  title,
  series,
  yaxisTitle,
  height = 320,
  yaxisType = "linear",
  connectGaps = false
}: PlotlyLineChartProps) {
  const theme = useAppStore((s) => s.theme);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [ready, setReady] = useState(() => typeof window !== "undefined" && !!(window as any).Plotly);

  const colors = useMemo(() => {
    if (theme === "light") {
      return {
        text: "#0e1726",
        grid: "rgba(15, 23, 42, 0.12)",
        panel: "#ffffff"
      };
    }
    if (theme === "terminal") {
      return {
        text: "#e6e6e6",
        grid: "rgba(255, 139, 26, 0.22)",
        panel: "#101113"
      };
    }
    return {
      text: "#e8edf5",
      grid: "rgba(148, 163, 184, 0.18)",
      panel: "#0d1726"
    };
  }, [theme]);

  const data = useMemo(
    () =>
      series.map((item) => ({
        type: "scatter",
        mode: "lines",
        name: item.name,
        x: item.x,
        y: item.y,
        line: {
          width: item.width ?? 2,
          color: item.color,
          dash: item.dash ?? "solid"
        },
        connectgaps: connectGaps,
        hovertemplate: "%{y:.2f}<extra></extra>"
      })),
    [series, connectGaps]
  );

  const layout = useMemo(
    () => ({
      title: title ? { text: title, x: 0, xanchor: "left" } : undefined,
      height,
      margin: { l: 48, r: 24, t: title ? 70 : 40, b: 40 },
      hovermode: "x unified" as const,
      paper_bgcolor: colors.panel,
      plot_bgcolor: colors.panel,
      font: { color: colors.text, size: 12 },
      dragmode: "zoom",
      legend: {
        orientation: "h" as const,
        yanchor: "bottom" as const,
        y: 1.08,
        xanchor: "left" as const,
        x: 0
      },
      xaxis: {
        type: "date" as const,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false
      },
      yaxis: {
        title: yaxisTitle,
        type: yaxisType,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false
      }
    }),
    [title, height, colors, yaxisTitle, yaxisType]
  );

  const config = useMemo(
    () => ({
      displaylogo: false,
      responsive: true,
      scrollZoom: true
    }),
    []
  );

  useEffect(() => {
    if (ready) return;
    const existing = document.querySelector("script[data-plotly]");
    if (existing) {
      existing.addEventListener("load", () => setReady(true), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = plotlyAssetUrl;
    script.async = true;
    script.dataset.plotly = "true";
    script.onload = () => setReady(true);
    document.head.appendChild(script);
  }, [ready]);

  useEffect(() => {
    if (!ready || !containerRef.current) return;
    const plotly = (window as any).Plotly;
    if (!plotly) return;
    plotly.react(containerRef.current, data, layout, config);
    return () => {
      if (containerRef.current && plotly.purge) {
        plotly.purge(containerRef.current);
      }
    };
  }, [ready, data, layout, config]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
