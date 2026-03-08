from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from ingestion.yfinance_client import fetch_and_store_prices
from storage import db
from storage.models import Asset, IngestRun, Price


def test_fetch_and_store_prices_aapl(tmp_path, monkeypatch) -> None:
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
        assert kwargs["tickers"] == ["AAPL"]
        assert kwargs["start"] == "2024-01-02"
        assert kwargs["end"] == "2024-01-10"
        index = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
        return pd.DataFrame(
            {
                "Open": [100.0, 101.0, 102.0],
                "High": [101.0, 102.0, 103.0],
                "Low": [99.0, 100.0, 101.0],
                "Close": [100.5, 101.5, 102.5],
                "Adj Close": [100.4, 101.4, 102.4],
                "Volume": [1000000, 1100000, 1200000],
            },
            index=index,
        )

    monkeypatch.setattr(yfinance_client.yf, "download", fake_download)
    run_id = fetch_and_store_prices(tickers=["AAPL"], start="2024-01-02", end="2024-01-10")

    with db.SessionLocal() as session:
        asset = session.scalar(select(Asset).where(Asset.ticker == "AAPL"))
        assert asset is not None

        prices = session.scalars(select(Price).where(Price.asset_id == asset.id)).all()
        assert len(prices) > 0

        run = session.get(IngestRun, run_id)
        assert run is not None
        assert run.source == "yfinance"
        assert run.status == "success"

    db.engine.dispose()
