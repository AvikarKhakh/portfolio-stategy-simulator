"""Risk estimation and risk metric utilities."""

from __future__ import annotations

import numpy as np
import pandas as pd


Method = str


def cov_matrix(returns_df: pd.DataFrame, method: Method = "sample", span: int = 60) -> pd.DataFrame:
    """Estimate return covariance matrix using sample or EWMA method."""
    clean = returns_df.dropna(how="any")
    if clean.empty:
        return pd.DataFrame(index=returns_df.columns, columns=returns_df.columns, dtype=float)

    if method == "sample":
        return clean.cov()

    if method == "ewma":
        if span <= 1:
            raise ValueError("span must be greater than 1 for ewma covariance.")
        ewm_cov = clean.ewm(span=span, adjust=False).cov()
        last_timestamp = clean.index[-1]
        return ewm_cov.xs(last_timestamp, level=0)

    raise ValueError("method must be either 'sample' or 'ewma'.")


def annualize_vol(returns_series: pd.Series, periods_per_year: int = 252) -> float:
    """Annualize realized volatility from periodic returns."""
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive.")
    return float(returns_series.dropna().std(ddof=1) * np.sqrt(periods_per_year))


def tracking_error(port_ret: pd.Series, bench_ret: pd.Series, periods_per_year: int = 252) -> float:
    """Annualized tracking error from active return series."""
    if periods_per_year <= 0:
        raise ValueError("periods_per_year must be positive.")
    aligned = pd.concat([port_ret, bench_ret], axis=1, join="inner").dropna()
    if aligned.empty:
        return 0.0
    active = aligned.iloc[:, 0] - aligned.iloc[:, 1]
    return float(active.std(ddof=1) * np.sqrt(periods_per_year)) if len(active) > 1 else 0.0


def rolling_tracking_error(
    port_ret: pd.Series,
    bench_ret: pd.Series,
    window: int = 21,
    periods_per_year: int = 252,
) -> pd.Series:
    """Rolling annualized tracking error."""
    if window <= 1:
        raise ValueError("window must be greater than 1.")
    aligned = pd.concat([port_ret, bench_ret], axis=1, join="inner").dropna()
    if aligned.empty:
        return pd.Series(dtype=float)
    active = aligned.iloc[:, 0] - aligned.iloc[:, 1]
    return active.rolling(window=window).std(ddof=1) * np.sqrt(periods_per_year)


def estimate_covariance(returns: pd.DataFrame, method: str = "sample") -> pd.DataFrame:
    """Backward-compatible wrapper around cov_matrix."""
    return cov_matrix(returns_df=returns, method=method)


def compute_drawdown(nav: pd.Series) -> pd.Series:
    """Compute drawdown series from NAV.

    Returns a series of non-positive values representing the percentage
    decline from each prior peak.
    """
    peak = nav.cummax()
    return (nav - peak) / peak
