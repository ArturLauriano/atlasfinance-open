from __future__ import annotations

import tempfile
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from fpdf import FPDF

from app.schemas.contracts import SimulatorPdfExportRequest
from app.services.analytics_service import run_simulator_ft
from app.services.pandas_freq import month_end_freq


_MONTH_END_FREQ = month_end_freq()
_PDF_PLOT_DPI = 132
_PDF_TABLE_DPI = 118


def _series_to_pandas(points: list[object], name: str) -> pd.Series:
    rows: list[tuple[pd.Timestamp, float]] = []
    for item in points:
        date = getattr(item, "date", None)
        value = getattr(item, "value", None)
        if date is None or value is None:
            continue
        rows.append((pd.Timestamp(date), float(value)))
    if not rows:
        return pd.Series(dtype=float, name=name)
    df = pd.DataFrame(rows, columns=["Date", name]).set_index("Date").sort_index()
    return df[name]


def _multi_series_to_frame(points: list[object]) -> pd.DataFrame:
    rows: list[dict[str, object]] = []
    for item in points:
        date = getattr(item, "date", None)
        values = getattr(item, "values", None)
        if date is None or not isinstance(values, dict):
            continue
        row: dict[str, object] = {"Date": pd.Timestamp(date)}
        row.update(values)
        rows.append(row)
    if not rows:
        return pd.DataFrame()
    frame = pd.DataFrame(rows).set_index("Date").sort_index()
    return frame


def _corr_to_frame(corr: object | None) -> pd.DataFrame:
    if corr is None:
        return pd.DataFrame()
    labels = getattr(corr, "labels", []) or []
    values = getattr(corr, "values", []) or []
    if not labels or not values:
        return pd.DataFrame()
    frame = pd.DataFrame(values, index=labels, columns=labels)
    return frame


def _unique_labels(labels: list[str]) -> list[str]:
    seen: dict[str, int] = {}
    out: list[str] = []
    for label in labels:
        if label not in seen:
            seen[label] = 1
            out.append(label)
        else:
            seen[label] += 1
            out.append(f"{label} ({seen[label]})")
    return out


def _short_label(text: str, max_len: int = 26) -> str:
    value = str(text or "").strip()
    if len(value) <= max_len:
        return value
    return value[: max_len - 3].rstrip() + "..."


def _save_plot(fig: plt.Figure, path: Path, *, dpi: int = _PDF_PLOT_DPI) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=dpi)
    plt.close(fig)


def _table_image(
    df: pd.DataFrame,
    path: Path,
    title: str,
    font_size: int = 8,
    header_color: str = "#1f4e79",
    row_alt_color: str = "#f3f6fa",
    figsize: tuple[float, float] | None = None,
    show_index: bool = True,
    wrap_chars: int | None = None,
    title_pad: int = 18,
    top_margin: float = 0.86,
) -> None:
    df_display = pd.DataFrame(df).copy()
    if df_display.empty:
        df_display = pd.DataFrame({"Info": ["Sem dados"]})
        show_index = False
    if wrap_chars:
        df_display = df_display.apply(lambda col: col.map(lambda x: textwrap.fill(str(x), wrap_chars)))

    row_line_counts = []
    for row in df_display.values:
        line_count = 1
        for cell in row:
            line_count = max(line_count, str(cell).count("\n") + 1)
        row_line_counts.append(line_count)
    max_lines = max(row_line_counts) if row_line_counts else 1

    if figsize is None:
        rows = max(3, len(df_display) + 1)
        height = 0.6 + 0.35 * rows + 0.25 * (max_lines - 1)
        figsize = (10, height)

    fig, ax = plt.subplots(figsize=figsize)
    ax.axis("off")
    ax.set_title(title, fontweight="bold", color=header_color, pad=title_pad)
    table = ax.table(
        cellText=df_display.values,
        colLabels=df_display.columns,
        rowLabels=df_display.index if show_index else None,
        loc="center",
        cellLoc="center",
    )
    if "Retorno Anual" in df_display.columns:
        annual_col = list(df_display.columns).index("Retorno Anual")
        for row_idx in range(0, len(df_display) + 1):
            cell_key = (row_idx, annual_col)
            if cell_key not in table.get_celld():
                continue
            cell = table[cell_key]
            cell.set_width(cell.get_width() * 1.12)
    table.auto_set_font_size(False)
    table.set_fontsize(font_size)
    table.scale(1, 1.2 + 0.35 * (max_lines - 1))

    for i, line_count in enumerate(row_line_counts, start=1):
        for j in range(len(df_display.columns)):
            cell = table[(i, j)]
            cell.set_height(cell.get_height() * (1 + 0.35 * (line_count - 1)))
    fig.subplots_adjust(top=top_margin)

    for (row, col), cell in table.get_celld().items():
        if row == 0:
            cell.set_facecolor(header_color)
            cell.set_text_props(color="white", weight="bold")
        elif row % 2 == 0:
            cell.set_facecolor(row_alt_color)
    _save_plot(fig, path, dpi=_PDF_TABLE_DPI)


