"""Client helpers for pulling market data from Yahoo Finance."""

from __future__ import annotations

from collections.abc import Sequence

import pandas as pd
import yfinance as yf

from storage import db
from storage.repo import create_ingest_run, finish_ingest_run, get_or_create_asset, upsert_prices


def _normalize_tickers(tickers: Sequence[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for ticker in tickers:
        value = ticker.strip().upper()
        if not value or value in seen:
            continue
        normalized.append(value)
        seen.add(value)
    return normalized


def _empty_price_frame() -> pd.DataFrame:
    return pd.DataFrame(columns=["date", "adj_close", "close", "volume"])


def _extract_ticker_prices(downloaded: pd.DataFrame, ticker: str) -> pd.DataFrame:
    if downloaded.empty:
        return _empty_price_frame()

    if isinstance(downloaded.columns, pd.MultiIndex):
        ticker_names = downloaded.columns.get_level_values(1)
        if ticker not in ticker_names:
            return _empty_price_frame()
        ticker_frame = downloaded.xs(ticker, axis=1, level=1, drop_level=True)
        ticker_frame = ticker_frame.loc[:, ~ticker_frame.columns.duplicated()]
    else:
        ticker_frame = downloaded

    if "Adj Close" in ticker_frame.columns:
        adj_close = ticker_frame["Adj Close"]
    elif "Close" in ticker_frame.columns:
        # Fallback for providers returning only adjusted close in "Close".
        adj_close = ticker_frame["Close"]
    else:
        return _empty_price_frame()

    frame = pd.DataFrame(
        {
            "date": ticker_frame.index,
            "adj_close": pd.to_numeric(adj_close, errors="coerce"),
            "close": pd.to_numeric(ticker_frame.get("Close"), errors="coerce"),
            "volume": pd.to_numeric(ticker_frame.get("Volume"), errors="coerce"),
        }
    )
    frame = frame.dropna(subset=["adj_close"]).reset_index(drop=True)
    return frame


def fetch_and_store_prices(tickers: list[str], start: str, end: str) -> int:
    """Fetch adjusted close prices from yfinance and persist them."""
    normalized_tickers = _normalize_tickers(tickers)
    if not normalized_tickers:
        raise ValueError("At least one non-empty ticker is required.")

    db.init_db()
    params = {
        "tickers": normalized_tickers,
        "start": start,
        "end": end,
    }

    with db.SessionLocal() as session:
        run_id = create_ingest_run(session=session, source="yfinance", params_dict=params)
        session.commit()
        try:
            downloaded = yf.download(
                tickers=normalized_tickers,
                start=start,
                end=end,
                auto_adjust=False,
                actions=False,
                progress=False,
                group_by="column",
                threads=False,
            )
            if downloaded is None or downloaded.empty:
                raise ValueError("No price data returned by yfinance.")

            rows_written = 0
            for ticker in normalized_tickers:
                get_or_create_asset(session=session, ticker=ticker)
                ticker_prices = _extract_ticker_prices(downloaded, ticker)
                if ticker_prices.empty:
                    continue
                upsert_prices(session=session, ticker=ticker, dataframe_with_date_and_prices=ticker_prices)
                rows_written += len(ticker_prices)

            if rows_written == 0:
                raise ValueError("No adjusted close prices found for requested tickers.")

            finish_ingest_run(
                session=session,
                run_id=run_id,
                status="success",
                message=f"Stored {rows_written} price rows.",
            )
            session.commit()
            return run_id
        except Exception as exc:
            session.rollback()
            finish_ingest_run(
                session=session,
                run_id=run_id,
                status="failed",
                message=str(exc)[:512],
            )
            session.commit()
            raise
