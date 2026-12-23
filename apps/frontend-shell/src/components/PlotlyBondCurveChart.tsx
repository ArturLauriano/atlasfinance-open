import { useEffect, useMemo, useRef, useState } from "react";

import { useAppStore } from "../store/appStore";

export interface BondCurveTrace {
  name: string;
  x: string[];
  y: Array<number | null>;
  color?: string;
  dash?: "solid" | "dot" | "dash";
}

interface PlotlyBondCurveChartProps {
  traces: BondCurveTrace[];
  height?: number;
  title?: string;
  yaxisTitle?: string;
  isSpread?: boolean;
}

export function PlotlyBondCurveChart({
  traces,
  height = 360,
  title,
  yaxisTitle = "Yield (%)",
  isSpread = false
}: PlotlyBondCurveChartProps) {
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
      traces.map((trace) => ({
        type: "scatter",
        mode: "lines+markers",
        name: trace.name,
        x: trace.x,
        y: trace.y,
        line: {
          width: 2,
          color: trace.color,
          dash: trace.dash ?? "solid"
        },
        marker: {
          size: 5
        },
        hovertemplate: isSpread ? "%{y:.1f} bps<extra></extra>" : "%{y:.3f}%<extra></extra>"
      })),
    [traces, isSpread]
  );

  const layout = useMemo(
    () => ({
      title: title ? { text: title, x: 0, xanchor: "left" } : undefined,
      height,
      margin: { l: 52, r: 24, t: title ? 70 : 38, b: 48 },
      hovermode: "x unified" as const,
      paper_bgcolor: colors.panel,
      plot_bgcolor: colors.panel,
      font: { color: colors.text, size: 12 },
      dragmode: "zoom",
      xaxis: {
        type: "category" as const,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false
      },
      yaxis: {
        title: yaxisTitle,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: true,
        zerolinecolor: colors.grid,
        ticksuffix: isSpread ? " bps" : "%"
      },
      annotations:
        traces.length === 0
          ? [
              {
                text: "Sem dados",
                showarrow: false,
                xref: "paper",
                yref: "paper",
                x: 0.5,
                y: 0.5,
                font: { color: colors.text }
              }
            ]
          : []
    }),
    [title, height, colors, yaxisTitle, isSpread, traces.length]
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
    script.src = "/assets/plotly.min.js";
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
