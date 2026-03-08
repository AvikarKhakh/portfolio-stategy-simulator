from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from analytics.stress import historical_stress_scenarios


def test_historical_stress_scenarios_expected_keys() -> None:
    idx = pd.bdate_range("2024-01-02", periods=40)
    returns = pd.Series([0.001] * 10 + [-0.02] + [0.001] * 9 + [-0.03] + [0.001] * 19, index=idx)

    scenarios = historical_stress_scenarios(returns)

    assert set(scenarios.keys()) == {
        "worst_5_days_return",
        "worst_month_return",
        "covid_crash_window_return",
    }
    assert all(isinstance(v, float) for v in scenarios.values())
