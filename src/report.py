import json
import time
from pathlib import Path
from typing import Dict, Optional

import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.ticker import FuncFormatter

from .config import Config
from .stats import StatsResult


def save_plots(stats: StatsResult, config: Config) -> None:
    if stats.equity_curve.empty:
        return
    config.output_dir.mkdir(parents=True, exist_ok=True)
    eq = stats.equity_curve
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(eq["Date"], eq["NAV"])
    ax.set_title("Equity Curve (NAV)")
    ax.set_xlabel("Date")
    ax.set_ylabel("NAV")
    ax.grid(True, linestyle="--", alpha=0.5)
    ax.ticklabel_format(style="plain", axis="y", useOffset=False)
    ax.yaxis.set_major_formatter(FuncFormatter(lambda y, _: f"{y:.4f}"))
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(config.equity_curve_png, dpi=150)
    plt.close(fig)

    if stats.drawdown.empty:
        return
    fig2, ax2 = plt.subplots(figsize=(8, 3))
    dd_pct = stats.drawdown.copy()
    dd_pct["DrawdownPct"] = dd_pct["Drawdown"] * 100.0
    ax2.plot(dd_pct["Date"], dd_pct["DrawdownPct"])
    ax2.set_title("Drawdown (%)")
    ax2.set_xlabel("Date")
    ax2.set_ylabel("Drawdown %")
    ax2.grid(True, linestyle="--", alpha=0.5)
    ax2.ticklabel_format(style="plain", axis="y", useOffset=False)
    fig2.autofmt_xdate()
    fig2.tight_layout()
    fig2.savefig(config.drawdown_png, dpi=150)
    plt.close(fig2)

    # Optional NAV delta (bps) plot
    if not stats.equity_curve.empty:
        nav = stats.equity_curve["NAV"]
        nav_bps = (nav - 100.0) * 10000.0
        fig3, ax3 = plt.subplots(figsize=(8, 3))
        ax3.plot(stats.equity_curve["Date"], nav_bps)
        ax3.set_title("NAV Delta (bps)")
        ax3.set_xlabel("Date")
        ax3.set_ylabel("bps")
        ax3.grid(True, linestyle="--", alpha=0.5)
        ax3.ticklabel_format(style="plain", axis="y", useOffset=False)
        fig3.autofmt_xdate()
        fig3.tight_layout()
        nav_delta_path = config.output_dir / "nav_delta_bps.png"
        fig3.savefig(nav_delta_path, dpi=150)
        plt.close(fig3)


def write_csvs(stats: StatsResult, config: Config) -> None:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    if not stats.equity_curve.empty:
        stats.equity_curve.to_csv(config.equity_curve_csv, index=False)
    if not stats.monthly.empty:
        stats.monthly.to_csv(config.monthly_pnl_csv, index=False)
    if not stats.drawdown.empty:
        stats.drawdown.to_csv(config.drawdown_csv, index=False)


def _write_stats_sheet(writer, stats: StatsResult, timings: Dict[str, float]) -> None:
    sheet = "Stats"
    summary_items = [(k, v) for k, v in stats.summary.items()]
    summary_df = pd.DataFrame(summary_items, columns=["Metric", "Value"])
    summary_df.to_excel(writer, sheet_name=sheet, index=False, startrow=0)
    row = len(summary_df) + 2

    if stats.win_loss:
        win_loss_rows = []
        for leg, vals in stats.win_loss.items():
            row_dict = {"Bucket": leg}
            row_dict.update(vals)
            win_loss_rows.append(row_dict)
        pd.DataFrame(win_loss_rows).to_excel(writer, sheet_name=sheet, index=False, startrow=row)
        row += len(win_loss_rows) + 2

    if stats.expiry_split:
        exp_rows = []
        for bucket, vals in stats.expiry_split.items():
            row_dict = {"Bucket": bucket}
            row_dict.update(vals)
            exp_rows.append(row_dict)
        pd.DataFrame(exp_rows).to_excel(writer, sheet_name=sheet, index=False, startrow=row)
        row += len(exp_rows) + 2

    pd.DataFrame(list(timings.items()), columns=["Stage", "Seconds"]).to_excel(
        writer, sheet_name=sheet, index=False, startrow=row
    )
    row += len(timings) + 2

    if not stats.equity_curve.empty:
        stats.equity_curve.to_excel(writer, sheet_name=sheet, index=False, startrow=row)
        row += len(stats.equity_curve) + 2
    if not stats.monthly.empty:
        stats.monthly.to_excel(writer, sheet_name=sheet, index=False, startrow=row)
        row += len(stats.monthly) + 2
    if not stats.drawdown.empty:
        stats.drawdown.to_excel(writer, sheet_name=sheet, index=False, startrow=row)


def _write_guide_sheet(writer, guide_text: Dict[str, str]) -> None:
    guide_rows = [(k, v) for k, v in guide_text.items()]
    pd.DataFrame(guide_rows, columns=["Item", "Details"]).to_excel(writer, sheet_name="Guide", index=False)


def write_excel(
    trades: pd.DataFrame,
    stats: StatsResult,
    config: Config,
    guide_text: Dict[str, str],
    timings_obj,
    report_start: float,
) -> None:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    # Ensure report_seconds includes everything up to and including Excel writing
    with pd.ExcelWriter(config.excel_path, engine="xlsxwriter") as writer:
        _write_guide_sheet(writer, guide_text)
        trades.to_excel(writer, sheet_name="Tradesheet", index=False)
        # Update timings now that plots/CSVs/tradesheet are written, before stats table
        timings_obj.report_seconds = time.perf_counter() - report_start
        timings_dict = timings_obj.as_dict()
        _write_stats_sheet(writer, stats, timings_dict)


def write_runtime_json(timings: Dict[str, float], config: Config) -> None:
    config.output_dir.mkdir(parents=True, exist_ok=True)
    with config.runtime_json.open("w", encoding="utf-8") as f:
        json.dump(timings, f, indent=2)
