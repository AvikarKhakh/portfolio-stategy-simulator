"""Historical stress scenario utilities."""

from __future__ import annotations

import pandas as pd


def _to_portfolio_returns(returns_df: pd.DataFrame | pd.Series) -> pd.Series:
    if isinstance(returns_df, pd.Series):
        series = returns_df.astype(float)
    else:
        if returns_df.empty:
            return pd.Series(dtype=float)
        # If multi-asset returns are provided, use equal-weight aggregation.
        series = returns_df.astype(float).mean(axis=1)
    series = series.dropna()
    if not isinstance(series.index, pd.DatetimeIndex):
        series.index = pd.to_datetime(series.index)
    return series.sort_index()


def historical_stress_scenarios(returns_df: pd.DataFrame | pd.Series) -> dict[str, float]:
    """Compute stress losses from historical realized portfolio returns."""
    portfolio_returns = _to_portfolio_returns(returns_df)
    if portfolio_returns.empty:
        raise ValueError("returns_df must contain at least one return observation.")

    worst_days = portfolio_returns.nsmallest(min(5, len(portfolio_returns)))
    worst_5_days_return = float((1.0 + worst_days).prod() - 1.0)

    rolling_21 = (1.0 + portfolio_returns).rolling(window=21, min_periods=1).apply(lambda x: x.prod(), raw=False) - 1.0
    worst_month_return = float(rolling_21.min())

    rolling_30 = (1.0 + portfolio_returns).rolling(window=30, min_periods=1).apply(lambda x: x.prod(), raw=False) - 1.0
    covid_crash_window_return = float(rolling_30.min())

    return {
        "worst_5_days_return": worst_5_days_return,
        "worst_month_return": worst_month_return,
        "covid_crash_window_return": covid_crash_window_return,
    }
