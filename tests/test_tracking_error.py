from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from analytics.risk import rolling_tracking_error, tracking_error


def test_tracking_error_synthetic_series() -> None:
    idx = pd.bdate_range("2024-01-02", periods=5)
    port = pd.Series([0.01, 0.00, -0.01, 0.02, 0.01], index=idx)
    bench = pd.Series([0.00, 0.00, -0.01, 0.01, 0.00], index=idx)

    active = port - bench
    expected = float(active.std(ddof=1) * np.sqrt(252))
    actual = tracking_error(port_ret=port, bench_ret=bench, periods_per_year=252)
    assert np.isclose(actual, expected, atol=1e-12)


def test_rolling_tracking_error_returns_series() -> None:
    idx = pd.bdate_range("2024-01-02", periods=10)
    port = pd.Series(np.linspace(-0.01, 0.01, 10), index=idx)
    bench = pd.Series(np.linspace(-0.008, 0.012, 10), index=idx)

    out = rolling_tracking_error(port_ret=port, bench_ret=bench, window=3)
    assert isinstance(out, pd.Series)
    assert len(out) == 10
