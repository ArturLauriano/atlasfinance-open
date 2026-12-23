import { useEffect, useMemo, useRef, useState } from "react";

import { useAppStore } from "../store/appStore";

interface PlotlyDistributionChartProps {
  title?: string;
  values: number[];
  height?: number;
  showNormalCurve?: boolean;
  xaxisTitle?: string;
}

function mean(values: number[]): number {
  if (values.length === 0) return 0;
  return values.reduce((sum, v) => sum + v, 0) / values.length;
}

function std(values: number[], avg: number): number {
  if (values.length < 2) return 0;
  const variance = values.reduce((sum, v) => sum + (v - avg) ** 2, 0) / (values.length - 1);
  return Math.sqrt(variance);
}

export function PlotlyDistributionChart({
  title,
  values,
  height = 320,
  showNormalCurve = false,
  xaxisTitle
}: PlotlyDistributionChartProps) {
  const theme = useAppStore((s) => s.theme);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const [ready, setReady] = useState(() => typeof window !== "undefined" && !!(window as any).Plotly);

  const colors = useMemo(() => {
    if (theme === "light") {
      return {
        text: "#0e1726",
        grid: "rgba(15, 23, 42, 0.12)",
        panel: "#ffffff",
        histogram: "#4cc9f0",
        normal: "#ff8b1a"
      };
    }
    if (theme === "terminal") {
      return {
        text: "#e6e6e6",
        grid: "rgba(255, 139, 26, 0.22)",
        panel: "#101113",
        histogram: "#ff8b1a",
        normal: "#ffc078"
      };
    }
    return {
      text: "#e8edf5",
      grid: "rgba(148, 163, 184, 0.18)",
      panel: "#0d1726",
      histogram: "#4cc9f0",
      normal: "#ff8b1a"
    };
  }, [theme]);

  const traces = useMemo(() => {
    if (values.length < 2) return [] as any[];

    const data: any[] = [
      {
        type: "histogram",
        x: values,
        name: "Distribuição",
        marker: { color: colors.histogram },
        opacity: 0.85,
        histnorm: showNormalCurve ? "probability density" : "percent"
      }
    ];

    if (showNormalCurve) {
      const avg = mean(values);
      const sd = std(values, avg);
      if (sd > 0) {
        const min = avg - 4 * sd;
        const max = avg + 4 * sd;
        const steps = 120;
        const xs: number[] = [];
        const ys: number[] = [];
        const step = (max - min) / (steps - 1);
        for (let i = 0; i < steps; i += 1) {
          const x = min + step * i;
          const y = (1 / (sd * Math.sqrt(2 * Math.PI))) * Math.exp(-((x - avg) ** 2) / (2 * sd ** 2));
          xs.push(x);
          ys.push(y);
        }
        data.push({
          type: "scatter",
          mode: "lines",
          name: "Normal",
          x: xs,
          y: ys,
          line: { color: colors.normal, width: 2 },
          hovertemplate: "%{x:.2f}%<extra></extra>"
        });
      }
    }

    return data;
  }, [values, showNormalCurve, colors]);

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
      bargap: 0.05,
      xaxis: {
        title: xaxisTitle,
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false,
        ticksuffix: "%"
      },
      yaxis: {
        title: showNormalCurve ? "Densidade" : "Frequência (%)",
        showgrid: true,
        gridcolor: colors.grid,
        zeroline: false
      },
      annotations:
        values.length < 2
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
    [title, height, colors, values.length, xaxisTitle, showNormalCurve]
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
    plotly.react(containerRef.current, traces, layout, config);
    return () => {
      if (containerRef.current && plotly.purge) {
        plotly.purge(containerRef.current);
      }
    };
  }, [ready, traces, layout, config]);

  return <div ref={containerRef} style={{ width: "100%", height }} />;
}
