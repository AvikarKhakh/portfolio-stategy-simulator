from __future__ import annotations

import json
import re
from datetime import UTC, datetime

import pandas as pd
from fastapi import APIRouter, BackgroundTasks, HTTPException, status
from sqlalchemy import select

from backtest.compare import _load_benchmark_nav, _load_run_timeseries
from backtest.engine import BacktestConfig, BacktestEngine
from backtest.explain import explain_metric_key, explain_report
from backtest.report import generate_report
from storage import db
from storage.models import BacktestResult, BacktestRun

from .schemas import (
    BacktestCreateResponse,
    BacktestRequest,
    BacktestRunResponse,
    CompareRequest,
    CompareResponse,
    CompareRow,
    RunListItem,
    RunListResponse,
    TimeseriesResponse,
)

router = APIRouter(prefix="/api")


def _serialize_dates(index: pd.DatetimeIndex) -> list[str]:
    return [ts.date().isoformat() for ts in index]


def _normalize_tickers(tickers: list[str]) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for entry in tickers:
        for raw in re.split(r"[,\s]+", entry):
            value = raw.strip().upper()
            if value.startswith("$"):
                value = value[1:]
            if not value or value in seen:
                continue
            normalized.append(value)
            seen.add(value)
    return normalized


def _normalized_request(request: BacktestRequest) -> BacktestRequest:
    return request.model_copy(update={"tickers": _normalize_tickers(request.tickers)})


def _get_run_or_404(run_id: int) -> BacktestRun:
    with db.SessionLocal() as session:
        run = session.get(BacktestRun, run_id)
        if run is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Run not found")
        return run


def _set_run_status(run_id: int, status_value: str, message: str | None = None) -> None:
    with db.SessionLocal() as session:
        run = session.get(BacktestRun, run_id)
        if run is None:
            return
        run.status = status_value
        if message is not None:
            run.message = message
        session.commit()


