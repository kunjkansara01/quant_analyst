from dataclasses import dataclass
from typing import Dict, List, Tuple

import pandas as pd

from .config import Config, EntryTime, ExitTime
from .pass1_select import EntryCandidate
from .parse import parse_trade_date_series


@dataclass
class ExitInfo:
    exit_price: float
    exit_time: str
    exit_reason: str
    exit_date: pd.Timestamp


def run_pass2(path, config: Config, entries_by_date: Dict[pd.Timestamp, Dict[str, EntryCandidate]]) -> Tuple[pd.DataFrame, List[pd.Timestamp]]:
    cols_needed = {"date", "time", "ticker", "high", "close"}
    targets: Dict[Tuple[pd.Timestamp, str], Dict] = {}
    tickers = set()
    for d, legs in entries_by_date.items():
        for leg_type, cand in legs.items():
            key = (d, cand.ticker)
            targets[key] = {
                "option_type": leg_type,
                "entry_price": cand.price,
                "entry_time": cand.time_full,
                "sl": cand.price * 1.5,
                "strike": cand.strike,
            }
            tickers.add(cand.ticker)
    exits: Dict[Tuple[pd.Timestamp, str], ExitInfo] = {}

    reader = pd.read_csv(
        path,
        chunksize=config.chunk_size,
        usecols=lambda c: c.lower() in cols_needed,
        dtype={"time": "string", "ticker": "string", "date": "string"},
        engine="c",
    )
    for chunk in reader:
        chunk.columns = [c.lower() for c in chunk.columns]
        chunk["time_full"] = chunk["time"].astype(str)
        chunk["time_hhmm"] = chunk["time_full"].str.slice(0, 5)
        chunk["trade_date"] = parse_trade_date_series(chunk["date"])
        chunk = chunk.dropna(subset=["trade_date"])

        mask = (
            chunk["ticker"].isin(tickers)
            & (chunk["time_hhmm"] >= EntryTime)
            & (chunk["time_hhmm"] <= ExitTime)
        )
        filtered = chunk.loc[mask].copy()
        if filtered.empty:
            continue
        filtered["high"] = pd.to_numeric(filtered["high"], errors="coerce")
        filtered["close"] = pd.to_numeric(filtered["close"], errors="coerce")

        for (trade_date, ticker), group in filtered.groupby(["trade_date", "ticker"], sort=False):
            key = (trade_date, ticker)
            if key not in targets or key in exits:
                continue
            entry_info = targets[key]
            group_sorted = group.sort_values("time_full")
            after_entry = ~group_sorted["time_full"].str.startswith(EntryTime)
            sl_hits = group_sorted[after_entry & (group_sorted["high"].astype(float) >= entry_info["sl"])]
            if not sl_hits.empty:
                first = sl_hits.iloc[0]
                exits[key] = ExitInfo(
                    exit_price=float(entry_info["sl"]),
                    exit_time=str(first.time_full),
                    exit_reason="SL",
                    exit_date=trade_date,
                )
                continue
            close_1520 = group_sorted[group_sorted["time_hhmm"] == ExitTime]
            if not close_1520.empty:
                last = close_1520.iloc[-1]
                exits[key] = ExitInfo(
                    exit_price=float(last.close),
                    exit_time=str(last.time_full),
                    exit_reason="TIME",
                    exit_date=trade_date,
                )

    records: List[Dict] = []
    skipped_days: List[pd.Timestamp] = []
    for trade_date, legs in entries_by_date.items():
        ce = legs.get("CE")
        pe = legs.get("PE")
        if not ce or not pe:
            skipped_days.append(trade_date)
            continue
        exits_ce = exits.get((trade_date, ce.ticker))
        exits_pe = exits.get((trade_date, pe.ticker))
        if not exits_ce or not exits_pe:
            skipped_days.append(trade_date)
            continue
        for cand, exit_info in ((ce, exits_ce), (pe, exits_pe)):
            qty = config.quantity
            entry_val = cand.price * qty
            exit_val = exit_info.exit_price * qty
            pnl = entry_val - exit_val
            pnl_pct = (pnl / entry_val * 100) if entry_val else 0.0
            records.append(
                {
                    "Ticker": cand.ticker,
                    "Option_Type": "CE" if cand is ce else "PE",
                    "StrikePrice": cand.strike,
                    "EntryDate": trade_date.date(),
                    "EntryTime": cand.time_full,
                    "EntryPrice": cand.price,
                    "ExitDate": exit_info.exit_date.date(),
                    "ExitTime": exit_info.exit_time,
                    "ExitPrice": exit_info.exit_price,
                    "SLPrice": entry_info["sl"],
                    "SLHitTime": exit_info.exit_time if exit_info.exit_reason == "SL" else "",
                    "LotSize": config.lots,
                    "Quantity": qty,
                    "EntryValue": entry_val,
                    "ExitValue": exit_val,
                    "GrossPnL": pnl,
                    "PnL%": pnl_pct,
                    "ExitReason": exit_info.exit_reason,
                }
            )
    trades = pd.DataFrame.from_records(records)
    trades.sort_values(["EntryDate", "Option_Type"], inplace=True)
    trades.reset_index(drop=True, inplace=True)
    return trades, skipped_days
