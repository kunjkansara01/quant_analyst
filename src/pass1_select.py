from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import pandas as pd

from .config import Config, EntryTime
from .parse import hhmm, is_weekly, parse_option, parse_trade_date_series


@dataclass
class EntryCandidate:
    ticker: str
    price: float
    strike: Optional[float]
    time_full: str
    is_weekly: bool
    distance: float


@dataclass
class Pass1Result:
    entries_by_date: Dict[pd.Timestamp, Dict[str, EntryCandidate]]
    underlying_0920: Dict[pd.Timestamp, float]
    used_weekly_only: bool
    skipped_days: List[pd.Timestamp]
    spot_missing: List[pd.Timestamp]


def _update_best(target_map: Dict[Tuple[pd.Timestamp, str], EntryCandidate], key, candidate: EntryCandidate):
    if key not in target_map:
        target_map[key] = candidate
        return
    if candidate.distance < target_map[key].distance:
        target_map[key] = candidate


def run_pass1(path, config: Config) -> Pass1Result:
    cols_needed = {"date", "time", "ticker", "close"}
    best_any: Dict[Tuple[pd.Timestamp, str], EntryCandidate] = {}
    best_weekly: Dict[Tuple[pd.Timestamp, str], EntryCandidate] = {}
    underlying: Dict[pd.Timestamp, float] = {}
    weekly_seen = False
    spot_missing: List[pd.Timestamp] = []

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
        mask_0920 = chunk["time_hhmm"] == EntryTime
        if not mask_0920.any():
            continue
        subset = chunk[mask_0920].copy()
        subset["trade_date"] = parse_trade_date_series(subset["date"])
        subset = subset.dropna(subset=["trade_date"])
        subset["close"] = pd.to_numeric(subset["close"], errors="coerce")

        # Underlying close at 09:20
        idx_rows = subset[subset["ticker"].str.upper() == "BANKNIFTY"]
        for row in idx_rows.itertuples():
            if row.trade_date not in underlying:
                underlying[row.trade_date] = float(row.close)

        option_rows = subset[subset["ticker"].str.upper() != "BANKNIFTY"]
        if option_rows.empty:
            continue
        option_rows["parsed"] = option_rows["ticker"].apply(parse_option)
        option_rows[["option_type", "strike"]] = pd.DataFrame(option_rows["parsed"].tolist(), index=option_rows.index)
        option_rows = option_rows.dropna(subset=["option_type"])
        if option_rows.empty:
            continue
        option_rows["is_weekly"] = option_rows["ticker"].apply(is_weekly)
        weekly_seen = weekly_seen or option_rows["is_weekly"].any()
        option_rows["distance"] = (option_rows["close"].astype(float) - config.target_premium).abs()

        # Synthetic spot via put-call parity at strike minimizing |C-P|
        parity_group = option_rows.dropna(subset=["strike"])
        if not parity_group.empty:
            ce = parity_group[parity_group["option_type"] == "CE"][["trade_date", "strike", "close"]]
            pe = parity_group[parity_group["option_type"] == "PE"][["trade_date", "strike", "close"]]
            ce = ce.rename(columns={"close": "ce_close"})
            pe = pe.rename(columns={"close": "pe_close"})
            merged = ce.merge(pe, on=["trade_date", "strike"], how="inner")
            if not merged.empty:
                merged["abs_diff"] = (merged["ce_close"] - merged["pe_close"]).abs()
                best_rows = merged.loc[merged.groupby("trade_date")["abs_diff"].idxmin()]
                for row in best_rows.itertuples():
                    spot = float(row.strike + (row.ce_close - row.pe_close))
                    underlying.setdefault(row.trade_date, spot)

        for row in option_rows.itertuples():
            key = (row.trade_date, row.option_type)
            cand = EntryCandidate(
                ticker=row.ticker,
                price=float(row.close),
                strike=float(row.strike) if row.strike is not None else None,
                time_full=row.time_full,
                is_weekly=bool(row.is_weekly),
                distance=float(row.distance),
            )
            _update_best(best_any, key, cand)
            if cand.is_weekly:
                _update_best(best_weekly, key, cand)

    use_weekly = (config.week1_mode == "weekly_only") or (config.week1_mode == "auto" and weekly_seen and best_weekly)
    chosen = best_weekly if use_weekly else best_any

    entries_by_date: Dict[pd.Timestamp, Dict[str, EntryCandidate]] = {}
    skipped: List[pd.Timestamp] = []
    dates = {d for (d, _) in chosen.keys()}
    for d in sorted(dates):
        ce = chosen.get((d, "CE"))
        pe = chosen.get((d, "PE"))
        if ce and pe:
            entries_by_date[d] = {"CE": ce, "PE": pe}
        else:
            skipped.append(d)
        if d not in underlying:
            spot_missing.append(d)

    return Pass1Result(
        entries_by_date=entries_by_date,
        underlying_0920=underlying,
        used_weekly_only=use_weekly,
        skipped_days=skipped,
        spot_missing=spot_missing,
    )
