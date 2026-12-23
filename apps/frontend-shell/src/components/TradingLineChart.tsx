import { useEffect, useMemo, useRef } from "react";
import {
  type AreaData,
  type CandlestickData,
  ColorType,
  LineStyle,
  type IChartApi,
  type ISeriesApi,
  type LineData,
  type Time,
  type UTCTimestamp,
  createChart
} from "lightweight-charts";

import { useAppStore } from "../store/appStore";

export interface TradingLinePoint {
  ts: string;
  value: number | null;
  open?: number | null;
  high?: number | null;
  low?: number | null;
  close?: number | null;
}

export interface TradingLineSeries {
  id: string;
  name: string;
  color?: string;
  fillColor?: string;
  style?: "solid" | "dotted";
  points: TradingLinePoint[];
}

export type TradingChartStyle = "line" | "area" | "candles";

interface PrimaryPlotPoint {
  time: number;
  value: number;
}

export interface TradingVisibleRange {
  fromEpoch: number;
  toEpoch: number;
  from: string;
  to: string;
}

interface TradingLineChartProps {
  series: TradingLineSeries[];
  height: number;
  focusToken?: string | number;
  initialVisibleDays?: number;
  chartStyle?: TradingChartStyle;
  onVisibleRangeChange?: (range: TradingVisibleRange) => void;
  onSelectionDragChange?: (range: TradingVisibleRange | null) => void;
}

function toEpochSeconds(value: Time): number | null {
  if (typeof value === "number" && Number.isFinite(value)) {
    return Math.floor(value);
  }
  if (typeof value === "object" && value && "year" in value) {
    const year = Number(value.year);
    const month = Number(value.month);
    const day = Number(value.day);
    if (!Number.isFinite(year) || !Number.isFinite(month) || !Number.isFinite(day)) return null;
    return Math.floor(Date.UTC(year, month - 1, day, 0, 0, 0) / 1000);
  }
  return null;
}

function toLineData(points: TradingLinePoint[]): LineData[] {
  const out: LineData[] = [];
  for (const point of points) {
    if (point.value === null || !Number.isFinite(point.value)) continue;
    const epoch = Math.floor(new Date(point.ts).getTime() / 1000);
    if (!Number.isFinite(epoch) || epoch <= 0) continue;
    out.push({
      time: epoch as UTCTimestamp,
      value: point.value
    });
  }
  out.sort((a, b) => Number(a.time) - Number(b.time));
  return out;
}

function toAreaData(points: TradingLinePoint[]): AreaData[] {
  return toLineData(points).map((point) => ({
    time: point.time,
    value: point.value
  }));
}

function toCandlestickData(points: TradingLinePoint[]): CandlestickData[] {
  const out: CandlestickData[] = [];
  let prevClose: number | null = null;
  for (const point of points) {
    const epoch = Math.floor(new Date(point.ts).getTime() / 1000);
    if (!Number.isFinite(epoch) || epoch <= 0) continue;

    const closeRaw = point.close ?? point.value;
    if (closeRaw === null || !Number.isFinite(closeRaw)) continue;

    const close = Number(closeRaw);
    const open = point.open !== null && point.open !== undefined && Number.isFinite(point.open) ? Number(point.open) : (prevClose ?? close);
    const high = point.high !== null && point.high !== undefined && Number.isFinite(point.high) ? Number(point.high) : Math.max(open, close);
    const low = point.low !== null && point.low !== undefined && Number.isFinite(point.low) ? Number(point.low) : Math.min(open, close);

    out.push({
      time: epoch as UTCTimestamp,
      open,
      high,
      low,
      close
    });
    prevClose = close;
  }
  out.sort((a, b) => Number(a.time) - Number(b.time));
  return out;
}

function withAlpha(color: string, alpha: number): string {
  const text = String(color || "").trim();
  const match = /^#([0-9a-fA-F]{6})$/.exec(text);
  if (!match) return color;
  const value = match[1];
  const r = parseInt(value.slice(0, 2), 16);
  const g = parseInt(value.slice(2, 4), 16);
  const b = parseInt(value.slice(4, 6), 16);
  return `rgba(${r}, ${g}, ${b}, ${alpha})`;
}

