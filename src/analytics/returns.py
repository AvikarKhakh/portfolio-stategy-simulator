"""Return construction utilities."""

from __future__ import annotations

import numpy as np
import pandas as pd


Method = str


def compute_returns(prices_df: pd.DataFrame | pd.Series, method: Method = "log") -> pd.DataFrame | pd.Series:
    """Compute simple or log returns from a price series/dataframe."""
    if method not in {"log", "simple"}:
        raise ValueError("method must be either 'log' or 'simple'.")

    if method == "simple":
        returns = prices_df.pct_change()
    else:
        returns = np.log(prices_df / prices_df.shift(1))

    return returns.dropna(how="any") if isinstance(returns, pd.DataFrame) else returns.dropna()


def trailing_window(df: pd.DataFrame | pd.Series, end_date: str | pd.Timestamp, lookback_days: int) -> pd.DataFrame | pd.Series:
    """Slice rows in [end_date - lookback_days, end_date), excluding end_date."""
    if lookback_days <= 0:
        raise ValueError("lookback_days must be positive.")

    end_ts = pd.Timestamp(end_date)
    start_ts = end_ts - pd.Timedelta(days=lookback_days)

    index_ts = pd.to_datetime(df.index)
    mask = (index_ts >= start_ts) & (index_ts < end_ts)

    return df.loc[mask]