def _draw_corr_heatmap(corr: pd.DataFrame, title: str, output_path: Path) -> None:
    fig, ax = plt.subplots(figsize=(6.2, 4.2))
    if corr.empty:
        ax.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax.set_title(title)
        ax.axis("off")
        _save_plot(fig, output_path, dpi=_PDF_TABLE_DPI)
        return

    corr_values = corr.values.astype(float)
    vmin = float(np.nanmin(corr_values))
    vmax = float(np.nanmax(corr_values))
    if np.isclose(vmin, vmax):
        vmin -= 0.01
        vmax += 0.01
    cax = ax.imshow(corr_values, cmap="RdYlGn", vmin=vmin, vmax=vmax)
    fig.colorbar(cax, ax=ax, fraction=0.046, pad=0.04)
    ax.set_xticks(range(len(corr.columns)))
    ax.set_yticks(range(len(corr.index)))
    ax.set_xticklabels(corr.columns, rotation=45, ha="right", fontsize=8)
    ax.set_yticklabels(corr.index, fontsize=8)
    ax.set_title(title)
    for i in range(len(corr.index)):
        for j in range(len(corr.columns)):
            value = corr.iloc[i, j]
            if pd.notna(value):
                ax.text(j, i, f"{float(value):.2f}", ha="center", va="center", fontsize=7)
    _save_plot(fig, output_path, dpi=_PDF_TABLE_DPI)


def _monthly_table_from_cells(cells: list[object]) -> pd.DataFrame:
    if not cells:
        return pd.DataFrame()
    months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    years = sorted({int(getattr(cell, "year", 0)) for cell in cells})
    frame = pd.DataFrame(index=years, columns=months, dtype=float)
    for cell in cells:
        year = int(getattr(cell, "year", 0))
        month = str(getattr(cell, "month", ""))
        value = getattr(cell, "value", None)
        if year in frame.index and month in frame.columns:
            frame.loc[year, month] = value
    return frame


def _annual_table_from_rows(rows: list[object]) -> pd.DataFrame:
    if not rows:
        return pd.DataFrame()
    years = [int(getattr(row, "year", 0)) for row in rows]
    values = [getattr(row, "value", None) for row in rows]
    return pd.DataFrame({"Year": years, "Return": values})


def _append_annual_return_column(monthly_table: pd.DataFrame, annual_rows: list[object]) -> pd.DataFrame:
    if monthly_table.empty:
        return monthly_table
    annual_by_year: dict[int, float | None] = {}
    for row in annual_rows:
        year = int(getattr(row, "year", 0))
        value = getattr(row, "value", None)
        if year:
            annual_by_year[year] = value
    frame = monthly_table.copy()
    frame["Retorno Anual"] = [annual_by_year.get(int(year), np.nan) for year in frame.index]
    return frame


def _trailing_table_from_map(trailing: dict[str, float | None]) -> pd.DataFrame:
    rows = [{"Janela": key, "Retorno anualizado": value} for key, value in trailing.items()]
    return pd.DataFrame(rows)


