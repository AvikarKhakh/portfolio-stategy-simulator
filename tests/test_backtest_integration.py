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

from backtest.engine import BacktestConfig, BacktestEngine
from ingestion.yfinance_client import fetch_and_store_prices
from storage import db


def test_backtest_monthly_walk_forward_integration(tmp_path, monkeypatch) -> None:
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
        assert kwargs["tickers"] == ["AAPL", "MSFT"]
        dates = pd.bdate_range("2024-01-02", "2024-06-28")

        aapl_close = 100 + np.linspace(0, 12, len(dates))
        msft_close = 200 + np.linspace(0, 8, len(dates))
        aapl_adj = aapl_close * 0.999
        msft_adj = msft_close * 0.998
        aapl_vol = np.full(len(dates), 1_000_000)
        msft_vol = np.full(len(dates), 1_500_000)

        cols = pd.MultiIndex.from_product(
            [["Open", "High", "Low", "Close", "Adj Close", "Volume"], ["AAPL", "MSFT"]]
        )
        data = np.column_stack(
            [
                aapl_close,
                msft_close,
                aapl_close * 1.01,
                msft_close * 1.01,
                aapl_close * 0.99,
                msft_close * 0.99,
                aapl_close,
                msft_close,
                aapl_adj,
                msft_adj,
                aapl_vol,
                msft_vol,
            ]
        )
        return pd.DataFrame(data, index=dates, columns=cols)

    monkeypatch.setattr(yfinance_client.yf, "download", fake_download)

    fetch_and_store_prices(tickers=["AAPL", "MSFT"], start="2024-01-02", end="2024-06-30")

    engine = BacktestEngine()
    result = engine.run(
        BacktestConfig(
            tickers=["AAPL", "MSFT"],
            benchmark="AAPL",
            start="2024-03-01",
            end="2024-06-30",
            rebalance_frequency="M",
            lookback_days=40,
            risk_aversion=1.0,
            cost_bps=5.0,
        )
    )

    assert len(result.nav) > 0
    assert not result.nav.isna().any()
    assert not result.weights.empty

    row_sums = result.weights.sum(axis=1)
    assert np.allclose(row_sums.values, np.ones(len(row_sums)), atol=1e-6)

    db.engine.dispose()
