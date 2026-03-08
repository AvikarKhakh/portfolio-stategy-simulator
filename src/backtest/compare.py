"""Backtest run comparison utilities."""

from __future__ import annotations

import json
import pandas as pd
from sqlalchemy import select

from analytics.stress import historical_stress_scenarios
from backtest.report import generate_report
from storage import db
from storage.models import Asset, BacktestResult, BacktestRun, BacktestStress, BacktestWeight, Price


_METRIC_COLUMNS = [
    "total_return",
    "CAGR",
    "Sharpe_ratio",
    "tracking_error",
    "information_ratio",
    "active_return_total",
    "annualized_volatility",
    "max_drawdown",
    "average_turnover",
    "covid_crash_window_return",
    "worst_month_return",
    "worst_5_days_return",
]


def _load_run_timeseries(
    run_id: int,
) -> tuple[pd.Series, pd.DataFrame, pd.Series, float | None, dict[str, float], str | None, bool, bool, bool]:
    with db.SessionLocal() as session:
        run = session.get(BacktestRun, run_id)
        if run is None:
            raise ValueError(f"BacktestRun not found for id={run_id}")

        result_rows = session.scalars(
            select(BacktestResult).where(BacktestResult.run_id == run_id).order_by(BacktestResult.date.asc())
        ).all()
        if not result_rows:
            raise ValueError(f"No backtest results found for run_id={run_id}")

        nav_series = pd.Series(
            [float(row.nav) for row in result_rows],
            index=pd.to_datetime([row.date for row in result_rows]),
            name="nav",
            dtype=float,
        )

        turnover_series = pd.Series(
            [float(row.turnover) for row in result_rows],
            index=pd.to_datetime([row.date for row in result_rows]),
            name="turnover",
            dtype=float,
        )

        weight_stmt = (
            select(BacktestWeight.date, Asset.ticker, BacktestWeight.weight)
            .join(Asset, Asset.id == BacktestWeight.asset_id)
            .where(BacktestWeight.run_id == run_id)
            .order_by(BacktestWeight.date.asc())
        )
        weight_rows = session.execute(weight_stmt).all()

        stress_rows = session.scalars(
            select(BacktestStress).where(BacktestStress.run_id == run_id)
        ).all()

    if weight_rows:
        weights_frame = pd.DataFrame(weight_rows, columns=["date", "ticker", "weight"])
        weights_by_date = weights_frame.pivot(index="date", columns="ticker", values="weight")
        weights_by_date.index = pd.to_datetime(weights_by_date.index)
        weights_by_date = weights_by_date.sort_index()
    else:
        weights_by_date = pd.DataFrame()

    vol_cap: float | None = None
    benchmark: str | None = None
    hard_vol_cap = False
    hard_max_turnover = False
    hard_te_cap = False
    try:
        config = json.loads(run.config_json)
        if config.get("vol_cap") is not None:
            vol_cap = float(config["vol_cap"])
        benchmark = str(config.get("benchmark", "SPY"))
        hard_vol_cap = bool(config.get("hard_vol_cap", False))
        hard_max_turnover = bool(config.get("hard_max_turnover", False))
        hard_te_cap = bool(config.get("hard_te_cap", False))
    except Exception:
        vol_cap = None
        benchmark = "SPY"
        hard_vol_cap = False
        hard_max_turnover = False
        hard_te_cap = False

    persisted_stress = {row.scenario_name: float(row.scenario_return) for row in stress_rows}
    return (
        nav_series.sort_index(),
        weights_by_date,
        turnover_series.sort_index(),
        vol_cap,
        persisted_stress,
        benchmark,
        hard_vol_cap,
        hard_max_turnover,
        hard_te_cap,
    )


def _load_benchmark_nav(benchmark: str, dates: pd.DatetimeIndex) -> tuple[pd.Series, pd.Series]:
    if dates.empty:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    with db.SessionLocal() as session:
        rows = session.execute(
            select(Price.date, Price.adj_close)
            .join(Asset, Asset.id == Price.asset_id)
            .where(
                Asset.ticker == benchmark.upper(),
                Price.date >= dates.min().date(),
                Price.date <= dates.max().date(),
            )
            .order_by(Price.date.asc())
        ).all()
    if not rows:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    prices = pd.Series([float(r[1]) for r in rows], index=pd.to_datetime([r[0] for r in rows]), name="bench_px")
    shared_dates = dates.intersection(prices.index).sort_values()
    if shared_dates.empty:
        return pd.Series(dtype=float), pd.Series(dtype=float)
    prices = prices.loc[shared_dates]
    returns = prices.pct_change().fillna(0.0)
    nav = (1.0 + returns).cumprod()
    nav.name = "benchmark_nav"
    return nav, prices