def generate_simulator_pdf(payload: SimulatorPdfExportRequest) -> bytes:
    result = run_simulator_ft(payload)
    portfolio_name = str(payload.portfolio_name or "Carteira")

    portfolio_series = _series_to_pandas(result.series, name="Portfolio")
    drawdown_series = _series_to_pandas(result.drawdown_series, name="Drawdown")
    perf_frame = _multi_series_to_frame(result.performance_base100)
    corr_monthly = _corr_to_frame(result.correlation_monthly)
    corr_annual = _corr_to_frame(result.correlation_annual)

    monthly_table = _monthly_table_from_cells(result.monthly_returns)
    annual_table = _annual_table_from_rows(result.annual_returns)
    trailing_table = _trailing_table_from_map(result.trailing_returns)
    monthly_table = _append_annual_return_column(monthly_table, result.annual_returns)

    with tempfile.TemporaryDirectory(prefix="sim_pdf_") as temp_dir:
        temp_path = Path(temp_dir)

        info_df = pd.DataFrame(
            {
                "Field": [
                    "Start date",
                    "Initial value",
                    "Rebalance monthly",
                    "CAGR",
                    "Vol annual",
                    "Max drawdown",
                ],
                "Value": [
                    str(payload.start_date),
                    f"{payload.initial_value:.2f}",
                    "Yes" if payload.rebalance_monthly else "No",
                    f"{result.metrics.cagr * 100:.2f}%",
                    f"{result.metrics.vol_annual * 100:.2f}%",
                    f"{result.metrics.drawdown_min * 100:.2f}%",
                ],
            }
        )
        info_img = temp_path / "info.png"
        _table_image(info_df, info_img, "Simulation summary", font_size=9, show_index=False)

        alloc_rows: list[dict[str, object]] = []
        for idx, link in enumerate(result.links):
            weight = None
            if idx < len(result.allocations_by_asset):
                weight = result.allocations_by_asset[idx].weight
            alloc_rows.append(
                {
                    "Asset": link.asset,
                    "Identifier": link.identifier,
                    "Class": link.category or "",
                    "Weight_%": "" if weight is None else f"{weight * 100:.2f}%",
                }
            )
        alloc_df = pd.DataFrame(alloc_rows)
        alloc_img = temp_path / "allocation.png"
        if not alloc_df.empty:
            _table_image(alloc_df, alloc_img, "Allocation", font_size=8, show_index=False, wrap_chars=28)

        img_portfolio = temp_path / "portfolio.png"
        fig1, ax1 = plt.subplots(figsize=(8, 3))
        if not portfolio_series.empty:
            portfolio_series.plot(ax=ax1, color="#1f77b4")
        else:
            ax1.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax1.set_title("Evolucao da carteira")
        ax1.set_ylabel("Valor")
        ax1.grid(alpha=0.25)
        _save_plot(fig1, img_portfolio)

        img_drawdown = temp_path / "drawdown.png"
        fig2, ax2 = plt.subplots(figsize=(8, 3))
        if not drawdown_series.empty:
            (drawdown_series * 100).plot(ax=ax2, color="#d62728")
        else:
            ax2.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax2.set_title("Drawdown (%)")
        ax2.set_ylabel("%")
        ax2.grid(alpha=0.25)
        _save_plot(fig2, img_drawdown)

        img_monthly = temp_path / "monthly.png"
        fig3, ax3 = plt.subplots(figsize=(8, 3))
        monthly_returns = portfolio_series.resample(_MONTH_END_FREQ).last().pct_change().dropna() * 100
        if not monthly_returns.empty:
            ax3.bar(range(len(monthly_returns)), monthly_returns.values, color="#2ca02c")
            year_ticks = []
            year_labels = []
            for i, dt in enumerate(monthly_returns.index):
                if dt.month == 1:
                    year_ticks.append(i)
                    year_labels.append(str(dt.year))
            ax3.set_xticks(year_ticks)
            ax3.set_xticklabels(year_labels, rotation=0, fontsize=8)
        else:
            ax3.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax3.set_title("Retornos mensais (%)")
        ax3.set_ylabel("%")
        ax3.grid(axis="y", linestyle="--", alpha=0.4)
        _save_plot(fig3, img_monthly)

        img_perf = temp_path / "perf_base100.png"
        fig4, ax4 = plt.subplots(figsize=(8, 3))
        if not perf_frame.empty:
            perf_labels = _unique_labels([_short_label(str(c), 28) for c in perf_frame.columns])
            perf_frame_plot = perf_frame.copy()
            perf_frame_plot.columns = perf_labels
            perf_frame_plot.plot(ax=ax4)
        else:
            ax4.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax4.set_title("Desempenho relativo (base 100)")
        ax4.set_ylabel("Base 100")
        ax4.grid(alpha=0.25)
        _save_plot(fig4, img_perf)

        img_corr_m = temp_path / "corr_monthly.png"
        if not corr_monthly.empty:
            corr_labels = _unique_labels([_short_label(str(c), 18) for c in corr_monthly.columns])
            corr_monthly = corr_monthly.copy()
            corr_monthly.columns = corr_labels
            corr_monthly.index = corr_labels
        _draw_corr_heatmap(corr_monthly, "Correlacao mensal", img_corr_m)

        img_corr_y = temp_path / "corr_annual.png"
        if not corr_annual.empty:
            corr_labels_y = _unique_labels([_short_label(str(c), 18) for c in corr_annual.columns])
            corr_annual = corr_annual.copy()
            corr_annual.columns = corr_labels_y
            corr_annual.index = corr_labels_y
        _draw_corr_heatmap(corr_annual, "Correlacao anual", img_corr_y)

        img_pie_asset = temp_path / "pie_asset.png"
        fig5, ax5 = plt.subplots(figsize=(4.4, 3.2))
        if result.allocations_by_asset:
            labels = _unique_labels([_short_label(row.label, 22) for row in result.allocations_by_asset])
            values = [row.weight for row in result.allocations_by_asset]
            ax5.pie(values, labels=labels, autopct="%.1f%%")
        else:
            ax5.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax5.set_title("Alocacao por ativo")
        _save_plot(fig5, img_pie_asset)

        img_pie_class = temp_path / "pie_class.png"
        fig6, ax6 = plt.subplots(figsize=(4.4, 3.2))
        if result.allocations_by_class:
            labels = _unique_labels([_short_label(row.label, 22) for row in result.allocations_by_class])
            values = [row.weight for row in result.allocations_by_class]
            ax6.pie(values, labels=labels, autopct="%.1f%%")
        else:
            ax6.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax6.set_title("Alocacao por classe")
        _save_plot(fig6, img_pie_class)

        monthly_table_img = temp_path / "table_monthly.png"
        if not monthly_table.empty:
            monthly_table_pct = (monthly_table * 100).round(2).fillna("")
        else:
            monthly_table_pct = pd.DataFrame()
        _table_image(monthly_table_pct, monthly_table_img, "Retorno mensal (%)", font_size=7, title_pad=16)

        annual_table_img = temp_path / "table_annual.png"
        annual_df = annual_table.copy()
        if not annual_df.empty:
            annual_df["Return"] = annual_df["Return"].apply(lambda v: "" if v is None or pd.isna(v) else f"{v * 100:.2f}")
        _table_image(annual_df, annual_table_img, "Retorno anual (%)", font_size=9, show_index=False)

        trailing_table_img = temp_path / "table_trailing.png"
        trailing_df = trailing_table.copy()
        if not trailing_df.empty:
            trailing_df["Retorno anualizado"] = trailing_df["Retorno anualizado"].apply(
                lambda v: "" if v is None or pd.isna(v) else f"{v * 100:.2f}"
            )
        _table_image(trailing_df, trailing_table_img, "Retorno anualizado (%)", font_size=9, show_index=False)

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=10)

        pdf.add_page()
        pdf.set_fill_color(32, 80, 129)
        pdf.rect(0, 0, 210, 20, "F")
        pdf.set_font("Helvetica", style="B", size=16)
        pdf.set_text_color(255, 255, 255)
        pdf.cell(0, 12, f"Relatorio - {portfolio_name}", ln=True)
        pdf.set_text_color(0, 0, 0)

        pdf.image(str(info_img), x=10, w=110)
        if alloc_df is not None and not alloc_df.empty:
            pdf.ln(4)
            pdf.image(str(alloc_img), x=10, w=190)
        pdf.ln(4)
        pdf.image(str(img_portfolio), w=190)
        pdf.ln(2)
        pdf.image(str(img_drawdown), w=190)

        pdf.add_page()
        pdf.set_font("Helvetica", style="B", size=12)
        pdf.cell(0, 8, "Graficos", ln=True)
        pdf.image(str(img_monthly), w=190)
        pdf.ln(2)
        pdf.image(str(img_perf), w=190)
        pdf.ln(2)
        pdf.image(str(img_corr_m), w=135)
        pdf.ln(2)
        pdf.image(str(img_corr_y), w=135)

        pdf.add_page()
        pdf.set_font("Helvetica", style="B", size=12)
        pdf.cell(0, 8, "Tabelas", ln=True)
        pdf.image(str(monthly_table_img), w=190)
        pdf.ln(2)
        pdf.image(str(annual_table_img), w=190)
        pdf.ln(2)
        pdf.image(str(trailing_table_img), w=190)

        y_pos = pdf.get_y() + 4
        pdf.image(str(img_pie_asset), x=10, y=y_pos, w=90)
        pdf.image(str(img_pie_class), x=110, y=y_pos, w=90)

        output = pdf.output(dest="S")
        if isinstance(output, str):
            return output.encode("latin-1")
        return bytes(output)


