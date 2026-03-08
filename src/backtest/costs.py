"""Transaction cost models for backtesting."""

from __future__ import annotations

import numpy as np
import pandas as pd


def turnover(prev_w: pd.Series, new_w: pd.Series) -> float:
    """Compute portfolio turnover as 0.5 * L1 weight change."""
    all_assets = prev_w.index.union(new_w.index)
    prev = prev_w.reindex(all_assets).fillna(0.0)
    new = new_w.reindex(all_assets).fillna(0.0)
    return float(0.5 * np.abs(new - prev).sum())


def apply_linear_costs(nav: float, turnover: float, cost_bps: float) -> float:
    """Apply linear transaction costs in basis points on turnover."""
    if cost_bps < 0:
        raise ValueError("cost_bps must be non-negative.")
    cost_rate = (cost_bps / 10_000.0) * turnover
    return float(nav * (1.0 - cost_rate))
