from dataclasses import dataclass
from pathlib import Path
from typing import Literal


EntryTime = "09:20"
ExitTime = "15:20"


@dataclass
class Config:
    input_path: Path
    output_dir: Path
    start_capital: float
    target_premium: float
    lots: int
    lot_size: int
    chunk_size: int
    week1_mode: Literal["auto", "weekly_only", "all"]

    @property
    def quantity(self) -> int:
        return self.lots * self.lot_size

    @property
    def excel_path(self) -> Path:
        return self.output_dir / "short_strangle_backtest.xlsx"

    @property
    def equity_curve_png(self) -> Path:
        return self.output_dir / "equity_curve.png"

    @property
    def drawdown_png(self) -> Path:
        return self.output_dir / "drawdown.png"

    @property
    def equity_curve_csv(self) -> Path:
        return self.output_dir / "equity_curve.csv"

    @property
    def monthly_pnl_csv(self) -> Path:
        return self.output_dir / "monthly_pnl.csv"

    @property
    def drawdown_csv(self) -> Path:
        return self.output_dir / "drawdown.csv"

    @property
    def runtime_json(self) -> Path:
        return self.output_dir / "runtime_timings.json"


@dataclass
class Timings:
    pass1_seconds: float = 0.0
    pass2_seconds: float = 0.0
    stats_seconds: float = 0.0
    report_seconds: float = 0.0

    @property
    def total(self) -> float:
        return self.pass1_seconds + self.pass2_seconds + self.stats_seconds + self.report_seconds

    def as_dict(self) -> dict:
        return {
            "pass1_select_seconds": round(self.pass1_seconds, 3),
            "pass2_exit_seconds": round(self.pass2_seconds, 3),
            "stats_seconds": round(self.stats_seconds, 3),
            "report_seconds": round(self.report_seconds, 3),
            "total_seconds": round(self.total, 3),
        }