def generate_simulator_pdf_light(payload: SimulatorPdfExportRequest) -> bytes:
    result = run_simulator_ft(payload)
    portfolio_name = str(payload.portfolio_name or "Carteira")

    header_color = "#d46b00"
    row_alt_color = "#f5f7fb"
    grid_color = "#d6dce7"

    portfolio_series = _series_to_pandas(result.series, name="Portfolio")
    drawdown_series = _series_to_pandas(result.drawdown_series, name="Drawdown")
    perf_frame = _multi_series_to_frame(result.performance_base100)
    corr_monthly = _corr_to_frame(result.correlation_monthly)
    corr_annual = _corr_to_frame(result.correlation_annual)

    monthly_table = _monthly_table_from_cells(result.monthly_returns)
    annual_table = _annual_table_from_rows(result.annual_returns)
    trailing_table = _trailing_table_from_map(result.trailing_returns)
    monthly_table = _append_annual_return_column(monthly_table, result.annual_returns)

    with tempfile.TemporaryDirectory(prefix="sim_pdf_light_") as temp_dir:
        temp_path = Path(temp_dir)

        info_df = pd.DataFrame(
            {
                "Field": [
                    "Start date",
                    "Initial value",
                    "Rebalance monthly",
                    "CAGR",
                    "Vol annual",
                    "Max drawdown",
                ],
                "Value": [
                    str(payload.start_date),
                    f"{payload.initial_value:.2f}",
                    "Yes" if payload.rebalance_monthly else "No",
                    f"{result.metrics.cagr * 100:.2f}%",
                    f"{result.metrics.vol_annual * 100:.2f}%",
                    f"{result.metrics.drawdown_min * 100:.2f}%",
                ],
            }
        )
        info_img = temp_path / "info.png"
        _table_image(info_df, info_img, "Simulation summary", font_size=9, show_index=False, header_color=header_color, row_alt_color=row_alt_color)

        alloc_rows: list[dict[str, object]] = []
        for idx, link in enumerate(result.links):
            weight = None
            if idx < len(result.allocations_by_asset):
                weight = result.allocations_by_asset[idx].weight
            alloc_rows.append(
                {
                    "Asset": link.asset,
                    "Identifier": link.identifier,
                    "Class": link.category or "",
                    "Weight_%": "" if weight is None else f"{weight * 100:.2f}%",
                }
            )
        alloc_df = pd.DataFrame(alloc_rows)
        alloc_img = temp_path / "allocation.png"
        if not alloc_df.empty:
            _table_image(
                alloc_df,
                alloc_img,
                "Allocation",
                font_size=8,
                show_index=False,
                wrap_chars=28,
                header_color=header_color,
                row_alt_color=row_alt_color,
            )

        img_portfolio = temp_path / "portfolio.png"
        fig1, ax1 = plt.subplots(figsize=(8, 3))
        fig1.patch.set_facecolor("white")
        ax1.set_facecolor("white")
        if not portfolio_series.empty:
            portfolio_series.plot(ax=ax1, color=header_color)
        else:
            ax1.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax1.set_title("Evolucao da carteira")
        ax1.set_ylabel("Valor")
        ax1.grid(alpha=0.25, color=grid_color)
        _save_plot(fig1, img_portfolio)

        img_drawdown = temp_path / "drawdown.png"
        fig2, ax2 = plt.subplots(figsize=(8, 3))
        fig2.patch.set_facecolor("white")
        ax2.set_facecolor("white")
        if not drawdown_series.empty:
            (drawdown_series * 100).plot(ax=ax2, color="#b42318")
        else:
            ax2.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax2.set_title("Drawdown (%)")
        ax2.set_ylabel("%")
        ax2.grid(alpha=0.25, color=grid_color)
        _save_plot(fig2, img_drawdown)

        img_monthly = temp_path / "monthly.png"
        fig3, ax3 = plt.subplots(figsize=(8, 3))
        fig3.patch.set_facecolor("white")
        ax3.set_facecolor("white")
        monthly_returns = portfolio_series.resample(_MONTH_END_FREQ).last().pct_change().dropna() * 100
        if not monthly_returns.empty:
            colors = ["#2ec4b6" if value >= 0 else "#f45d48" for value in monthly_returns.values]
            ax3.bar(range(len(monthly_returns)), monthly_returns.values, color=colors)
            year_ticks = []
            year_labels = []
            for i, dt in enumerate(monthly_returns.index):
                if dt.month == 1:
                    year_ticks.append(i)
                    year_labels.append(str(dt.year))
            ax3.set_xticks(year_ticks)
            ax3.set_xticklabels(year_labels, rotation=0, fontsize=8)
        else:
            ax3.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax3.set_title("Retornos mensais (%)")
        ax3.set_ylabel("%")
        ax3.grid(axis="y", linestyle="--", alpha=0.4, color=grid_color)
        _save_plot(fig3, img_monthly)

        img_dist = temp_path / "returns_hist.png"
        fig7, ax7 = plt.subplots(figsize=(4.4, 3.2))
        fig7.patch.set_facecolor("white")
        ax7.set_facecolor("white")
        if not monthly_returns.empty:
            ax7.hist(monthly_returns.values, bins=20, color=header_color, alpha=0.8)
        else:
            ax7.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax7.set_title("Distribuicao de retornos")
        ax7.set_ylabel("Frequencia")
        ax7.grid(axis="y", linestyle="--", alpha=0.35, color=grid_color)
        _save_plot(fig7, img_dist)

        img_norm = temp_path / "returns_norm.png"
        fig8, ax8 = plt.subplots(figsize=(4.4, 3.2))
        fig8.patch.set_facecolor("white")
        ax8.set_facecolor("white")
        if not monthly_returns.empty:
            mean = float(monthly_returns.mean())
            std = float(monthly_returns.std())
            if std > 0:
                x = np.linspace(mean - 4 * std, mean + 4 * std, 200)
                y = (1 / (std * np.sqrt(2 * np.pi))) * np.exp(-0.5 * ((x - mean) / std) ** 2)
                ax8.plot(x, y, color="#2ec4b6")
                ax8.fill_between(x, y, color="#2ec4b6", alpha=0.25)
        else:
            ax8.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax8.set_title("Distribuicao normal")
        ax8.set_ylabel("Densidade")
        ax8.grid(axis="y", linestyle="--", alpha=0.35, color=grid_color)
        _save_plot(fig8, img_norm)

        img_perf = temp_path / "perf_base100.png"
        fig4, ax4 = plt.subplots(figsize=(8, 3))
        fig4.patch.set_facecolor("white")
        ax4.set_facecolor("white")
        if not perf_frame.empty:
            perf_labels = _unique_labels([_short_label(str(c), 28) for c in perf_frame.columns])
            perf_frame_plot = perf_frame.copy()
            perf_frame_plot.columns = perf_labels
            perf_frame_plot.plot(ax=ax4)
        else:
            ax4.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax4.set_title("Desempenho relativo (base 100)")
        ax4.set_ylabel("Base 100")
        ax4.grid(alpha=0.25, color=grid_color)
        _save_plot(fig4, img_perf)

        img_corr_m = temp_path / "corr_monthly.png"
        if not corr_monthly.empty:
            corr_labels = _unique_labels([_short_label(str(c), 18) for c in corr_monthly.columns])
            corr_monthly = corr_monthly.copy()
            corr_monthly.columns = corr_labels
            corr_monthly.index = corr_labels
        _draw_corr_heatmap(corr_monthly, "Correlacao mensal", img_corr_m)

        img_corr_y = temp_path / "corr_annual.png"
        if not corr_annual.empty:
            corr_labels_y = _unique_labels([_short_label(str(c), 18) for c in corr_annual.columns])
            corr_annual = corr_annual.copy()
            corr_annual.columns = corr_labels_y
            corr_annual.index = corr_labels_y
        _draw_corr_heatmap(corr_annual, "Correlacao anual", img_corr_y)

        img_pie_asset = temp_path / "pie_asset.png"
        fig5, ax5 = plt.subplots(figsize=(4.4, 3.2))
        fig5.patch.set_facecolor("white")
        ax5.set_facecolor("white")
        if result.allocations_by_asset:
            labels = _unique_labels([_short_label(row.label, 22) for row in result.allocations_by_asset])
            values = [row.weight for row in result.allocations_by_asset]
            ax5.pie(values, labels=labels, autopct="%.1f%%")
        else:
            ax5.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax5.set_title("Alocacao por ativo")
        _save_plot(fig5, img_pie_asset)

        img_pie_class = temp_path / "pie_class.png"
        fig6, ax6 = plt.subplots(figsize=(4.4, 3.2))
        fig6.patch.set_facecolor("white")
        ax6.set_facecolor("white")
        if result.allocations_by_class:
            labels = _unique_labels([_short_label(row.label, 22) for row in result.allocations_by_class])
            values = [row.weight for row in result.allocations_by_class]
            ax6.pie(values, labels=labels, autopct="%.1f%%")
        else:
            ax6.text(0.5, 0.5, "Sem dados", ha="center", va="center")
        ax6.set_title("Alocacao por classe")
        _save_plot(fig6, img_pie_class)

        monthly_table_img = temp_path / "table_monthly.png"
        if not monthly_table.empty:
            monthly_table_pct = (monthly_table * 100).round(2).fillna("")
        else:
            monthly_table_pct = pd.DataFrame()
        _table_image(
            monthly_table_pct,
            monthly_table_img,
            "Retorno mensal (%)",
            font_size=7,
            title_pad=16,
            header_color=header_color,
            row_alt_color=row_alt_color,
        )

        annual_table_img = temp_path / "table_annual.png"
        annual_df = annual_table.copy()
        if not annual_df.empty:
            annual_df["Return"] = annual_df["Return"].apply(lambda v: "" if v is None or pd.isna(v) else f"{v * 100:.2f}")
        _table_image(
            annual_df,
            annual_table_img,
            "Retorno anual (%)",
            font_size=9,
            show_index=False,
            header_color=header_color,
            row_alt_color=row_alt_color,
        )

        trailing_table_img = temp_path / "table_trailing.png"
        trailing_df = trailing_table.copy()
        if not trailing_df.empty:
            trailing_df["Retorno anualizado"] = trailing_df["Retorno anualizado"].apply(
                lambda v: "" if v is None or pd.isna(v) else f"{v * 100:.2f}"
            )
        _table_image(
            trailing_df,
            trailing_table_img,
            "Retorno anualizado (%)",
            font_size=9,
            show_index=False,
            header_color=header_color,
            row_alt_color=row_alt_color,
        )

        pdf = FPDF()
        pdf.set_auto_page_break(auto=True, margin=12)

        def draw_header(title: str) -> None:
            pdf.set_fill_color(245, 247, 251)
            pdf.rect(0, 0, 210, 18, "F")
            pdf.set_draw_color(214, 220, 231)
            pdf.line(0, 18, 210, 18)
            pdf.set_font("Helvetica", style="B", size=14)
            pdf.set_text_color(14, 23, 38)
            pdf.set_xy(10, 4)
            pdf.cell(0, 10, title)

        def draw_card(x: float, y: float, w: float, h: float, title: str | None = None) -> None:
            pdf.set_fill_color(245, 247, 251)
            pdf.set_draw_color(214, 220, 231)
            pdf.rect(x, y, w, h, "DF")
            if title:
                pdf.set_xy(x + 4, y + 3)
                pdf.set_font("Helvetica", style="B", size=9)
                pdf.set_text_color(14, 23, 38)
                pdf.cell(w - 8, 4, title)

        def draw_metric_card(x: float, y: float, w: float, h: float, label: str, value: str) -> None:
            draw_card(x, y, w, h)
            pdf.set_xy(x + 4, y + 3)
            pdf.set_font("Helvetica", size=8)
            pdf.set_text_color(90, 107, 131)
            pdf.cell(w - 8, 4, label)
            pdf.set_xy(x + 4, y + 9)
            pdf.set_font("Helvetica", style="B", size=11)
            pdf.set_text_color(14, 23, 38)
            pdf.cell(w - 8, 6, value)

        period_end = "-"
        if not portfolio_series.empty:
            period_end = portfolio_series.index.max().strftime("%Y-%m-%d")
        period_text = f"{payload.start_date} a {period_end}"

        pdf.add_page()
        draw_header(f"Relatorio - {portfolio_name}")
        pdf.set_xy(10, 20)
        pdf.set_font("Helvetica", size=9)
        pdf.set_text_color(90, 107, 131)
        pdf.cell(0, 5, f"Periodo: {period_text}")

        metrics = [
            ("CAGR", f"{result.metrics.cagr * 100:.2f}%"),
            ("Vol anual", f"{result.metrics.vol_annual * 100:.2f}%"),
            ("Max drawdown", f"{result.metrics.drawdown_min * 100:.2f}%"),
            ("Valor inicial", f"{payload.initial_value:.2f}"),
            ("Valor final", f"{result.metrics.last_value:.2f}"),
        ]

        margin_x = 10
        gap = 4
        card_w = (190 - 2 * gap) / 3
        card_h = 18
        start_y = 26
        for idx, (label, value) in enumerate(metrics):
            row = idx // 3
            col = idx % 3
            x = margin_x + col * (card_w + gap)
            y = start_y + row * (card_h + gap)
            draw_metric_card(x, y, card_w, card_h, label, value)

        chart_y = start_y + (card_h + gap) * 2 + 6
        draw_card(10, chart_y, 190, 70, "Evolucao da carteira")
        pdf.image(str(img_portfolio), x=12, y=chart_y + 10, w=186, h=56)

        draw_y = chart_y + 70 + 4
        draw_card(10, draw_y, 190, 58, "Drawdown (%)")
        pdf.image(str(img_drawdown), x=12, y=draw_y + 10, w=186, h=44)

        pie_y = draw_y + 58 + 4
        pie_w = (190 - gap) / 2
        draw_card(10, pie_y, pie_w, 48, "Alocacao por ativo")
        pdf.image(str(img_pie_asset), x=12, y=pie_y + 10, w=pie_w - 4, h=34)
        draw_card(10 + pie_w + gap, pie_y, pie_w, 48, "Alocacao por classe")
        pdf.image(str(img_pie_class), x=12 + pie_w + gap, y=pie_y + 10, w=pie_w - 4, h=34)

        pdf.add_page()
        draw_header("Analises")
        y = 24
        draw_card(10, y, 190, 58, "Retornos mensais")
        pdf.image(str(img_monthly), x=12, y=y + 10, w=186, h=44)
        y += 58 + 6

        draw_card(10, y, pie_w, 52, "Distribuicao de retornos")
        pdf.image(str(img_dist), x=12, y=y + 10, w=pie_w - 4, h=36)
        draw_card(10 + pie_w + gap, y, pie_w, 52, "Distribuicao normal")
        pdf.image(str(img_norm), x=12 + pie_w + gap, y=y + 10, w=pie_w - 4, h=36)
        y += 52 + 6

        draw_card(10, y, 190, 58, "Desempenho relativo (base 100)")
        pdf.image(str(img_perf), x=12, y=y + 10, w=186, h=44)
        y += 58 + 6

        draw_card(10, y, pie_w, 48, "Correlacao mensal")
        pdf.image(str(img_corr_m), x=12, y=y + 10, w=pie_w - 4, h=34)
        draw_card(10 + pie_w + gap, y, pie_w, 48, "Correlacao anual")
        pdf.image(str(img_corr_y), x=12 + pie_w + gap, y=y + 10, w=pie_w - 4, h=34)

        pdf.add_page()
        draw_header("Tabelas")
        pdf.set_font("Helvetica", style="B", size=11)
        pdf.set_text_color(14, 23, 38)
        y = 24
        if alloc_df is not None and not alloc_df.empty:
            pdf.set_xy(10, y)
            pdf.cell(0, 6, "Alocacao detalhada")
            y += 6
            pdf.image(str(alloc_img), x=10, y=y, w=190, h=60)
            y += 64

        pdf.set_xy(10, y)
        pdf.cell(0, 6, "Retorno mensal (%)")
        y += 6
        pdf.image(str(monthly_table_img), x=10, y=y, w=190, h=60)
        y += 64

        pdf.set_xy(10, y)
        pdf.cell(0, 6, "Retorno anual (%)")
        y += 6
        pdf.image(str(annual_table_img), x=10, y=y, w=190, h=45)
        y += 49

        pdf.set_xy(10, y)
        pdf.cell(0, 6, "Retorno anualizado (%)")
        y += 6
        pdf.image(str(trailing_table_img), x=10, y=y, w=190, h=40)

        output = pdf.output(dest="S")
        if isinstance(output, str):
            return output.encode("latin-1")
        return bytes(output)
