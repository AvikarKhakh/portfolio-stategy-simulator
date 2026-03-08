from __future__ import annotations

import sys
from datetime import date
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from storage import db
from storage.models import Asset, Price


def test_init_db_and_basic_asset_price_roundtrip(tmp_path) -> None:
    db_file = tmp_path / "test_portfolio.db"

    # Point storage globals at an isolated test database.
    db.DATA_DIR = tmp_path
    db.DB_PATH = db_file
    db.DATABASE_URL = f"sqlite:///{db_file}"
    db.engine = create_engine(
        db.DATABASE_URL,
        future=True,
        connect_args={"check_same_thread": False},
    )
    db.SessionLocal = sessionmaker(bind=db.engine, autoflush=False, future=True)

    db.init_db()

    with db.SessionLocal() as session:
        asset = Asset(ticker="TEST", name="Test Asset", sector="Tech")
        session.add(asset)
        session.flush()

        price = Price(
            asset_id=asset.id,
            date=date(2024, 1, 2),
            adj_close=123.45,
            close=123.0,
            volume=1_000_000,
        )
        session.add(price)
        session.commit()

    with db.SessionLocal() as session:
        loaded_asset = session.scalar(select(Asset).where(Asset.ticker == "TEST"))
        assert loaded_asset is not None
        assert loaded_asset.name == "Test Asset"

        loaded_price = session.scalar(
            select(Price).where(
                Price.asset_id == loaded_asset.id,
                Price.date == date(2024, 1, 2),
            )
        )
        assert loaded_price is not None
        assert loaded_price.adj_close == 123.45
        assert loaded_price.close == 123.0
        assert loaded_price.volume == 1_000_000

    db.engine.dispose()
