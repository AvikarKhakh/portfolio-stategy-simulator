from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.engine import BacktestConfig, BacktestEngine
from ingestion.yfinance_client import fetch_and_store_prices
from storage import db
from storage.models import BacktestResult as BacktestResultRow
from storage.models import BacktestRun
from storage.models import BacktestStress


def test_backtest_persists_run_and_results(tmp_path, monkeypatch) -> None:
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
        dates = pd.bdate_range("2024-01-02", "2024-04-30")

        aapl_close = 100 + np.linspace(0, 5, len(dates))
        msft_close = 200 + np.linspace(0, 4, len(dates))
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
                aapl_close * 0.999,
                msft_close * 0.998,
                np.full(len(dates), 1_000_000),
                np.full(len(dates), 1_200_000),
            ]
        )
        return pd.DataFrame(data, index=dates, columns=cols)

    monkeypatch.setattr(yfinance_client.yf, "download", fake_download)

    fetch_and_store_prices(tickers=["AAPL", "MSFT"], start="2024-01-02", end="2024-04-30")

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
        )
    )

    with db.SessionLocal() as session:
        run = session.get(BacktestRun, result.run_id)
        assert run is not None
        assert run.status == "success"
        assert run.finished_at is not None

        stored_results = session.scalars(
            select(BacktestResultRow).where(BacktestResultRow.run_id == result.run_id)
        ).all()
        assert len(stored_results) > 0

        stress_rows = session.scalars(
            select(BacktestStress).where(BacktestStress.run_id == result.run_id)
        ).all()
        assert len(stress_rows) >= 3

    db.engine.dispose()
