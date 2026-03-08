from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from analytics.returns import compute_returns, trailing_window
from analytics.risk import cov_matrix


def test_compute_returns_simple_and_log() -> None:
    idx = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04"])
    prices = pd.DataFrame(
        {
            "AAPL": [100.0, 110.0, 121.0, 133.1],
            "MSFT": [200.0, 180.0, 198.0, 217.8],
        },
        index=idx,
    )

    simple = compute_returns(prices, method="simple")
    expected_simple = pd.DataFrame(
        {
            "AAPL": [0.1, 0.1, 0.1],
            "MSFT": [-0.1, 0.1, 0.1],
        },
        index=idx[1:],
    )
    assert np.allclose(simple.values, expected_simple.values)

    log_returns = compute_returns(prices, method="log")
    expected_log = np.log(prices / prices.shift(1)).dropna()
    assert np.allclose(log_returns.values, expected_log.values)


def test_trailing_window_excludes_end_date() -> None:
    idx = pd.to_datetime(["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"])
    df = pd.DataFrame({"x": [1, 2, 3, 4, 5]}, index=idx)

    window = trailing_window(df, end_date="2024-01-05", lookback_days=2)

    expected_idx = pd.to_datetime(["2024-01-03", "2024-01-04"])
    assert window.index.equals(expected_idx)
    assert pd.Timestamp("2024-01-05") not in window.index


def test_cov_matrix_sample_shape() -> None:
    idx = pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"])
    returns = pd.DataFrame(
        {
            "AAPL": [0.01, -0.02, 0.03],
            "MSFT": [0.015, -0.01, 0.02],
        },
        index=idx,
    )

    cov = cov_matrix(returns, method="sample")

    assert cov.shape == (2, 2)
    assert list(cov.index) == ["AAPL", "MSFT"]
    assert list(cov.columns) == ["AAPL", "MSFT"]
