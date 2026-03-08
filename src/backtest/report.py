"""Backtest reporting utilities."""

from __future__ import annotations

import math

import matplotlib.pyplot as plt
import pandas as pd

from analytics.risk import tracking_error


def _to_series(values: pd.Series | pd.DataFrame | list[float] | tuple[float, ...]) -> pd.Series:
    if isinstance(values, pd.Series):
        return values
    if isinstance(values, pd.DataFrame):
        if values.shape[1] != 1:
            raise ValueError("Expected a Series-like object or single-column DataFrame.")
        return values.iloc[:, 0]
    return pd.Series(values, dtype=float)


def _compute_max_drawdown(nav_series: pd.Series) -> float:
    running_max = nav_series.cummax()
    drawdown = nav_series / running_max - 1.0
    return float(drawdown.min())


def generate_report(
    nav_series: pd.Series,
    weights_by_date: pd.DataFrame,
    turnover_by_date: pd.Series,
    vol_cap: float | None = None,
    max_turnover: float | None = None,
    predicted_vol_by_date: pd.Series | None = None,
    hard_vol_cap: bool = False,
    hard_max_turnover: bool = False,
    benchmark_nav_series: pd.Series | None = None,
    benchmark_price_series: pd.Series | None = None,
    hard_te_cap: bool = False,
) -> dict[str, float | bool | int | str | None]:
    """Generate core performance and trading metrics from backtest outputs."""
    nav = _to_series(nav_series).dropna().astype(float)
    if nav.empty or len(nav) < 2:
        raise ValueError("nav_series must have at least two non-NaN points.")

    nav = nav.sort_index()
    port_start_date = nav.index.min().date().isoformat() if isinstance(nav.index, pd.DatetimeIndex) else None
    port_end_date = nav.index.max().date().isoformat() if isinstance(nav.index, pd.DatetimeIndex) else None
    total_return = float(nav.iloc[-1] / nav.iloc[0] - 1.0)

    if isinstance(nav.index, pd.DatetimeIndex):
        elapsed_days = (nav.index[-1] - nav.index[0]).days
        years = elapsed_days / 365.25 if elapsed_days > 0 else len(nav) / 252.0
    else:
        years = len(nav) / 252.0
    years = max(years, 1.0 / 252.0)

    cagr = float((nav.iloc[-1] / nav.iloc[0]) ** (1.0 / years) - 1.0)

    returns = nav.pct_change().dropna()
    annualized_volatility = float(returns.std(ddof=1) * math.sqrt(252)) if len(returns) > 1 else 0.0
    sharpe_ratio = float(cagr / annualized_volatility) if annualized_volatility > 0 else 0.0
    tracking_err = 0.0
    info_ratio = 0.0
    active_return_total = 0.0
    benchmark_total_return = 0.0
    benchmark_cagr = 0.0
    bench_start_date = None
    bench_end_date = None
    n_days_shared = 0
    benchmark_first_price = None
    benchmark_last_price = None
    if benchmark_nav_series is not None and not benchmark_nav_series.empty:
        bench = _to_series(benchmark_nav_series).dropna().astype(float).sort_index()
        if len(bench) >= 2:
            benchmark_total_return = float(bench.iloc[-1] / bench.iloc[0] - 1.0)
            benchmark_cagr = float((bench.iloc[-1] / bench.iloc[0]) ** (1.0 / years) - 1.0)
        if isinstance(bench.index, pd.DatetimeIndex):
            bench_start_date = bench.index.min().date().isoformat()
            bench_end_date = bench.index.max().date().isoformat()
            shared_dates = nav.index.intersection(bench.index)
            n_days_shared = int(len(shared_dates))
            if benchmark_price_series is not None and not benchmark_price_series.empty and n_days_shared > 0:
                bench_prices = _to_series(benchmark_price_series).dropna().astype(float).sort_index()
                bench_prices = bench_prices.loc[shared_dates]
                if not bench_prices.empty:
                    benchmark_first_price = float(bench_prices.iloc[0])
                    benchmark_last_price = float(bench_prices.iloc[-1])
        aligned_nav = pd.concat([nav, bench], axis=1, join="inner").dropna()
        if not aligned_nav.empty:
            port_ret = aligned_nav.iloc[:, 0].pct_change().dropna()
            bench_ret = aligned_nav.iloc[:, 1].pct_change().dropna()
            tracking_err = tracking_error(port_ret=port_ret, bench_ret=bench_ret, periods_per_year=252)
            active = (port_ret - bench_ret).dropna()
            active_mean = float(active.mean()) if not active.empty else 0.0
            info_ratio = float((active_mean * math.sqrt(252)) / tracking_err) if tracking_err > 0 else 0.0
            active_return_total = float(aligned_nav.iloc[-1, 0] / aligned_nav.iloc[0, 0] - aligned_nav.iloc[-1, 1] / aligned_nav.iloc[0, 1])

    max_drawdown = _compute_max_drawdown(nav)
    avg_turnover = float(_to_series(turnover_by_date).dropna().mean())
    if math.isnan(avg_turnover):
        avg_turnover = 0.0

    vol_cap_binding = False
    vol_cap_respected = True
    vol_violation_avg = 0.0
    vol_violation_max = 0.0
    if vol_cap is not None:
        predicted = (
            _to_series(predicted_vol_by_date).dropna().astype(float)
            if predicted_vol_by_date is not None
            else pd.Series(dtype=float)
        )
        if predicted.empty:
            vol_cap_respected = False
            vol_cap_binding = False
        else:
            tolerance = 1e-6
            vol_cap_respected = bool((predicted <= float(vol_cap) + tolerance).all())
            vol_cap_binding = bool((predicted >= float(vol_cap) - tolerance).any())
            vol_violation = (predicted - float(vol_cap)).clip(lower=0.0)
            vol_violation_avg = float(vol_violation.mean()) if not vol_violation.empty else 0.0
            vol_violation_max = float(vol_violation.max()) if not vol_violation.empty else 0.0

    metrics: dict[str, float | bool] = {
        "total_return": total_return,
        "CAGR": cagr,
        "annualized_volatility": annualized_volatility,
        "Sharpe_ratio": sharpe_ratio,
        "tracking_error": tracking_err,
        "information_ratio": info_ratio,
        "active_return_total": active_return_total,
        "benchmark_total_return": benchmark_total_return,
        "benchmark_CAGR": benchmark_cagr,
        "bench_start_date": bench_start_date,
        "bench_end_date": bench_end_date,
        "port_start_date": port_start_date,
        "port_end_date": port_end_date,
        "n_days_shared": n_days_shared,
        "benchmark_first_price": benchmark_first_price,
        "benchmark_last_price": benchmark_last_price,
        "max_drawdown": max_drawdown,
        "average_turnover": avg_turnover,
        "vol_cap_binding": vol_cap_binding,
        "vol_cap_respected": vol_cap_respected,
        "vol_violation_avg": vol_violation_avg,
        "vol_violation_max": vol_violation_max,
        "max_turnover_cap": max_turnover,
        "hard_constraints_used": bool(hard_vol_cap or hard_max_turnover or hard_te_cap),
    }
    if max_turnover is not None:
        observed = _to_series(turnover_by_date).dropna().astype(float)
        tolerance = 1e-6
        if observed.empty:
            metrics["max_turnover_cap_respected"] = True
            metrics["turnover_violation_avg"] = 0.0
            metrics["turnover_violation_max"] = 0.0
        else:
            metrics["max_turnover_cap_respected"] = bool((observed <= float(max_turnover) + tolerance).all())
            turnover_violation = (observed - float(max_turnover)).clip(lower=0.0)
            metrics["turnover_violation_avg"] = float(turnover_violation.mean())
            metrics["turnover_violation_max"] = float(turnover_violation.max())
    else:
        metrics["max_turnover_cap_respected"] = True
        metrics["turnover_violation_avg"] = 0.0
        metrics["turnover_violation_max"] = 0.0

    if weights_by_date.empty:
        return metrics

    return metrics


def plot_nav(nav_series: pd.Series):
    """Plot NAV time series and return matplotlib figure/axes."""
    nav = _to_series(nav_series).dropna().astype(float).sort_index()
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.plot(nav.index, nav.values, label="NAV", linewidth=2)
    ax.set_title("Portfolio NAV")
    ax.set_xlabel("Date")
    ax.set_ylabel("NAV")
    ax.grid(True, alpha=0.3)
    ax.legend()
    fig.tight_layout()
    return fig, ax
