from dataclasses import dataclass
from typing import Dict, Optional

import numpy as np
import pandas as pd


@dataclass
class StatsResult:
    summary: Dict[str, float]
    win_loss: Dict[str, Dict[str, float]]
    expiry_split: Dict[str, Dict[str, float]]
    equity_curve: pd.DataFrame
    drawdown: pd.DataFrame
    monthly: pd.DataFrame
    daily_pnl: pd.DataFrame


def _cagr(start_capital: float, end_capital: float, days: int) -> float:
    if days <= 0 or start_capital <= 0:
        return 0.0
    return (end_capital / start_capital) ** (252.0 / days) - 1.0


def _max_drawdown(nav: pd.Series) -> float:
    if nav.empty:
        return 0.0
    peak = nav.cummax()
    dd = nav / peak - 1.0
    return dd.min()


def build_equity(trades: pd.DataFrame, start_capital: float) -> pd.DataFrame:
    daily = trades.groupby("EntryDate")["GrossPnL"].sum().sort_index()
    cum = daily.cumsum()
    available = start_capital + cum
    nav = available / start_capital * 100.0
    equity = pd.DataFrame(
        {
            "Date": daily.index,
            "DailyPnL": daily.values,
            "CumulativePnL": cum.values,
            "AvailableCap": available.values,
            "NAV": nav.values,
        }
    )
    return equity


def compute_stats(trades: pd.DataFrame, start_capital: float) -> StatsResult:
    if trades.empty:
        empty_df = pd.DataFrame()
        return StatsResult({}, {}, {}, empty_df, empty_df, empty_df, empty_df)

    trades = trades.copy()
    trades["EntryDate"] = pd.to_datetime(trades["EntryDate"])
    trades["is_expiry"] = trades["EntryDate"].dt.weekday == 2

    equity = build_equity(trades, start_capital)
    equity["Date"] = pd.to_datetime(equity["Date"])
    equity = equity.sort_values("Date")
    nav_series = equity.set_index("Date")["NAV"]

    drawdown_series = nav_series / nav_series.cummax() - 1.0
    drawdown = drawdown_series.reset_index()
    drawdown.columns = ["Date", "Drawdown"]

    monthly_nav = nav_series.resample("ME").last()
    monthly_pct = monthly_nav / monthly_nav.shift(1)
    monthly_pct.iloc[0] = monthly_nav.iloc[0] / 100.0
    monthly_pct = (monthly_pct - 1.0) * 100.0
    monthly = monthly_pct.reset_index()
    monthly.columns = ["Month", "MonthlyPnL%"]

    end_capital = start_capital + equity["CumulativePnL"].iloc[-1]
    cagr = _cagr(start_capital, end_capital, len(equity))
    max_dd = _max_drawdown(nav_series)

    win_loss: Dict[str, Dict[str, float]] = {}
    for leg in ["CE", "PE"]:
        leg_df = trades[trades["Option_Type"] == leg]
        winners = (leg_df["GrossPnL"] > 0).sum()
        total = len(leg_df)
        win_loss[leg] = {
            "Winners": winners,
            "Losers": total - winners,
            "Win%": (winners / total * 100.0) if total else 0.0,
            "Loss%": (1 - winners / total) * 100.0 if total else 0.0,
            "AvgPnL%": leg_df["PnL%"].mean() if not leg_df.empty else 0.0,
        }

    daily_combined = trades.groupby("EntryDate").agg(
        {"GrossPnL": "sum", "EntryValue": "sum", "is_expiry": "first"}
    )
    daily_combined["PnL%"] = daily_combined["GrossPnL"] / daily_combined["EntryValue"] * 100.0
    daily_winners = (daily_combined["GrossPnL"] > 0).sum()
    total_days = len(daily_combined)
    win_loss["Combined"] = {
        "Winners": daily_winners,
        "Losers": total_days - daily_winners,
        "Win%": (daily_winners / total_days * 100.0) if total_days else 0.0,
        "Loss%": (1 - daily_winners / total_days) * 100.0 if total_days else 0.0,
        "AvgPnL%": daily_combined["PnL%"].mean() if total_days else 0.0,
    }

    expiry_split: Dict[str, Dict[str, float]] = {}
    for label, flag in [("Expiry", True), ("Non-Expiry", False)]:
        subset = trades[trades["is_expiry"] == flag]
        combined_subset = daily_combined[daily_combined["is_expiry"] == flag]
        expiry_split[label] = {
            "CE Avg PnL%": subset[subset["Option_Type"] == "CE"]["PnL%"].mean() if not subset.empty else np.nan,
            "PE Avg PnL%": subset[subset["Option_Type"] == "PE"]["PnL%"].mean() if not subset.empty else np.nan,
            "Combined Avg PnL%": combined_subset["PnL%"].mean() if not combined_subset.empty else np.nan,
        }

    summary = {
        "CAGR": cagr,
        "MaxDrawdown": max_dd,
        "EndCapital": end_capital,
        "TotalPnL": equity["CumulativePnL"].iloc[-1],
    }
    return StatsResult(
        summary=summary,
        win_loss=win_loss,
        expiry_split=expiry_split,
        equity_curve=equity,
        drawdown=drawdown,
        monthly=monthly,
        daily_pnl=daily_combined.reset_index().rename(columns={"EntryDate": "Date"}),
    )