def _build_metrics_and_summary(
    run_id: int,
) -> tuple[dict[str, float] | None, str | None, str | None]:
    with db.SessionLocal() as session:
        has_results = (
            session.scalar(select(BacktestResult.id).where(BacktestResult.run_id == run_id).limit(1)) is not None
        )
    if not has_results:
        return None, None, None

    (
        nav_series,
        weights_by_date,
        turnover_by_date,
        vol_cap,
        _stress,
        benchmark,
        hard_vol_cap,
        hard_max_turnover,
        hard_te_cap,
    ) = _load_run_timeseries(run_id=run_id)
    benchmark_nav, benchmark_prices = _load_benchmark_nav(
        benchmark=benchmark or "SPY", dates=nav_series.index
    )
    report = generate_report(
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
    metrics = {
        key: float(value)
        for key, value in report.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }
    human_summary = explain_report(metrics=metrics, initial_capital=10000)
    metric_key = explain_metric_key(metrics=metrics)
    return metrics, human_summary, metric_key


def execute_backtest_run(run_id: int, request: BacktestRequest) -> None:
    _set_run_status(run_id, "running")
    engine = BacktestEngine()
    normalized = _normalized_request(request)
    config = BacktestConfig(
        tickers=normalized.tickers,
        start=normalized.start.isoformat(),
        end=normalized.end.isoformat(),
        rebalance_frequency=normalized.rebalance,
        lookback_days=normalized.lookback_days,
        risk_aversion=normalized.risk_aversion,
        cost_bps=normalized.cost_bps,
        vol_cap=normalized.vol_cap,
        max_turnover=normalized.max_turnover,
        hard_vol_cap=normalized.hard_vol_cap,
        hard_max_turnover=normalized.hard_max_turnover,
        te_cap=normalized.te_cap,
        hard_te_cap=normalized.hard_te_cap,
        te_penalty=normalized.te_penalty,
        benchmark=normalized.benchmark,
        name=normalized.name,
    )
    try:
        engine.run(config=config, run_id=run_id)
    except Exception as exc:  # pragma: no cover - best effort status update
        _set_run_status(run_id, "failed", message=str(exc)[:512])


@router.post("/backtests", response_model=BacktestCreateResponse)
async def create_backtest(request: BacktestRequest, background_tasks: BackgroundTasks) -> BacktestCreateResponse:
    db.init_db()
    normalized = _normalized_request(request)
    now = datetime.now(UTC)
    config_dict = json.loads(normalized.model_dump_json())
    with db.SessionLocal() as session:
        run = BacktestRun(
            name=normalized.name,
            started_at=now,
            finished_at=None,
            config_json=json.dumps(config_dict, sort_keys=True, default=str),
            status="queued",
            message=None,
        )
        session.add(run)
        session.commit()
        session.refresh(run)

    background_tasks.add_task(execute_backtest_run, run.id, normalized)
    return BacktestCreateResponse(run_id=run.id)


@router.get("/runs", response_model=RunListResponse)
async def list_runs() -> RunListResponse:
    db.init_db()
    with db.SessionLocal() as session:
        rows = session.scalars(
            select(BacktestRun).order_by(BacktestRun.id.desc())
        ).all()

    items = []
    for run in rows:
        config = None
        try:
            config = json.loads(run.config_json)
        except Exception:
            pass
        items.append(
            RunListItem(
                run_id=run.id,
                name=run.name,
                status=run.status,
                started_at=run.started_at.isoformat() if run.started_at else None,
                config=config,
            )
        )
    return RunListResponse(runs=items)


@router.get("/runs/{run_id}", response_model=BacktestRunResponse)
async def get_run(run_id: int) -> BacktestRunResponse:
    run = _get_run_or_404(run_id)

    config = None
    try:
        config = json.loads(run.config_json)
    except Exception:
        pass

    metrics, human_summary, metric_key = _build_metrics_and_summary(run_id)

    return BacktestRunResponse(
        run_id=run.id,
        name=run.name,
        status=run.status,
        message=run.message,
        config=config,
        metrics=metrics,
        human_summary=human_summary,
        metric_key=metric_key,
    )


@router.get("/runs/{run_id}/timeseries", response_model=TimeseriesResponse)
async def get_run_timeseries(run_id: int) -> TimeseriesResponse:
    _get_run_or_404(run_id)
    try:
        (
            nav_series,
            weights_by_date,
            turnover_by_date,
            _vol_cap,
            _stress,
            benchmark,
            _hard_vol_cap,
            _hard_max_turnover,
            _hard_te_cap,
        ) = _load_run_timeseries(run_id=run_id)
    except ValueError:
        return TimeseriesResponse(dates=[], nav=[], benchmark_nav=[], weights={}, turnover=[])
    benchmark_nav, _benchmark_prices = _load_benchmark_nav(benchmark=benchmark or "SPY", dates=nav_series.index)

    weights_dict: dict[str, list[float]] = {}
    if not weights_by_date.empty:
        # Forward-fill weights to every trading day so the frontend can align with daily NAV
        weights_daily = weights_by_date.reindex(nav_series.index).ffill().fillna(0.0)
        for ticker in weights_daily.columns:
            weights_dict[str(ticker)] = [float(v) for v in weights_daily[ticker].tolist()]

    return TimeseriesResponse(
        dates=_serialize_dates(nav_series.index),
        nav=[float(x) for x in nav_series.tolist()],
        benchmark_nav=[float(x) for x in benchmark_nav.tolist()],
        weights=weights_dict,
        turnover=[float(x) for x in turnover_by_date.tolist()] if not turnover_by_date.empty else [],
    )


@router.post("/compare", response_model=CompareResponse)
async def compare_runs(request: CompareRequest) -> CompareResponse:
    db.init_db()
    rows: list[CompareRow] = []

    for run_id in request.run_ids:
        with db.SessionLocal() as session:
            run = session.get(BacktestRun, run_id)
        if run is None:
            rows.append(CompareRow(run_id=run_id, status="not_found", message="Run not found"))
            continue

        metrics, _summary, _key = _build_metrics_and_summary(run_id)
        if metrics is None:
            rows.append(CompareRow(run_id=run_id, name=run.name, status=run.status, message=run.message))
            continue

        rows.append(
            CompareRow(
                run_id=run_id,
                name=run.name,
                status=run.status,
                total_return=metrics.get("total_return"),
                CAGR=metrics.get("CAGR"),
                Sharpe_ratio=metrics.get("Sharpe_ratio"),
                tracking_error=metrics.get("tracking_error"),
                information_ratio=metrics.get("information_ratio"),
                active_return_total=metrics.get("active_return_total"),
                annualized_volatility=metrics.get("annualized_volatility"),
                max_drawdown=metrics.get("max_drawdown"),
                average_turnover=metrics.get("average_turnover"),
            )
        )

    return CompareResponse(runs=rows)
