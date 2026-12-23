import { useEffect, useMemo, useRef, useState } from "react";

import { useAppStore } from "../store/appStore";

interface PlotlyReturnBarChartProps {
  title?: string;
  x: string[];
  y: number[];
  height?: number;
  xaxisTitle?: string;
  yaxisTitle?: string;
}

export function PlotlyReturnBarChart({
  title,
  x,
  y,
  height = 320,
  xaxisTitle,
  yaxisTitle = "Retorno (%)"
}: PlotlyReturnBarChartProps) {
  const theme = useAppStore((s) => s.theme);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [ready, setReady] = useState(() => typeof window !== "undefined" && !!(window as any).Plotly);

  const colors = useMemo(() => {
    if (theme === "light") {
      return {
        text: "#0e1726",
        grid: "rgba(15, 23, 42, 0.12)",
        panel: "#ffffff",
        up: "#2ec4b6",
        down: "#f45d48"
      };
    }
    if (theme === "terminal") {
      return {
        text: "#e6e6e6",
        grid: "rgba(255, 139, 26, 0.22)",
        panel: "#101113",
        up: "#ff9f1a",
        down: "#ff6b6b"
      };
    }
    return {
      text: "#e8edf5",
      grid: "rgba(148, 163, 184, 0.18)",
      panel: "#0d1726",
      up: "#2ec4b6",
      down: "#f45d48"
    };
  }, [theme]);

  const trace = useMemo(() => {
    if (x.length === 0 || y.length === 0) return [] as any[];
    const barColors = y.map((value) => (value >= 0 ? colors.up : colors.down));
    return [
      {
        type: "bar",
        x,
        y,
        name: "Retorno",
        marker: { color: barColors },
        hovertemplate: "%{y:.2f}%<extra></extra>"
      }
    ];
  }, [x, y, colors]);

  const layout = useMemo(
    () => ({
      title: title ? { text: title, x: 0, xanchor: "left" } : undefined,
      height,
      margin: { l: 48, r: 24, t: title ? 70 : 40, b: 44 },
      hovermode: "x" as const,
      paper_bgcolor: colors.panel,
      plot_bgcolor: colors.panel,
      font: { color: colors.text, size: 12 },
      dragmode: "zoom",
      xaxis: {
        title: xaxisTitle,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false
      },
      yaxis: {
        title: yaxisTitle,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false,
        ticksuffix: "%"
      },
      annotations:
        x.length === 0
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
    [title, height, colors, x.length, xaxisTitle, yaxisTitle]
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
    plotly.react(containerRef.current, trace, layout, config);
    return () => {
      if (containerRef.current && plotly.purge) {
        plotly.purge(containerRef.current);
      }
    };
  }, [ready, trace, layout, config]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
