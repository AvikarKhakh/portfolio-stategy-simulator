"""Repository helpers for storage read/write operations."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from typing import Any

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import (
    Asset,
    BacktestResult,
    BacktestRun,
    BacktestStress,
    BacktestWeight,
    IngestRun,
    Price,
)


def _normalize_ticker(ticker: str) -> str:
    return ticker.strip().upper()


def _to_optional_float(value: Any) -> float | None:
    if value is None or pd.isna(value):
        return None
    return float(value)


def get_or_create_asset(
    session: Session,
    ticker: str,
    name: str | None = None,
    sector: str | None = None,
) -> Asset:
    """Fetch an asset by ticker or create it if it does not exist."""
    normalized_ticker = _normalize_ticker(ticker)
    asset = session.scalar(select(Asset).where(Asset.ticker == normalized_ticker))
    if asset is None:
        asset = Asset(ticker=normalized_ticker, name=name, sector=sector)
        session.add(asset)
        session.flush()
        return asset

    if name is not None:
        asset.name = name
    if sector is not None:
        asset.sector = sector
    return asset


def upsert_prices(session: Session, ticker: str, dataframe_with_date_and_prices: pd.DataFrame) -> None:
    """Insert or update price rows for a ticker keyed by (asset_id, date)."""
    if dataframe_with_date_and_prices.empty:
        return

    if "date" not in dataframe_with_date_and_prices.columns or "adj_close" not in dataframe_with_date_and_prices.columns:
        raise ValueError("DataFrame must contain at least 'date' and 'adj_close' columns.")

    asset = get_or_create_asset(session=session, ticker=ticker)
    frame = dataframe_with_date_and_prices.copy()
    frame["date"] = pd.to_datetime(frame["date"], utc=False, errors="raise").dt.date

    if frame["date"].isna().any():
        raise ValueError("Invalid date values found in DataFrame.")

    frame = frame.sort_values("date").drop_duplicates(subset=["date"], keep="last")
    dates = frame["date"].tolist()

    existing_prices = session.scalars(
        select(Price).where(
            Price.asset_id == asset.id,
            Price.date.in_(dates),
        )
    ).all()
    existing_by_date = {price.date: price for price in existing_prices}

    for row in frame.itertuples(index=False):
        row_date = row.date
        price = existing_by_date.get(row_date)
        adj_close = float(row.adj_close)
        close = _to_optional_float(getattr(row, "close", None))
        volume = _to_optional_float(getattr(row, "volume", None))

        if price is None:
            session.add(
                Price(
                    asset_id=asset.id,
                    date=row_date,
                    adj_close=adj_close,
                    close=close,
                    volume=volume,
                )
            )
            continue

        price.adj_close = adj_close
        price.close = close
        price.volume = volume

    session.flush()


def create_ingest_run(session: Session, source: str, params_dict: dict[str, Any]) -> int:
    """Create an ingest run record and return its ID."""
    run = IngestRun(
        started_at=datetime.now(UTC),
        finished_at=None,
        source=source,
        params_json=json.dumps(params_dict, sort_keys=True, default=str),
        status="running",
        message=None,
    )
    session.add(run)
    session.flush()
    return run.id


def finish_ingest_run(session: Session, run_id: int, status: str, message: str | None = None) -> None:
    """Mark an ingest run complete and set final status/message."""
    run = session.get(IngestRun, run_id)
    if run is None:
        raise ValueError(f"IngestRun not found for id={run_id}")

    run.finished_at = datetime.now(UTC)
    run.status = status
    run.message = message
    session.flush()


def create_backtest_run(session: Session, config_dict: dict[str, Any], name: str | None = None) -> int:
    """Create a backtest run record and return its ID."""
    run = BacktestRun(
        name=name,
        started_at=datetime.now(UTC),
        finished_at=None,
        config_json=json.dumps(config_dict, sort_keys=True, default=str),
        status="running",
        message=None,
    )
    session.add(run)
    session.flush()
    return run.id


def finish_backtest_run(session: Session, run_id: int, status: str, message: str | None = None) -> None:
    """Mark a backtest run complete and set final status/message."""
    run = session.get(BacktestRun, run_id)
    if run is None:
        raise ValueError(f"BacktestRun not found for id={run_id}")

    run.finished_at = datetime.now(UTC)
    run.status = status
    run.message = message
    session.flush()


def store_backtest_results(
    session: Session,
    run_id: int,
    nav_series: pd.Series,
    weights_by_date: pd.DataFrame,
    turnover_by_date: pd.Series,
) -> None:
    """Persist backtest NAV/turnover and weights for a run."""
    if nav_series.empty:
        raise ValueError("nav_series must be non-empty.")

    nav = nav_series.dropna().copy()
    nav.index = pd.to_datetime(nav.index).date

    turnover = turnover_by_date.copy()
    turnover.index = pd.to_datetime(turnover.index).date
    turnover_by_day = turnover.to_dict()

    for day, nav_value in nav.items():
        day_turnover = turnover_by_day.get(day, 0.0)
        session.add(
            BacktestResult(
                run_id=run_id,
                date=day,
                nav=float(nav_value),
                turnover=float(day_turnover),
            )
        )

    if not weights_by_date.empty:
        weights = weights_by_date.copy()
        weights.index = pd.to_datetime(weights.index).date
        for day, row in weights.iterrows():
            for ticker, value in row.dropna().items():
                asset = get_or_create_asset(session=session, ticker=str(ticker))
                session.add(
                    BacktestWeight(
                        run_id=run_id,
                        date=day,
                        asset_id=asset.id,
                        weight=float(value),
                    )
                )

    session.flush()


def store_backtest_stress(session: Session, run_id: int, scenarios: dict[str, float]) -> None:
    """Persist stress scenario returns for a backtest run."""
    for scenario_name, scenario_return in scenarios.items():
        session.add(
            BacktestStress(
                run_id=run_id,
                scenario_name=str(scenario_name),
                scenario_return=float(scenario_return),
            )
        )
    session.flush()
