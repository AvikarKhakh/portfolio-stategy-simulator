"""Mean-variance optimization entry points."""

from __future__ import annotations

import cvxpy as cp
import numpy as np
import pandas as pd


def _solve_problem(
    mu: np.ndarray,
    sigma: np.ndarray,
    sqrt_sigma: np.ndarray,
    lower: float,
    upper: float,
    risk_aversion: float,
    vol_cap: float | None,
    max_turnover: float | None,
    prev: np.ndarray | None,
    bench: np.ndarray | None,
    te_cap: float | None,
    hard_vol_cap: bool,
    hard_max_turnover: bool,
    hard_te_cap: bool,
    vol_penalty: float | None,
    turnover_penalty: float | None,
    te_penalty: float | None,
) -> np.ndarray | None:
    n_assets = len(mu)
    w = cp.Variable(n_assets)
    objective_expr = mu @ w - risk_aversion * cp.quad_form(w, sigma)
    constraints = [
        cp.sum(w) == 1.0,
        w >= lower,
        w <= upper,
    ]

    port_vol = cp.norm(sqrt_sigma @ w, 2) * np.sqrt(252.0)
    if vol_cap is not None:
        if hard_vol_cap:
            max_variance = (float(vol_cap) ** 2) / 252.0
            constraints.append(cp.quad_form(w, sigma) <= max_variance)
        if vol_penalty is not None and vol_penalty > 0:
            objective_expr -= float(vol_penalty) * cp.pos(port_vol - float(vol_cap))

    turnover_expr = None
    if max_turnover is not None and prev is not None:
        turnover_expr = 0.5 * cp.norm1(w - prev)
        if hard_max_turnover:
            constraints.append(turnover_expr <= float(max_turnover))
        if turnover_penalty is not None and turnover_penalty > 0:
            objective_expr -= float(turnover_penalty) * cp.pos(turnover_expr - float(max_turnover))

    if te_cap is not None and bench is not None:
        active_w = w - bench
        te_expr = cp.norm(sqrt_sigma @ active_w, 2) * np.sqrt(252.0)
        if hard_te_cap:
            max_active_var = (float(te_cap) ** 2) / 252.0
            constraints.append(cp.quad_form(active_w, sigma) <= max_active_var)
        if te_penalty is not None and te_penalty > 0:
            objective_expr -= float(te_penalty) * cp.pos(te_expr - float(te_cap))

    objective = cp.Maximize(objective_expr)
    problem = cp.Problem(objective, constraints)
    problem.solve()
    if problem.status in {cp.OPTIMAL, cp.OPTIMAL_INACCURATE} and w.value is not None:
        return np.asarray(w.value, dtype=float)
    return None


def _project_to_bounds_and_budget(base: np.ndarray, lower: float, upper: float) -> np.ndarray:
    n_assets = len(base)
    w = cp.Variable(n_assets)
    objective = cp.Minimize(cp.sum_squares(w - base))
    constraints = [cp.sum(w) == 1.0, w >= lower, w <= upper]
    problem = cp.Problem(objective, constraints)
    problem.solve()
    if problem.status in {cp.OPTIMAL, cp.OPTIMAL_INACCURATE} and w.value is not None:
        return np.asarray(w.value, dtype=float)
    return np.full(n_assets, 1.0 / n_assets, dtype=float)


