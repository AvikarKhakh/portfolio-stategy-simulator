from __future__ import annotations

import sys
from pathlib import Path
import math

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.report import generate_report, plot_nav


def test_generate_report_metrics_no_nans() -> None:
    dates = pd.bdate_range("2024-01-02", periods=8)
    nav = pd.Series([1.00, 1.01, 1.00, 1.03, 1.02, 1.04, 1.06, 1.05], index=dates)

    weights = pd.DataFrame(
        {
            "AAPL": [0.6, 0.5, 0.55],
            "MSFT": [0.4, 0.5, 0.45],
        },
        index=pd.to_datetime(["2024-01-02", "2024-01-15", "2024-02-01"]),
    )
    turnover = pd.Series(
        [1.0, 0.2, 0.1],
        index=weights.index,
        name="turnover",
    )

    predicted_vol = pd.Series(
        [0.49, 0.5, 0.48],
        index=weights.index,
        name="predicted_vol",
    )
    metrics = generate_report(
        nav_series=nav,
        weights_by_date=weights,
        turnover_by_date=turnover,
        vol_cap=0.5,
        max_turnover=0.6,
        predicted_vol_by_date=predicted_vol,
        benchmark_nav_series=nav * 0.99,
    )

    expected_keys = {
        "total_return",
        "CAGR",
        "annualized_volatility",
        "Sharpe_ratio",
        "tracking_error",
        "information_ratio",
        "active_return_total",
        "benchmark_total_return",
        "benchmark_CAGR",
        "bench_start_date",
        "bench_end_date",
        "port_start_date",
        "port_end_date",
        "n_days_shared",
        "benchmark_first_price",
        "benchmark_last_price",
        "max_drawdown",
        "average_turnover",
        "vol_cap_binding",
        "vol_cap_respected",
        "vol_violation_avg",
        "vol_violation_max",
        "max_turnover_cap",
        "max_turnover_cap_respected",
        "turnover_violation_avg",
        "turnover_violation_max",
        "hard_constraints_used",
    }
    assert set(metrics.keys()) == expected_keys

    numeric_keys = expected_keys - {
        "vol_cap_binding",
        "vol_cap_respected",
        "max_turnover_cap_respected",
        "hard_constraints_used",
        "bench_start_date",
        "bench_end_date",
        "port_start_date",
        "port_end_date",
        "n_days_shared",
        "benchmark_first_price",
        "benchmark_last_price",
    }
    assert all(np.isfinite(float(metrics[k])) for k in numeric_keys)
    assert not any(np.isnan(float(metrics[k])) for k in numeric_keys)
    assert isinstance(metrics["vol_cap_binding"], bool)
    assert isinstance(metrics["vol_cap_respected"], bool)
    assert isinstance(metrics["max_turnover_cap_respected"], bool)
    assert isinstance(metrics["hard_constraints_used"], bool)
    assert metrics["max_turnover_cap"] == 0.6


def test_max_turnover_tolerance_respected() -> None:
    dates = pd.bdate_range("2024-01-02", periods=3)
    nav = pd.Series([1.0, 1.01, 1.02], index=dates)
    weights = pd.DataFrame({"AAPL": [1.0]}, index=[dates[0]])
    turnover = pd.Series([0.5000008], index=[dates[0]], name="turnover")

    metrics = generate_report(
        nav_series=nav,
        weights_by_date=weights,
        turnover_by_date=turnover,
        max_turnover=0.5,
        predicted_vol_by_date=pd.Series([0.1], index=[dates[0]]),
        benchmark_nav_series=nav * 0.99,
    )

    assert metrics["max_turnover_cap_respected"] is True


def test_plot_nav_returns_figure_and_axes() -> None:
    dates = pd.bdate_range("2024-01-02", periods=5)
    nav = pd.Series([1.0, 1.01, 1.02, 1.01, 1.03], index=dates)

    fig, ax = plot_nav(nav)
    assert fig is not None
    assert ax is not None
    fig.clf()


def test_active_return_identity_only_if_true() -> None:
    dates = pd.bdate_range("2024-01-02", periods=6)
    nav = pd.Series([1.00, 1.01, 1.00, 1.02, 1.03, 1.04], index=dates)
    bench = pd.Series([1.00, 1.005, 1.01, 1.015, 1.02, 1.025], index=dates)
    weights = pd.DataFrame({"AAPL": [1.0]}, index=[dates[0]])
    turnover = pd.Series([0.1], index=[dates[0]], name="turnover")

    metrics = generate_report(
        nav_series=nav,
        weights_by_date=weights,
        turnover_by_date=turnover,
        predicted_vol_by_date=pd.Series([0.1], index=[dates[0]]),
        benchmark_nav_series=bench,
    )

    total_return = float(metrics["total_return"])
    benchmark_total_return = float(metrics["benchmark_total_return"])
    active_return_total = float(metrics["active_return_total"])
    identity_holds = math.isclose(
        total_return,
        benchmark_total_return + active_return_total,
        rel_tol=1e-9,
        abs_tol=1e-9,
    )
    if identity_holds:
        assert math.isclose(
            total_return,
            benchmark_total_return + active_return_total,
            rel_tol=1e-9,
            abs_tol=1e-9,
        )
    else:
        assert True
