import time
from dataclasses import dataclass
from typing import Dict

import numpy as np
import pandas as pd

from .config import Config, Timings
from .pass1_select import Pass1Result, run_pass1
from .pass2_exits import run_pass2
from .stats import StatsResult, compute_stats
from .report import save_plots, write_csvs, write_excel, write_runtime_json


def _attach_underlying_and_equity(trades: pd.DataFrame, underlying: Dict[pd.Timestamp, float], start_capital: float) -> pd.DataFrame:
    trades = trades.copy()
    trades["EntryDate"] = pd.to_datetime(trades["EntryDate"])
    underlying_map = pd.Series(underlying)
    trades["Banknifty_Close"] = trades["EntryDate"].map(underlying_map)

    daily = trades.groupby("EntryDate")["GrossPnL"].sum().sort_index()
    cumulative = daily.cumsum()
    available = cumulative + start_capital
    cumulative_map = cumulative.to_dict()
    available_map = available.to_dict()
    trades["CumulativePnL"] = trades["EntryDate"].map(cumulative_map)
    trades["AvailableCap"] = trades["EntryDate"].map(available_map)
    trades["Banknifty_Close"] = trades["Banknifty_Close"].astype(float)
    return trades


def build_guide_text(used_weekly: bool, config: Config) -> Dict[str, str]:
    week_logic = (
        "Used tickers containing WEEKLY marker (week-1 only)."
        if used_weekly
        else "No WEEKLY marker found (or week1_mode=all); used nearest-expiry fallback (all options treated as week-1)."
    )
    return {
        "Objective": "09:20 short strangle on BankNifty; short CE/PE closest to target premium at 09:20, 50% SL, exit 15:20.",
        "Timestamp handling": "Rows with time starting 09:20 are entry candles; stoploss scans strictly after 09:20 up to 15:20 using High; SL exits at SLPrice; otherwise exit at 15:20 Close.",
        "Week-1 filter": week_logic,
        "Stoploss logic": "50% of entry (Entry * 1.5) for shorts; trigger when High >= SL after entry; exit price fixed at SLPrice.",
        "Underlying note": "Underlying data not provided; Banknifty_Close at 09:20 is estimated using put-call parity S≈K + C − P at the ATM-like strike where |C−P| is minimum.",
        "Tradesheet": "Two rows per day (CE, PE). Columns include Banknifty_Close at 09:20, Entry/Exit, GrossPnL (short), PnL%, CumulativePnL (daily combined), AvailableCap.",
        "Stats": "CAGR (252-day), Max Drawdown from NAV base 100, winners/losers CE/PE/Combined, expiry vs non-expiry averages, equity/drawdown/monthly tables, runtime breakdown.",
    }


def run_backtest(config: Config) -> StatsResult:
    timings = Timings()

    t0 = time.perf_counter()
    pass1: Pass1Result = run_pass1(config.input_path, config)
    timings.pass1_seconds = time.perf_counter() - t0

    t1 = time.perf_counter()
    trades, skipped_days_pass2 = run_pass2(config.input_path, config, pass1.entries_by_date)
    timings.pass2_seconds = time.perf_counter() - t1

    # Attach underlying and cumulative equity
    trades = _attach_underlying_and_equity(trades, pass1.underlying_0920, config.start_capital)
    column_order = [
        "Ticker",
        "Option_Type",
        "StrikePrice",
        "EntryDate",
        "EntryTime",
        "EntryPrice",
        "ExitDate",
        "ExitTime",
        "ExitPrice",
        "SLPrice",
        "SLHitTime",
        "Banknifty_Close",
        "LotSize",
        "Quantity",
        "EntryValue",
        "ExitValue",
        "GrossPnL",
        "PnL%",
        "CumulativePnL",
        "AvailableCap",
        "ExitReason",
    ]
    trades = trades[[c for c in column_order if c in trades.columns]]

    t2 = time.perf_counter()
    stats_res = compute_stats(trades, config.start_capital)
    timings.stats_seconds = time.perf_counter() - t2

    guide_text = build_guide_text(pass1.used_weekly_only, config)

    # Report generation timing (plots + CSV + Excel + timing JSON)
    report_start = time.perf_counter()
    save_plots(stats_res, config)
    write_csvs(stats_res, config)
    write_excel(trades, stats_res, config, guide_text, timings, report_start)
    timings_dict = timings.as_dict()
    write_runtime_json(timings_dict, config)

    print(f"Trades: {len(trades)} rows across {trades['EntryDate'].nunique() if not trades.empty else 0} days")
    print(f"Skipped days (missing legs/exits): {len(pass1.skipped_days) + len(skipped_days_pass2)}")
    print(f"Output Excel: {config.excel_path}")
    print("Timings (s):", timings_dict)
    return stats_res
