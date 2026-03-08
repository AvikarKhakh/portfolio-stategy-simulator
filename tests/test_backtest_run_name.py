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
from storage.models import BacktestRun


def test_backtest_name_persists_and_is_in_compare_output(tmp_path, monkeypatch) -> None:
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
        dates = pd.bdate_range("2024-01-02", "2024-04-30")
        aapl = 100 + np.linspace(0, 5, len(dates))
        msft = 200 + np.linspace(0, 4, len(dates))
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

    fetch_and_store_prices(tickers=["AAPL", "MSFT"], start="2024-01-02", end="2024-04-30")

    run_name = "My Labeled Backtest"
    result = BacktestEngine().run(
        BacktestConfig(
            tickers=["AAPL", "MSFT"],
            benchmark="AAPL",
            start="2024-03-01",
            end="2024-04-30",
            rebalance_frequency="M",
            lookback_days=40,
            risk_aversion=1.0,
            cost_bps=5.0,
            name=run_name,
        )
    )

    with db.SessionLocal() as session:
        run = session.get(BacktestRun, result.run_id)
        assert run is not None
        assert run.name == run_name

    comparison = compare_backtest_runs([result.run_id])
    assert "name" in comparison.columns
    assert comparison.loc[result.run_id, "name"] == run_name

    db.engine.dispose()
