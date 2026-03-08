from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.compare import compare_backtest_runs
from backtest.engine import BacktestConfig, BacktestEngine
from ingestion.yfinance_client import fetch_and_store_prices
from storage import db


def test_compare_backtest_runs_contains_requested_run_ids(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "test_portfolio.db"

    db.DATA_DIR = tmp_path
    db.DB_PATH = db_file
    db.DATABASE_URL = f"sqlite:///{db_file}"
    db.engine = create_engine(
        db.DATABASE_URL,
        future=True,
        connect_args={"check_same_thread": False},
    )
    db.SessionLocal = sessionmaker(bind=db.engine, autoflush=False, future=True)

    import ingestion.yfinance_client as yfinance_client

    def fake_download(**kwargs):
        dates = pd.bdate_range("2024-01-02", "2024-06-28")
        aapl = 100 + np.linspace(0, 10, len(dates))
        msft = 200 + np.linspace(0, 6, len(dates))
        cols = pd.MultiIndex.from_product(
            [["Open", "High", "Low", "Close", "Adj Close", "Volume"], ["AAPL", "MSFT"]]
        )
        data = np.column_stack(
            [
                aapl,
                msft,
                aapl * 1.01,
                msft * 1.01,
                aapl * 0.99,
                msft * 0.99,
                aapl,
                msft,
                aapl * 0.999,
                msft * 0.998,
                np.full(len(dates), 1_000_000),
                np.full(len(dates), 1_200_000),
            ]
        )
        return pd.DataFrame(data, index=dates, columns=cols)

    monkeypatch.setattr(yfinance_client.yf, "download", fake_download)

    fetch_and_store_prices(tickers=["AAPL", "MSFT"], start="2024-01-02", end="2024-06-30")

    engine = BacktestEngine()
    run_one = engine.run(
        BacktestConfig(
            tickers=["AAPL", "MSFT"],
            benchmark="AAPL",
            start="2024-03-01",
            end="2024-06-30",
            rebalance_frequency="M",
            lookback_days=40,
            risk_aversion=0.5,
            cost_bps=5.0,
        )
    )
    run_two = engine.run(
        BacktestConfig(
            tickers=["AAPL", "MSFT"],
            benchmark="AAPL",
            start="2024-03-01",
            end="2024-06-30",
            rebalance_frequency="M",
            lookback_days=40,
            risk_aversion=2.0,
            cost_bps=5.0,
        )
    )

    comparison = compare_backtest_runs([run_one.run_id, run_two.run_id])

    assert set(comparison.index.tolist()) == {run_one.run_id, run_two.run_id}
    assert comparison.shape[0] == 2

    expected_cols = {
        "name",
        "status",
        "message",
        "total_return",
        "CAGR",
        "Sharpe_ratio",
        "tracking_error",
        "information_ratio",
        "active_return_total",
        "annualized_volatility",
        "max_drawdown",
        "average_turnover",
        "covid_crash_window_return",
        "worst_month_return",
        "worst_5_days_return",
    }
    assert set(comparison.columns) == expected_cols
    assert (comparison["status"] == "success").all()

    db.engine.dispose()
