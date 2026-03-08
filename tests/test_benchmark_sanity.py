from __future__ import annotations

import math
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
from backtest.report import generate_report
from ingestion.yfinance_client import fetch_and_store_prices
from storage import db


def test_benchmark_total_return_matches_adj_close_ratio(tmp_path, monkeypatch) -> None:
    db_file = tmp_path / "test_benchmark.db"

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
        assert kwargs["tickers"] == ["AAPL", "SPY"]
        dates = pd.bdate_range("2019-10-01", "2020-04-01")

        aapl_close = 300 + np.linspace(0, 5, len(dates))
        spy_close = 320 + np.linspace(0, 8, len(dates))
        aapl_adj = aapl_close * 0.999
        spy_adj = spy_close * 1.001
        aapl_vol = np.full(len(dates), 1_000_000)
        spy_vol = np.full(len(dates), 2_000_000)

        cols = pd.MultiIndex.from_product(
            [["Open", "High", "Low", "Close", "Adj Close", "Volume"], ["AAPL", "SPY"]]
        )
        data = np.column_stack(
            [
                aapl_close,
                spy_close,
                aapl_close * 1.01,
                spy_close * 1.01,
                aapl_close * 0.99,
                spy_close * 0.99,
                aapl_close,
                spy_close,
                aapl_adj,
                spy_adj,
                aapl_vol,
                spy_vol,
            ]
        )
        return pd.DataFrame(data, index=dates, columns=cols)

    monkeypatch.setattr(yfinance_client.yf, "download", fake_download)

    fetch_and_store_prices(tickers=["AAPL", "SPY"], start="2019-10-01", end="2020-04-01")

    engine = BacktestEngine()
    result = engine.run(
        BacktestConfig(
            tickers=["AAPL"],
            benchmark="SPY",
            start="2020-01-02",
            end="2020-04-01",
            rebalance_frequency="M",
            lookback_days=20,
            risk_aversion=1.0,
            cost_bps=0.0,
        )
    )

    metrics = generate_report(
        nav_series=result.nav,
        weights_by_date=result.weights,
        turnover_by_date=result.turnover,
        benchmark_nav_series=result.benchmark_nav,
        benchmark_price_series=result.benchmark_prices,
    )

    bench_prices = result.benchmark_prices.dropna()
    expected = float(bench_prices.iloc[-1] / bench_prices.iloc[0] - 1.0)
    observed = float(metrics["benchmark_total_return"])
    assert math.isclose(observed, expected, rel_tol=1e-9, abs_tol=1e-9)

    db.engine.dispose()