function interpolatePrimaryValue(points: PrimaryPlotPoint[], targetEpoch: number): number | null {
  if (points.length === 0) return null;
  if (targetEpoch <= points[0].time) return points[0].value;
  if (targetEpoch >= points[points.length - 1].time) return points[points.length - 1].value;

  for (let idx = 1; idx < points.length; idx += 1) {
    const prev = points[idx - 1];
    const next = points[idx];
    if (targetEpoch === next.time) return next.value;
    if (targetEpoch < next.time) {
      const span = next.time - prev.time;
      if (span <= 0) return prev.value;
      const ratio = (targetEpoch - prev.time) / span;
      return prev.value + (next.value - prev.value) * ratio;
    }
  }
  return points[points.length - 1].value;
}

export function TradingLineChart({
  series,
  height,
  focusToken,
  initialVisibleDays = 365,
  chartStyle = "line",
  onVisibleRangeChange,
  onSelectionDragChange
}: TradingLineChartProps) {
  const theme = useAppStore((s) => s.theme);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<IChartApi | null>(null);
  const renderedSeriesRef = useRef<Array<ISeriesApi<"Line"> | ISeriesApi<"Area"> | ISeriesApi<"Candlestick">>>([]);
  const primarySeriesRef = useRef<ISeriesApi<"Line"> | ISeriesApi<"Area"> | ISeriesApi<"Candlestick"> | null>(null);
  const primaryPlotDataRef = useRef<PrimaryPlotPoint[]>([]);
  const selectionDragChangeRef = useRef<typeof onSelectionDragChange>(onSelectionDragChange);
  const ctrlPressedRef = useRef(false);
  const dragSelectionRef = useRef<{
    active: boolean;
    startEpoch: number | null;
    endEpoch: number | null;
    leftPx: number | null;
    rightPx: number | null;
  }>({
    active: false,
    startEpoch: null,
    endEpoch: null,
    leftPx: null,
    rightPx: null
  });
  const lastHoverEpochRef = useRef<number | null>(null);
  const selectionOverlayRef = useRef<SVGSVGElement | null>(null);
  const selectionAreaPathRef = useRef<SVGPathElement | null>(null);
  const selectionLinePathRef = useRef<SVGPathElement | null>(null);

  const palette = useMemo(() => {
    if (theme === "light") {
      return {
        text: "#0f172a",
        grid: "rgba(15,23,42,0.12)",
        bg: "#ffffff"
      };
    }
    if (theme === "terminal") {
      return {
        text: "#e6e6e6",
        grid: "rgba(255,139,26,0.22)",
        bg: "#101113"
      };
    }
    return {
      text: "#e8edf5",
      grid: "rgba(148,163,184,0.18)",
      bg: "#0d1726"
    };
  }, [theme]);

  useEffect(() => {
    if (!containerRef.current || chartRef.current) return;
    const chart = createChart(containerRef.current, {
      width: Math.max(100, containerRef.current.clientWidth),
      height,
      layout: {
        background: { type: ColorType.Solid, color: palette.bg },
        textColor: palette.text,
        attributionLogo: false
      },
      grid: {
        vertLines: { color: palette.grid },
        horzLines: { color: palette.grid }
      },
      crosshair: {
        mode: 1
      },
      rightPriceScale: {
        borderVisible: false
      },
      timeScale: {
        borderVisible: false,
        timeVisible: true,
        secondsVisible: false
      },
      handleScroll: {
        mouseWheel: true,
        pressedMouseMove: false,
        horzTouchDrag: true,
        vertTouchDrag: true
      }
    });
    chartRef.current = chart;

    const syncOverlayViewport = () => {
      if (!containerRef.current || !selectionOverlayRef.current) return;
      const width = Math.max(100, containerRef.current.clientWidth);
      selectionOverlayRef.current.setAttribute("viewBox", `0 0 ${width} ${height}`);
      selectionOverlayRef.current.setAttribute("width", String(width));
      selectionOverlayRef.current.setAttribute("height", String(height));
    };

    const hideSelectionOverlay = () => {
      if (selectionOverlayRef.current) {
        selectionOverlayRef.current.style.opacity = "0";
      }
      selectionAreaPathRef.current?.setAttribute("d", "");
      selectionLinePathRef.current?.setAttribute("d", "");
    };

    const renderSelectionOverlay = (fromEpoch: number, toEpoch: number) => {
      if (!selectionOverlayRef.current || !selectionAreaPathRef.current || !selectionLinePathRef.current) return;
      const primarySeries = primarySeriesRef.current;
      const primaryPoints = primaryPlotDataRef.current;
      if (!primarySeries || primaryPoints.length === 0) {
        hideSelectionOverlay();
        return;
      }

      const startValue = interpolatePrimaryValue(primaryPoints, fromEpoch);
      const endValue = interpolatePrimaryValue(primaryPoints, toEpoch);
      if (startValue === null || endValue === null) {
        hideSelectionOverlay();
        return;
      }

      const selectedPoints: PrimaryPlotPoint[] = [{ time: fromEpoch, value: startValue }];
      for (const point of primaryPoints) {
        if (point.time > fromEpoch && point.time < toEpoch) {
          selectedPoints.push(point);
        }
      }
      selectedPoints.push({ time: toEpoch, value: endValue });

      const coords: Array<{ x: number; y: number }> = [];
      for (const point of selectedPoints) {
        const x = chart.timeScale().timeToCoordinate(point.time as UTCTimestamp);
        const y = primarySeries.priceToCoordinate(point.value);
        if (x === null || y === null) continue;
        coords.push({
          x: Number(x),
          y: Math.max(0, Math.min(height, y))
        });
      }

      if (coords.length < 2) {
        hideSelectionOverlay();
        return;
      }

      const lineSegments = coords.map((point) => `L ${point.x} ${point.y}`).join(" ");
      const linePath = `M ${coords[0].x} ${coords[0].y} ${lineSegments}`;
      const first = coords[0];
      const last = coords[coords.length - 1];
      const areaPath = `M ${first.x} ${height} L ${first.x} ${first.y} ${coords
        .slice(1)
        .map((point) => `L ${point.x} ${point.y}`)
        .join(" ")} L ${last.x} ${height} Z`;

      selectionAreaPathRef.current.setAttribute("d", areaPath);
      selectionLinePathRef.current.setAttribute("d", linePath);
      selectionOverlayRef.current.style.opacity = "1";
    };

    syncOverlayViewport();

    const observer = new ResizeObserver(() => {
      if (!containerRef.current || !chartRef.current) return;
      syncOverlayViewport();
      chartRef.current.applyOptions({
        width: Math.max(100, containerRef.current.clientWidth),
        height
      });
    });
    observer.observe(containerRef.current);

    const handleRangeChange = (range: { from: Time; to: Time } | null) => {
      if (!range || !onVisibleRangeChange) return;
      const fromEpoch = toEpochSeconds(range.from);
      const toEpoch = toEpochSeconds(range.to);
      if (fromEpoch === null || toEpoch === null || fromEpoch >= toEpoch) return;
      onVisibleRangeChange({
        fromEpoch,
        toEpoch,
        from: new Date(fromEpoch * 1000).toISOString(),
        to: new Date(toEpoch * 1000).toISOString()
      });
    };
    chart.timeScale().subscribeVisibleTimeRangeChange(handleRangeChange);

    const handleCrosshairMove = (param: { time?: Time }) => {
      const hoverEpoch = param.time ? toEpochSeconds(param.time) : null;
      lastHoverEpochRef.current = hoverEpoch;
      if (!dragSelectionRef.current.active || hoverEpoch === null) return;

      dragSelectionRef.current.endEpoch = hoverEpoch;
      const startEpoch = dragSelectionRef.current.startEpoch;
      if (startEpoch === null || !selectionOverlayRef.current) return;

      const fromEpoch = Math.min(startEpoch, hoverEpoch);
      const toEpoch = Math.max(startEpoch, hoverEpoch);
      const fromCoord = chart.timeScale().timeToCoordinate(fromEpoch as UTCTimestamp);
      const toCoord = chart.timeScale().timeToCoordinate(toEpoch as UTCTimestamp);
      if (fromCoord === null || toCoord === null) return;

      dragSelectionRef.current.leftPx = Math.min(fromCoord, toCoord);
      dragSelectionRef.current.rightPx = Math.max(fromCoord, toCoord);
      renderSelectionOverlay(fromEpoch, toEpoch);

      selectionDragChangeRef.current?.({
        fromEpoch,
        toEpoch,
        from: new Date(fromEpoch * 1000).toISOString(),
        to: new Date(toEpoch * 1000).toISOString()
      });
    };
    chart.subscribeCrosshairMove(handleCrosshairMove);

    const setPressedMouseMove = (enabled: boolean) => {
      chart.applyOptions({
        handleScroll: {
          mouseWheel: true,
          pressedMouseMove: enabled,
          horzTouchDrag: true,
          vertTouchDrag: true
        }
      });
    };

    const handlePointerDown = (event: PointerEvent) => {
      if (event.ctrlKey) {
        dragSelectionRef.current.active = false;
        hideSelectionOverlay();
        selectionDragChangeRef.current?.(null);
        return;
      }
      if (!selectionOverlayRef.current) return;
      if (lastHoverEpochRef.current === null) return;
      dragSelectionRef.current.active = true;
      dragSelectionRef.current.startEpoch = lastHoverEpochRef.current;
      dragSelectionRef.current.endEpoch = lastHoverEpochRef.current;
      hideSelectionOverlay();
    };

    const finishDrag = () => {
      if (!dragSelectionRef.current.active) return;
      dragSelectionRef.current.active = false;
      hideSelectionOverlay();
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (!event.ctrlKey || ctrlPressedRef.current) return;
      ctrlPressedRef.current = true;
      setPressedMouseMove(true);
    };

    const handleKeyUp = (event: KeyboardEvent) => {
      if (event.ctrlKey) return;
      ctrlPressedRef.current = false;
      setPressedMouseMove(false);
    };

    const handleWindowBlur = () => {
      ctrlPressedRef.current = false;
      setPressedMouseMove(false);
    };

    containerRef.current.addEventListener("pointerdown", handlePointerDown);
    window.addEventListener("pointerup", finishDrag);
    window.addEventListener("keydown", handleKeyDown);
    window.addEventListener("keyup", handleKeyUp);
    window.addEventListener("blur", handleWindowBlur);

    return () => {
      observer.disconnect();
      chart.timeScale().unsubscribeVisibleTimeRangeChange(handleRangeChange);
      chart.unsubscribeCrosshairMove(handleCrosshairMove);
      containerRef.current?.removeEventListener("pointerdown", handlePointerDown);
      window.removeEventListener("pointerup", finishDrag);
      window.removeEventListener("keydown", handleKeyDown);
      window.removeEventListener("keyup", handleKeyUp);
      window.removeEventListener("blur", handleWindowBlur);
      primarySeriesRef.current = null;
      primaryPlotDataRef.current = [];
      renderedSeriesRef.current = [];
      chart.remove();
      chartRef.current = null;
    };
  }, [height, onVisibleRangeChange, palette.bg, palette.grid, palette.text]);

  useEffect(() => {
    selectionDragChangeRef.current = onSelectionDragChange;
  }, [onSelectionDragChange]);

  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.applyOptions({
      height,
      layout: {
        background: { type: ColorType.Solid, color: palette.bg },
        textColor: palette.text,
        attributionLogo: false
      },
      grid: {
        vertLines: { color: palette.grid },
        horzLines: { color: palette.grid }
      }
    });
  }, [height, palette.bg, palette.grid, palette.text]);

  useEffect(() => {
    if (!chartRef.current) return;
    const chart = chartRef.current;
    for (const row of renderedSeriesRef.current) {
      chart.removeSeries(row);
    }
    renderedSeriesRef.current = [];
    primarySeriesRef.current = null;
    primaryPlotDataRef.current = [];
    selectionAreaPathRef.current?.setAttribute("d", "");
    selectionLinePathRef.current?.setAttribute("d", "");
    if (selectionOverlayRef.current) {
      selectionOverlayRef.current.style.opacity = "0";
    }

    for (let idx = 0; idx < series.length; idx += 1) {
      const row = series[idx];
      const color = row.color ?? "#ff8b1a";
      const isPrimary = idx === 0;

      if (chartStyle === "candles" && isPrimary) {
        const candleData = toCandlestickData(row.points);
        if (candleData.length > 0) {
          const candle = chart.addCandlestickSeries({
            upColor: "#2ec4b6",
            downColor: "#f45d48",
            borderVisible: false,
            wickUpColor: "#2ec4b6",
            wickDownColor: "#f45d48",
            lastValueVisible: true,
            priceLineVisible: true
          });
          candle.setData(candleData);
          primarySeriesRef.current = candle;
          primaryPlotDataRef.current = candleData.map((point) => ({
            time: Number(point.time),
            value: point.close
          }));
          renderedSeriesRef.current.push(candle);
          continue;
        }
      }

      if (chartStyle === "area" && isPrimary) {
        const areaData = toAreaData(row.points);
        const area = chart.addAreaSeries({
          title: "",
          lineWidth: 2,
          lineColor: color,
          topColor: withAlpha(row.fillColor ?? "#2f7df6", 0.34),
          bottomColor: withAlpha(row.fillColor ?? "#2f7df6", 0.02),
          crosshairMarkerVisible: true,
          lastValueVisible: true,
          priceLineVisible: true
        });
        area.setData(areaData);
        primarySeriesRef.current = area;
        primaryPlotDataRef.current = areaData.map((point) => ({
          time: Number(point.time),
          value: point.value
        }));
        renderedSeriesRef.current.push(area);
        continue;
      }

      const lineData = toLineData(row.points);
      const line = chart.addLineSeries({
        title: "",
        lineWidth: 2,
        color,
        lineStyle: row.style === "dotted" ? LineStyle.Dotted : LineStyle.Solid,
        crosshairMarkerVisible: true,
        lastValueVisible: true,
        priceLineVisible: true
      });
      line.setData(lineData);
      if (isPrimary) {
        primarySeriesRef.current = line;
        primaryPlotDataRef.current = lineData.map((point) => ({
          time: Number(point.time),
          value: point.value
        }));
      }
      renderedSeriesRef.current.push(line);
    }
  }, [chartStyle, series]);

  useEffect(() => {
    if (!chartRef.current) return;
    const allEpochs: number[] = [];
    for (const row of series) {
      for (const point of row.points) {
        if (point.value === null || !Number.isFinite(point.value)) continue;
        const epoch = Math.floor(new Date(point.ts).getTime() / 1000);
        if (!Number.isFinite(epoch) || epoch <= 0) continue;
        allEpochs.push(epoch);
      }
    }
    if (allEpochs.length === 0) return;
    const minEpoch = Math.min(...allEpochs);
    const maxEpoch = Math.max(...allEpochs);
    const fromEpoch = Math.max(minEpoch, maxEpoch - initialVisibleDays * 24 * 60 * 60);
    chartRef.current.timeScale().setVisibleRange({
      from: fromEpoch as UTCTimestamp,
      to: maxEpoch as UTCTimestamp
    });
  }, [focusToken, initialVisibleDays, series]);

  return (
    <div style={{ width: "100%", height, position: "relative" }}>
      <div ref={containerRef} style={{ width: "100%", height }} />
      <svg ref={selectionOverlayRef} className="graph-drag-selection-overlay" aria-hidden="true">
        <path
          ref={selectionAreaPathRef}
          className="graph-drag-selection-area"
          style={{ fill: withAlpha(series[0]?.color ?? "#2f7df6", 0.28) }}
        />
        <path
          ref={selectionLinePathRef}
          className="graph-drag-selection-line"
          style={{ stroke: series[0]?.color ?? "#2f7df6" }}
        />
      </svg>
    </div>
  );
}
