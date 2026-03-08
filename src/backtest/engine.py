"""Walk-forward backtesting engine."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import UTC, datetime

import pandas as pd
from sqlalchemy import select

from analytics.returns import compute_returns, trailing_window
from analytics.risk import cov_matrix
from analytics.stress import historical_stress_scenarios
from ingestion.yfinance_client import fetch_and_store_prices
from optimization.mean_variance import optimize_mean_variance
from storage import db
from storage.models import Asset, BacktestResult as BacktestResultRow, BacktestRun, Price
from storage.repo import (
    create_backtest_run,
    finish_backtest_run,
    store_backtest_results,
    store_backtest_stress,
)

from .costs import apply_linear_costs, turnover


def _annualized_portfolio_vol(weights: pd.Series, cov: pd.DataFrame) -> float:
    vec = weights.to_numpy(dtype=float)
    sigma = cov.loc[weights.index, weights.index].to_numpy(dtype=float)
    return float((vec @ sigma @ vec) ** 0.5 * (252.0**0.5))


@dataclass(frozen=True)
class BacktestConfig:
    tickers: list[str]
    start: str
    end: str
    rebalance_frequency: str = "M"
    lookback_days: int = 252
    risk_aversion: float = 1.0
    cost_bps: float = 0.0
    vol_cap: float | None = None
    max_turnover: float | None = None
    hard_vol_cap: bool = False
    hard_max_turnover: bool = False
    te_cap: float | None = None
    hard_te_cap: bool = False
    vol_penalty: float | None = None
    turnover_penalty: float | None = None
    te_penalty: float | None = None
    benchmark: str = "SPY"
    name: str | None = None


@dataclass
class BacktestResult:
    run_id: int
    nav: pd.Series
    weights: pd.DataFrame
    turnover: pd.Series
    predicted_vol: pd.Series
    benchmark_nav: pd.Series
    benchmark_prices: pd.Series
    active_returns: pd.Series


class BacktestEngine:
    """Minimal point-in-time walk-forward simulation loop."""

    def _load_prices(self, tickers: list[str], start_date: pd.Timestamp, end_date: pd.Timestamp) -> pd.DataFrame:
        normalized = [ticker.strip().upper() for ticker in tickers]
        with db.SessionLocal() as session:
            stmt = (
                select(Asset.ticker, Price.date, Price.adj_close)
                .join(Price, Price.asset_id == Asset.id)
                .where(
                    Asset.ticker.in_(normalized),
                    Price.date >= start_date.date(),
                    Price.date <= end_date.date(),
                )
                .order_by(Price.date.asc())
            )
            rows = session.execute(stmt).all()

        if not rows:
            raise ValueError("No price rows found for requested tickers/date range.")

        frame = pd.DataFrame(rows, columns=["ticker", "date", "adj_close"])
        pivoted = frame.pivot(index="date", columns="ticker", values="adj_close")
        pivoted.index = pd.to_datetime(pivoted.index)
        pivoted = pivoted.sort_index().dropna(how="any")

        missing = set(normalized) - set(pivoted.columns)
        if missing:
            raise ValueError(f"Missing prices for tickers: {sorted(missing)}")

        return pivoted[normalized]

    def _ensure_prices(self, tickers: list[str], start_date: pd.Timestamp, end_date: pd.Timestamp) -> None:
        needed = [ticker.strip().upper() for ticker in tickers]
        with db.SessionLocal() as session:
            found = session.execute(
                select(Asset.ticker)
                .join(Price, Price.asset_id == Asset.id)
                .where(
                    Asset.ticker.in_(needed),
                    Price.date >= start_date.date(),
                    Price.date <= end_date.date(),
                )
                .distinct()
            ).scalars().all()
        missing = sorted(set(needed) - set(found))
        if missing:
            fetch_and_store_prices(
                tickers=missing,
                start=start_date.date().isoformat(),
                end=end_date.date().isoformat(),
            )

    def _monthly_rebalance_dates(self, prices: pd.DataFrame, start_ts: pd.Timestamp, end_ts: pd.Timestamp) -> list[pd.Timestamp]:
        in_range = prices.loc[(prices.index >= start_ts) & (prices.index <= end_ts)]
        if in_range.empty:
            return []
        grouped = in_range.groupby(in_range.index.to_period("M"))
        dates = [group.index.min() for _, group in grouped]
        return [pd.Timestamp(d) for d in dates]

    def run(self, config: BacktestConfig, run_id: int | None = None) -> BacktestResult:
        """Execute a backtest run and return in-memory NAV/weights/turnover."""
        db.init_db()
        if run_id is None:
            with db.SessionLocal() as session:
                run_id = create_backtest_run(session=session, config_dict=asdict(config), name=config.name)
                session.commit()
        else:
            with db.SessionLocal() as session:
                run = session.get(BacktestRun, run_id)
                if run is None:
                    raise ValueError(f"BacktestRun not found for id={run_id}")
                run.status = "running"
                run.started_at = datetime.now(UTC)
                run.message = None
                session.commit()

        results_stored = False
        try:
            if config.rebalance_frequency != "M":
                raise ValueError("Only monthly ('M') rebalance_frequency is currently supported.")

            start_ts = pd.Timestamp(config.start)
            end_ts = pd.Timestamp(config.end)
            load_start = start_ts - pd.Timedelta(days=config.lookback_days)
            universe = list(dict.fromkeys([*config.tickers, config.benchmark]))
            self._ensure_prices(universe, start_date=load_start, end_date=end_ts)
            prices = self._load_prices(config.tickers, start_date=load_start, end_date=end_ts)
            daily_asset_returns = compute_returns(prices, method="simple")
            benchmark_prices = self._load_prices([config.benchmark], start_date=load_start, end_date=end_ts)
            benchmark_price_series = benchmark_prices.iloc[:, 0].dropna().sort_index()

            rebalance_dates = self._monthly_rebalance_dates(prices=prices, start_ts=start_ts, end_ts=end_ts)
            if not rebalance_dates:
                raise ValueError("No rebalance dates available in requested window.")

            nav = 1.0
            nav_points: list[tuple[pd.Timestamp, float]] = []
            weight_rows: list[pd.Series] = []
            turnover_rows: list[tuple[pd.Timestamp, float]] = []
            predicted_vol_rows: list[tuple[pd.Timestamp, float]] = []
            fallback_events: list[str] = []
            results_stored = False

            prev_w = pd.Series(0.0, index=prices.columns)

            for i, rebalance_date in enumerate(rebalance_dates):
                trailing_prices = trailing_window(prices, end_date=rebalance_date, lookback_days=config.lookback_days)
                if trailing_prices.shape[0] < 2:
                    continue

                trailing_returns = compute_returns(trailing_prices, method="simple")
                if trailing_returns.empty:
                    continue

                exp_returns = trailing_returns.mean()
                cov = cov_matrix(trailing_returns, method="sample")
                optimized = optimize_mean_variance(
                    exp_returns=exp_returns,
                    cov=cov,
                    risk_aversion=config.risk_aversion,
                    weight_bounds=(0.0, 1.0),
                    vol_cap=config.vol_cap,
                    max_turnover=config.max_turnover,
                    prev_weights=prev_w,
                    te_cap=config.te_cap,
                    bench_weights=pd.Series(1.0 / len(prices.columns), index=prices.columns),
                    hard_vol_cap=config.hard_vol_cap,
                    hard_max_turnover=config.hard_max_turnover,
                    hard_te_cap=config.hard_te_cap,
                    vol_penalty=(
                        config.vol_penalty
                        if config.vol_penalty is not None
                        else (50.0 if config.vol_cap is not None and not config.hard_vol_cap else None)
                    ),
                    turnover_penalty=(
                        config.turnover_penalty
                        if config.turnover_penalty is not None
                        else (50.0 if config.max_turnover is not None and not config.hard_max_turnover else None)
                    ),
                    te_penalty=(
                        config.te_penalty
                        if config.te_penalty is not None
                        else (50.0 if config.te_cap is not None and not config.hard_te_cap else None)
                    ),
                    return_fallback=True,
                )
                new_w, fallback_flag = optimized
                if fallback_flag != "none":
                    fallback_events.append(f"{rebalance_date.date()}: {fallback_flag}")

                to = turnover(prev_w, new_w)
                nav = apply_linear_costs(nav=nav, turnover=to, cost_bps=config.cost_bps)
                predicted_vol_rows.append((rebalance_date, _annualized_portfolio_vol(new_w, cov)))

                weight_rows.append(new_w.rename(rebalance_date))
                turnover_rows.append((rebalance_date, to))
                nav_points.append((rebalance_date, nav))

                next_boundary = end_ts if i == len(rebalance_dates) - 1 else rebalance_dates[i + 1]
                period_returns = daily_asset_returns.loc[
                    (daily_asset_returns.index > rebalance_date) & (daily_asset_returns.index <= next_boundary)
                ]
                for day, row in period_returns.iterrows():
                    day_ret = float((new_w * row).sum())
                    nav *= 1.0 + day_ret
                    nav_points.append((pd.Timestamp(day), nav))

                prev_w = new_w

            if not nav_points:
                raise ValueError("Backtest produced no NAV points; insufficient lookback history.")

            nav_series = pd.Series(
                data=[value for _, value in nav_points],
                index=pd.to_datetime([idx for idx, _ in nav_points]),
                name="nav",
            )
            nav_series = nav_series[~nav_series.index.duplicated(keep="last")].sort_index()
            if benchmark_price_series.empty:
                benchmark_nav_series = pd.Series(dtype=float, name="benchmark_nav")
                shared_dates = nav_series.index
                benchmark_price_shared = pd.Series(dtype=float, name="benchmark_price")
            else:
                shared_dates = nav_series.index.intersection(benchmark_price_series.index).sort_values()
                if shared_dates.empty:
                    benchmark_nav_series = pd.Series(dtype=float, name="benchmark_nav")
                    benchmark_price_shared = pd.Series(dtype=float, name="benchmark_price")
                else:
                    nav_series = nav_series.loc[shared_dates]
                    benchmark_price_shared = benchmark_price_series.loc[shared_dates].copy()
                    benchmark_returns_shared = benchmark_price_shared.pct_change().fillna(0.0)
                    benchmark_nav_series = (1.0 + benchmark_returns_shared).cumprod()
                    benchmark_nav_series.name = "benchmark_nav"

            weights_df = pd.DataFrame(weight_rows)
            if not weights_df.empty:
                weights_df.index = pd.to_datetime(weights_df.index)
                weights_df = weights_df.sort_index()

            turnover_series = pd.Series(
                data=[value for _, value in turnover_rows],
                index=pd.to_datetime([idx for idx, _ in turnover_rows]),
                name="turnover",
                dtype=float,
            ).sort_index()
            # Align turnover with stored per-day BacktestResult rows so reporting and compare use the same definition.
            turnover_series = turnover_series.reindex(nav_series.index, fill_value=0.0)
            predicted_vol_series = pd.Series(
                data=[value for _, value in predicted_vol_rows],
                index=pd.to_datetime([idx for idx, _ in predicted_vol_rows]),
                name="predicted_vol",
                dtype=float,
            ).sort_index()

            realized_returns = nav_series.pct_change().dropna()
            if realized_returns.empty:
                realized_returns = pd.Series([0.0], index=nav_series.index[:1], dtype=float)
            stress_scenarios = historical_stress_scenarios(realized_returns)

            with db.SessionLocal() as session:
                store_backtest_results(
                    session=session,
                    run_id=run_id,
                    nav_series=nav_series,
                    weights_by_date=weights_df,
                    turnover_by_date=turnover_series,
                )
                store_backtest_stress(session=session, run_id=run_id, scenarios=stress_scenarios)
                message = None
                status = "success"
                cap_mode = "hard caps" if (config.hard_vol_cap or config.hard_max_turnover or config.hard_te_cap) else "soft caps"
                message_parts = [cap_mode]
                if fallback_events:
                    message_parts.append("fallback: " + "; ".join(fallback_events))
                message = "; ".join(message_parts)
                finish_backtest_run(session=session, run_id=run_id, status=status, message=message)
                session.commit()
                results_stored = True

            return BacktestResult(
                run_id=run_id,
                nav=nav_series,
                weights=weights_df,
                turnover=turnover_series,
                predicted_vol=predicted_vol_series,
                benchmark_nav=benchmark_nav_series,
                benchmark_prices=benchmark_price_shared,
                active_returns=(
                    pd.concat([nav_series.pct_change(), benchmark_nav_series.pct_change()], axis=1, join="inner")
                    .dropna()
                    .pipe(lambda x: x.iloc[:, 0] - x.iloc[:, 1])
                ),
            )
        except Exception as exc:
            with db.SessionLocal() as session:
                stored_count = session.scalar(
                    select(BacktestResultRow.id).where(BacktestResultRow.run_id == run_id).limit(1)
                )
                has_results = stored_count is not None
                if not has_results and not results_stored:
                    finish_backtest_run(session=session, run_id=run_id, status="failed", message=str(exc)[:512])
                session.commit()
            raise
