### BankNifty 09:20 Short Strangle Backtester (streaming, two-pass)

Complete Python project to backtest the 09:20 AM short strangle on 1-year, 1-minute BankNifty data (~512MB). Uses streaming two-pass CSV processing for speed/memory and produces Excel + plots + CSVs.

#### Install
```bash
python -m venv .venv
. .venv/Scripts/activate
pip install -r requirements.txt
```

#### Run (with the uploaded dataset)
```bash
python -m src.main --input "C:\Users\kunjk\Downloads\Quant\Options_data_2023.csv" --out output --capital 100000000 --target 50 --lots 1 --lotsize 15 --week1_mode auto
```
Args (tune as needed):
- `--week1_mode`: `auto` (use WEEKLY tickers when present else fallback), `weekly_only`, `all`.
- `--chunk-size`: CSV chunk rows (default 250000) for streaming.

#### Strategy rules (per trading day)
- Entry 09:20: choose CE and PE whose 09:20 close is closest to target premium (default 50). Prefer week-1 contracts with `WEEKLY` marker; otherwise fallback to nearest expiry (treat all options as week-1).
- Short both legs at 09:20 close, qty = lots * lotsize (default 1 * 15). Underlying close = BANKNIFTY close at 09:20.
- Stoploss: 50% on entry for shorts. After entry, if any minute up to 15:20 has High >= SL, exit at SLPrice, reason `SL`.
- Otherwise exit 15:20 close, reason `TIME`.
 - If underlying rows are missing, Banknifty_Close at 09:20 is estimated via put-call parity S≈K + C − P at the strike where |C−P| is minimum among strikes with both CE and PE at 09:20.

#### Outputs (in `--out`)
- `short_strangle_backtest.xlsx` with Guide, Tradesheet (2 rows/day), Stats (CAGR, max DD, winners/losers, expiry vs non-expiry averages, equity/drawdown/monthly tables, runtime).
- Plots: `equity_curve.png`, `drawdown.png`.
- CSVs: `equity_curve.csv`, `monthly_pnl.csv`, `drawdown.csv`, and `runtime_timings.json`.

#### Performance approach
- Pass 1 streams only 09:20 rows to pick strikes and BANKNIFTY close (keeps best CE/PE per day by abs(close-target)).
- Pass 2 streams only selected tickers between 09:20-15:20 to find SL hits using High or 15:20 close.
- Minimal columns, dtype downcasting, small per-ticker processing to stay under ~1 minute on typical hardware.
