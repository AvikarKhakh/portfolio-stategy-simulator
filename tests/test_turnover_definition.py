from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.costs import turnover


def test_turnover_uses_half_l1_definition() -> None:
    prev_w = pd.Series([0.60, 0.40], index=["AAPL", "MSFT"])
    new_w = pd.Series([0.30, 0.70], index=["AAPL", "MSFT"])

    expected = 0.5 * (abs(0.30 - 0.60) + abs(0.70 - 0.40))
    actual = turnover(prev_w, new_w)

    assert np.isclose(actual, expected, atol=1e-12)
    assert np.isclose(actual, 0.30, atol=1e-12)