def compare_backtest_runs(run_ids: list[int]) -> pd.DataFrame:
    """Return a comparison DataFrame of core metrics across run IDs."""
    if not run_ids:
        raise ValueError("run_ids must be non-empty.")

    rows: list[dict[str, float | int | str]] = []
    for run_id in run_ids:
        with db.SessionLocal() as session:
            run = session.get(BacktestRun, run_id)
            has_results = (
                session.scalar(select(BacktestResult.id).where(BacktestResult.run_id == run_id).limit(1)) is not None
            )

        if run is None:
            rows.append({"run_id": run_id, "name": None, "status": "missing_run", "message": "run_id not found"})
            continue

        if not has_results:
            if run.status == "failed":
                rows.append({"run_id": run_id, "name": run.name, "status": "failed", "message": run.message or ""})
            else:
                rows.append({"run_id": run_id, "name": run.name, "status": "missing_results", "message": "no BacktestResult rows"})
            continue

        if run.status == "failed" and has_results:
            effective_status = "success"
        else:
            effective_status = run.status

        try:
            (
                nav_series,
                weights_by_date,
                turnover_by_date,
                vol_cap,
                persisted_stress,
                benchmark,
                hard_vol_cap,
                hard_max_turnover,
                hard_te_cap,
            ) = _load_run_timeseries(run_id=run_id)
        except ValueError as exc:
            rows.append({"run_id": run_id, "name": run.name, "status": "missing_results", "message": str(exc)})
            continue

        benchmark_nav, benchmark_prices = _load_benchmark_nav(benchmark=benchmark or "SPY", dates=nav_series.index)
        metrics = generate_report(
            nav_series=nav_series,
            weights_by_date=weights_by_date,
            turnover_by_date=turnover_by_date,
            vol_cap=vol_cap,
            benchmark_nav_series=benchmark_nav,
            benchmark_price_series=benchmark_prices,
            hard_vol_cap=hard_vol_cap,
            hard_max_turnover=hard_max_turnover,
            hard_te_cap=hard_te_cap,
        )

        stress = persisted_stress
        if not stress:
            realized_returns = nav_series.pct_change().dropna()
            if realized_returns.empty:
                realized_returns = pd.Series([0.0], index=nav_series.index[:1], dtype=float)
            stress = historical_stress_scenarios(realized_returns)

        row = {
            "run_id": run_id,
            "name": run.name,
            "status": effective_status,
            "message": run.message or "",
            "total_return": float(metrics["total_return"]),
            "CAGR": float(metrics["CAGR"]),
            "Sharpe_ratio": float(metrics["Sharpe_ratio"]),
            "tracking_error": float(metrics["tracking_error"]),
            "information_ratio": float(metrics["information_ratio"]),
            "active_return_total": float(metrics["active_return_total"]),
            "annualized_volatility": float(metrics["annualized_volatility"]),
            "max_drawdown": float(metrics["max_drawdown"]),
            "average_turnover": float(metrics["average_turnover"]),
            "covid_crash_window_return": float(stress.get("covid_crash_window_return", 0.0)),
            "worst_month_return": float(stress.get("worst_month_return", 0.0)),
            "worst_5_days_return": float(stress.get("worst_5_days_return", 0.0)),
        }
        rows.append(row)
        

    comparison = pd.DataFrame(rows).set_index("run_id")
    if "status" not in comparison.columns:
        comparison["status"] = "success"
    if "name" not in comparison.columns:
        comparison["name"] = pd.NA
    if "message" not in comparison.columns:
        comparison["message"] = ""
    for col in _METRIC_COLUMNS:
        if col not in comparison.columns:
            comparison[col] = pd.NA
    ordered_columns = ["name", "status", "message", *_METRIC_COLUMNS]
    return comparison[ordered_columns]
