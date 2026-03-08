from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from optimization.mean_variance import optimize_mean_variance


def test_optimize_mean_variance_solution_and_constraints() -> None:
    tickers = ["AAA", "BBB", "CCC"]
    exp_returns = pd.Series([0.10, 0.07, 0.04], index=tickers)
    cov = pd.DataFrame(
        [
            [0.04, 0.01, 0.00],
            [0.01, 0.03, 0.00],
            [0.00, 0.00, 0.02],
        ],
        index=tickers,
        columns=tickers,
    )

    weights = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=1.0,
        weight_bounds=(0.0, 1.0),
    )

    assert isinstance(weights, pd.Series)
    assert list(weights.index) == tickers
    assert np.isfinite(weights.values).all()
    assert np.isclose(weights.sum(), 1.0, atol=1e-6)
    assert (weights >= -1e-8).all()
    assert (weights <= 1.0 + 1e-8).all()


def test_optimize_mean_variance_respects_vol_cap() -> None:
    tickers = ["AAA", "BBB", "CCC"]
    exp_returns = pd.Series([0.12, 0.10, 0.08], index=tickers)
    cov = pd.DataFrame(
        [
            [0.00040, 0.00010, 0.00005],
            [0.00010, 0.00030, 0.00008],
            [0.00005, 0.00008, 0.00020],
        ],
        index=tickers,
        columns=tickers,
    )

    vol_cap = 0.22
    weights = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=0.01,
        weight_bounds=(0.0, 1.0),
        vol_cap=vol_cap,
        hard_vol_cap=True,
    )

    annualized_vol = float(np.sqrt(weights.to_numpy() @ cov.to_numpy() @ weights.to_numpy()) * np.sqrt(252.0))

    assert np.isclose(weights.sum(), 1.0, atol=1e-6)
    assert annualized_vol <= vol_cap + 1e-5


def test_optimize_mean_variance_respects_max_turnover_with_prev_weights() -> None:
    tickers = ["AAA", "BBB", "CCC"]
    exp_returns = pd.Series([0.20, 0.01, 0.01], index=tickers)
    cov = pd.DataFrame(
        [
            [0.0002, 0.0, 0.0],
            [0.0, 0.0002, 0.0],
            [0.0, 0.0, 0.0002],
        ],
        index=tickers,
        columns=tickers,
    )
    prev_weights = pd.Series([0.0, 1.0, 0.0], index=tickers)

    unconstrained = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=0.1,
        weight_bounds=(0.0, 1.0),
        prev_weights=prev_weights,
    )
    unconstrained_turnover = float(0.5 * np.abs(unconstrained - prev_weights).sum())
    assert unconstrained_turnover > 0.45

    max_turnover = 0.30
    constrained = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=0.1,
        weight_bounds=(0.0, 1.0),
        max_turnover=max_turnover,
        prev_weights=prev_weights,
        hard_max_turnover=True,
    )
    constrained_turnover = float(0.5 * np.abs(constrained - prev_weights).sum())

    assert constrained_turnover <= max_turnover + 1e-6
    assert constrained_turnover < unconstrained_turnover


def test_soft_caps_avoid_infeasible_and_return_solution() -> None:
    tickers = ["AAA", "BBB", "CCC"]
    exp_returns = pd.Series([0.12, 0.10, 0.08], index=tickers)
    cov = pd.DataFrame(
        [
            [0.25, 0.05, 0.03],
            [0.05, 0.20, 0.04],
            [0.03, 0.04, 0.15],
        ],
        index=tickers,
        columns=tickers,
    )
    prev_weights = pd.Series([0.0, 1.0, 0.0], index=tickers)

    weights = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=0.01,
        weight_bounds=(0.0, 1.0),
        vol_cap=0.30,  # infeasible as hard cap for this synthetic covariance scale
        max_turnover=0.10,  # also very tight as hard cap
        prev_weights=prev_weights,
        hard_vol_cap=False,
        hard_max_turnover=False,
        vol_penalty=50.0,
        turnover_penalty=50.0,
    )

    assert isinstance(weights, pd.Series)
    assert np.isfinite(weights.values).all()
    assert np.isclose(weights.sum(), 1.0, atol=1e-6)


def test_optimize_mean_variance_respects_hard_te_cap() -> None:
    tickers = ["AAA", "BBB"]
    exp_returns = pd.Series([0.12, 0.11], index=tickers)
    cov = pd.DataFrame(
        [
            [0.0004, 0.0001],
            [0.0001, 0.0003],
        ],
        index=tickers,
        columns=tickers,
    )
    bench_weights = pd.Series([0.5, 0.5], index=tickers)
    te_cap = 0.05

    weights = optimize_mean_variance(
        exp_returns=exp_returns,
        cov=cov,
        risk_aversion=0.1,
        weight_bounds=(0.0, 1.0),
        bench_weights=bench_weights,
        te_cap=te_cap,
        hard_te_cap=True,
    )

    active = (weights - bench_weights).to_numpy()
    te = float(np.sqrt(active @ cov.to_numpy() @ active) * np.sqrt(252.0))
    assert te <= te_cap + 1e-6