def optimize_mean_variance(
    exp_returns: pd.Series,
    cov: pd.DataFrame,
    risk_aversion: float = 1.0,
    weight_bounds: tuple = (0.0, 1.0),
    vol_cap: float | None = None,
    max_turnover: float | None = None,
    prev_weights: pd.Series | None = None,
    bench_weights: pd.Series | None = None,
    te_cap: float | None = None,
    hard_vol_cap: bool = False,
    hard_max_turnover: bool = False,
    hard_te_cap: bool = False,
    vol_penalty: float | None = None,
    turnover_penalty: float | None = None,
    te_penalty: float | None = None,
    return_fallback: bool = False,
) -> pd.Series | tuple[pd.Series, str]:
    """Solve a long-only bounded mean-variance portfolio optimization problem."""
    if risk_aversion < 0:
        raise ValueError("risk_aversion must be non-negative.")
    if len(weight_bounds) != 2:
        raise ValueError("weight_bounds must be a tuple of (lower, upper).")

    lower, upper = float(weight_bounds[0]), float(weight_bounds[1])
    if lower > upper:
        raise ValueError("weight_bounds lower must be <= upper.")

    if vol_cap is not None and vol_cap <= 0:
        raise ValueError("vol_cap must be positive when provided.")
    if max_turnover is not None and max_turnover < 0:
        raise ValueError("max_turnover must be non-negative when provided.")
    if te_cap is not None and te_cap <= 0:
        raise ValueError("te_cap must be positive when provided.")
    if vol_penalty is not None and vol_penalty < 0:
        raise ValueError("vol_penalty must be non-negative when provided.")
    if turnover_penalty is not None and turnover_penalty < 0:
        raise ValueError("turnover_penalty must be non-negative when provided.")
    if te_penalty is not None and te_penalty < 0:
        raise ValueError("te_penalty must be non-negative when provided.")

    tickers = exp_returns.index
    if not cov.index.equals(tickers) or not cov.columns.equals(tickers):
        cov = cov.loc[tickers, tickers]

    n_assets = len(exp_returns)
    if n_assets == 0:
        raise ValueError("exp_returns must be non-empty.")

    mu = exp_returns.to_numpy(dtype=float)
    sigma = cov.to_numpy(dtype=float)

    # Symmetrize to avoid numerical issues from tiny asymmetry in inputs.
    sigma = 0.5 * (sigma + sigma.T)
    min_eig = float(np.min(np.linalg.eigvalsh(sigma)))
    if min_eig < 0:
        sigma = sigma + np.eye(n_assets) * (-min_eig + 1e-8)
    eigvals, eigvecs = np.linalg.eigh(sigma)
    eigvals = np.clip(eigvals, a_min=0.0, a_max=None)
    sqrt_sigma = eigvecs @ np.diag(np.sqrt(eigvals)) @ eigvecs.T

    prev = None
    if prev_weights is not None:
        prev = prev_weights.reindex(tickers).fillna(0.0).to_numpy(dtype=float)
    bench = None
    if bench_weights is not None:
        bench = bench_weights.reindex(tickers).fillna(0.0).to_numpy(dtype=float)
    else:
        bench = np.full(n_assets, 1.0 / n_assets, dtype=float)

    has_hard_caps = (
        (hard_vol_cap and vol_cap is not None)
        or (hard_max_turnover and max_turnover is not None)
        or (hard_te_cap and te_cap is not None)
    )
    attempts: list[tuple[float | None, float | None, float | None, bool, bool, bool, str]] = [
        (vol_cap, max_turnover, te_cap, hard_vol_cap, hard_max_turnover, hard_te_cap, "none"),
    ]
    if has_hard_caps:
        if hard_vol_cap and vol_cap is not None:
            attempts.append((None, max_turnover, te_cap, False, hard_max_turnover, hard_te_cap, "dropped_vol_cap"))
        if hard_max_turnover and max_turnover is not None:
            attempts.append((vol_cap, None, te_cap, hard_vol_cap, False, hard_te_cap, "dropped_max_turnover"))
        if hard_te_cap and te_cap is not None:
            attempts.append((vol_cap, max_turnover, None, hard_vol_cap, hard_max_turnover, False, "dropped_te_cap"))
        attempts.append((None, None, None, False, False, False, "dropped_both_constraints"))

    tried: set[tuple[float | None, float | None, float | None, bool, bool, bool]] = set()
    solution: np.ndarray | None = None
    fallback_flag = "none"
    for trial_vol_cap, trial_max_turnover, trial_te_cap, trial_hard_vol, trial_hard_turnover, trial_hard_te, label in attempts:
        key = (trial_vol_cap, trial_max_turnover, trial_te_cap, trial_hard_vol, trial_hard_turnover, trial_hard_te)
        if key in tried:
            continue
        tried.add(key)
        solution = _solve_problem(
            mu=mu,
            sigma=sigma,
            sqrt_sigma=sqrt_sigma,
            lower=lower,
            upper=upper,
            risk_aversion=risk_aversion,
            vol_cap=trial_vol_cap,
            max_turnover=trial_max_turnover,
            prev=prev,
            bench=bench,
            te_cap=trial_te_cap,
            hard_vol_cap=trial_hard_vol,
            hard_max_turnover=trial_hard_turnover,
            hard_te_cap=trial_hard_te,
            vol_penalty=vol_penalty,
            turnover_penalty=turnover_penalty,
            te_penalty=te_penalty,
        )
        if solution is not None:
            fallback_flag = label
            break

    if solution is None:
        if prev is not None:
            solution = _project_to_bounds_and_budget(prev, lower=lower, upper=upper)
            fallback_flag = "returned_prev_weights_projection"
        else:
            equal = np.full(n_assets, 1.0 / n_assets, dtype=float)
            solution = _project_to_bounds_and_budget(equal, lower=lower, upper=upper)
            fallback_flag = "returned_equal_weights_projection"

    weights = pd.Series(solution, index=tickers, dtype=float)
    if return_fallback:
        return weights, fallback_flag
    return weights
