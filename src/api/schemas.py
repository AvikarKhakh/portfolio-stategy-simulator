"""Pydantic request/response models for the API."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class BacktestRequest(BaseModel):
    name: str | None = None
    tickers: list[str]
    benchmark: str = "SPY"
    start: date
    end: date
    rebalance: str = Field("M", pattern="^[DWM]$")
    lookback_days: int = 252
    risk_aversion: float = 1.0
    cost_bps: float = 0.0
    vol_cap: float | None = None
    max_turnover: float | None = None
    te_cap: float | None = None
    te_penalty: float | None = None
    hard_vol_cap: bool = False
    hard_max_turnover: bool = False
    hard_te_cap: bool = False


class BacktestCreateResponse(BaseModel):
    run_id: int


class BacktestRunResponse(BaseModel):
    run_id: int
    name: str | None
    status: str
    message: str | None
    config: dict[str, Any] | None = None
    metrics: dict[str, float] | None
    human_summary: str | None
    metric_key: str | None


class TimeseriesResponse(BaseModel):
    dates: list[str]
    nav: list[float]
    benchmark_nav: list[float]
    weights: dict[str, list[float]] = Field(default_factory=dict)
    turnover: list[float] = Field(default_factory=list)


class RunListItem(BaseModel):
    run_id: int
    name: str | None
    status: str
    started_at: str | None
    config: dict[str, Any] | None = None


class RunListResponse(BaseModel):
    runs: list[RunListItem]


class CompareRequest(BaseModel):
    run_ids: list[int] = Field(..., min_length=1)


class CompareRow(BaseModel):
    run_id: int
    name: str | None = None
    status: str
    message: str | None = None
    total_return: float | None = None
    CAGR: float | None = None
    Sharpe_ratio: float | None = None
    tracking_error: float | None = None
    information_ratio: float | None = None
    active_return_total: float | None = None
    annualized_volatility: float | None = None
    max_drawdown: float | None = None
    average_turnover: float | None = None


class CompareResponse(BaseModel):
    runs: list[CompareRow]


class ErrorResponse(BaseModel):
    detail: str
    extra: dict[str, Any] | None = None
