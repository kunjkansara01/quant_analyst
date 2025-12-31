import argparse
from pathlib import Path

from .backtest import run_backtest
from .config import Config


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="BankNifty 09:20 short strangle backtester (two-pass streaming)")
    parser.add_argument("--input", required=True, help="Path to 1-minute CSV data (~512MB)")
    parser.add_argument("--out", default="output", help="Output directory")
    parser.add_argument("--capital", type=float, default=100_000_000.0, help="Starting capital")
    parser.add_argument("--target", type=float, default=50.0, help="Target premium for strike selection at 09:20")
    parser.add_argument("--lots", type=int, default=1, help="Number of lots (LotSize column)")
    parser.add_argument("--lotsize", type=int, default=15, help="Quantity per lot")
    parser.add_argument("--chunk-size", type=int, default=250_000, help="CSV chunk size for streaming reads")
    parser.add_argument(
        "--week1_mode",
        choices=["auto", "weekly_only", "all"],
        default="auto",
        help="auto uses WEEKLY tickers when present else fallback; weekly_only requires WEEKLY; all ignores filter",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    cfg = Config(
        input_path=Path(args.input),
        output_dir=Path(args.out),
        start_capital=args.capital,
        target_premium=args.target,
        lots=args.lots,
        lot_size=args.lotsize,
        chunk_size=args.chunk_size,
        week1_mode=args.week1_mode,
    )
    cfg.output_dir.mkdir(parents=True, exist_ok=True)
    run_backtest(cfg)


if __name__ == "__main__":
    main()
