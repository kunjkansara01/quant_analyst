import datetime as dt
from typing import Optional, Tuple

import pandas as pd


def hhmm(time_str: str) -> str:
    """Return HH:MM from a time string like 09:20:59."""
    if not isinstance(time_str, str):
        time_str = str(time_str)
    return time_str[:5]


def time_str(time_val) -> str:
    return str(time_val)


def parse_date(date_val) -> dt.date:
    """Parse day-first date into date object."""
    if isinstance(date_val, dt.date):
        return date_val
    return dt.datetime.strptime(str(date_val), "%d/%m/%Y").date()


def parse_trade_date_series(series):
    """Robust date parsing for mixed formats (YYYY-MM-DD or day-first with /)."""
    s = series.astype(str)
    dash_mask = s.str.contains("-", na=False)
    dt_iso = pd.to_datetime(s.where(dash_mask), format="%Y-%m-%d", errors="coerce")
    dt_df = pd.to_datetime(s.where(~dash_mask), dayfirst=True, errors="coerce")
    return dt_iso.fillna(dt_df)


def upcoming_wednesday(d: dt.date) -> dt.date:
    weekday = d.weekday()
    delta = (2 - weekday) % 7
    return d + dt.timedelta(days=delta)


def parse_option(ticker: str) -> Tuple[Optional[str], Optional[float]]:
    """Return option type (CE/PE) and strike if parsable."""
    if not isinstance(ticker, str):
        return None, None
    ticker = ticker.upper()
    if ticker.endswith("CE"):
        opt_type = "CE"
    elif ticker.endswith("PE"):
        opt_type = "PE"
    else:
        return None, None
    digits = ""
    for ch in reversed(ticker[:-2]):
        if ch.isdigit() or ch == ".":
            digits = ch + digits
        else:
            break
    if not digits:
        return opt_type, None
    try:
        strike = float(digits)
    except ValueError:
        strike = None
    return opt_type, strike


def is_weekly(ticker: str) -> bool:
    if not isinstance(ticker, str):
        return False
    t = ticker.upper()
    return "WEEKLY" in t
