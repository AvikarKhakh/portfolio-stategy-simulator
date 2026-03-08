"""Command-line interface for data ingestion and backtesting."""

from __future__ import annotations

import argparse
import json

from backtest.compare import compare_backtest_runs
from backtest.engine import BacktestConfig, BacktestEngine
from backtest.explain import explain_metric_key, explain_report
from backtest.report import generate_report
from ingestion.yfinance_client import fetch_and_store_prices


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="portfolio-optimizer")
    subparsers = parser.add_subparsers(dest="command", required=True)

    ingest = subparsers.add_parser("ingest", help="Fetch and store market data")
    ingest.add_argument("--tickers", nargs="+", required=True, help="Ticker symbols, e.g. AAPL MSFT")
    ingest.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    ingest.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")

    backtest = subparsers.add_parser("backtest", help="Run walk-forward backtest")
    backtest.add_argument("--tickers", nargs="+", required=True, help="Ticker symbols, e.g. AAPL MSFT")
    backtest.add_argument("--name", required=False, default=None, help="Optional backtest run label")
    backtest.add_argument("--benchmark", required=False, default="SPY", help="Benchmark ticker (default: SPY)")
    backtest.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    backtest.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    backtest.add_argument(
        "--rebalance",
        "--rebalance-frequency",
        dest="rebalance_frequency",
        default="M",
        help="Rebalance frequency (currently supports M)",
    )
    backtest.add_argument(
        "--lookback",
        "--lookback-days",
        dest="lookback_days",
        type=int,
        default=90,
        help="Trailing lookback window in days",
    )
    backtest.add_argument(
        "--risk-aversion",
        dest="risk_aversion",
        type=float,
        default=1.0,
        help="Mean-variance risk aversion parameter",
    )
    backtest.add_argument(
        "--cost-bps",
        dest="cost_bps",
        type=float,
        default=0.0,
        help="Linear transaction cost in basis points",
    )
    backtest.add_argument(
        "--vol-cap",
        dest="vol_cap",
        type=float,
        default=None,
        help="Optional annualized volatility cap",
    )
    backtest.add_argument(
        "--hard-vol-cap",
        dest="hard_vol_cap",
        action="store_true",
        help="Enforce vol cap as hard constraint (default is soft cap)",
    )
    backtest.add_argument(
        "--max-turnover",
        dest="max_turnover",
        type=float,
        default=None,
        help="Optional max turnover per rebalance (L1 weight change)",
    )
    backtest.add_argument(
        "--hard-max-turnover",
        dest="hard_max_turnover",
        action="store_true",
        help="Enforce turnover cap as hard constraint (default is soft cap)",
    )
    backtest.add_argument(
        "--te-cap",
        dest="te_cap",
        type=float,
        default=None,
        help="Optional tracking-error cap (annualized)",
    )
    backtest.add_argument(
        "--te-penalty",
        dest="te_penalty",
        type=float,
        default=10.0,
        help="Soft tracking-error violation penalty (default: 10)",
    )
    backtest.add_argument(
        "--hard-te-cap",
        dest="hard_te_cap",
        action="store_true",
        help="Enforce TE cap as hard constraint (default is soft cap)",
    )

    compare = subparsers.add_parser("compare", help="Compare persisted backtest runs")
    compare.add_argument("--run-ids", nargs="+", required=True, type=int, help="Run IDs, e.g. 1 2 3")

    return parser.parse_args()


def main() -> int:
    args = _parse_args()

    if args.command == "ingest":
        run_id = fetch_and_store_prices(
            tickers=args.tickers,
            start=args.start,
            end=args.end,
        )
        print(f"Ingestion completed. run_id={run_id}")
        return 0

    if args.command == "backtest":
        engine = BacktestEngine()
        result = engine.run(
            BacktestConfig(
                tickers=args.tickers,
                start=args.start,
                end=args.end,
                rebalance_frequency=args.rebalance_frequency,
                lookback_days=args.lookback_days,
                risk_aversion=args.risk_aversion,
                cost_bps=args.cost_bps,
                vol_cap=args.vol_cap,
                max_turnover=args.max_turnover,
                hard_vol_cap=args.hard_vol_cap,
                hard_max_turnover=args.hard_max_turnover,
                te_cap=args.te_cap,
                hard_te_cap=args.hard_te_cap,
                te_penalty=args.te_penalty,
                benchmark=args.benchmark,
                name=args.name,
            )
        )
        metrics = generate_report(
            nav_series=result.nav,
            weights_by_date=result.weights,
            turnover_by_date=result.turnover,
            vol_cap=args.vol_cap,
            max_turnover=args.max_turnover,
            predicted_vol_by_date=result.predicted_vol,
            hard_vol_cap=args.hard_vol_cap,
            hard_max_turnover=args.hard_max_turnover,
            benchmark_nav_series=result.benchmark_nav,
            benchmark_price_series=result.benchmark_prices,
            hard_te_cap=args.hard_te_cap,
        )
        print(json.dumps(metrics, indent=2, sort_keys=True))
        print("\n=== HUMAN SUMMARY ===")
        print(explain_report(metrics=metrics, initial_capital=10000))
        print("\n=== METRIC KEY ===")
        print(explain_metric_key(metrics=metrics))
        return 0

    if args.command == "compare":
        comparison = compare_backtest_runs(run_ids=args.run_ids)
        comparison = comparison.sort_values("Sharpe_ratio", ascending=False)
        print(comparison.to_string(float_format=lambda x: f"{x:.6f}"))
        return 0

    raise ValueError(f"Unknown command: {args.command}")


if __name__ == "__main__":
    raise SystemExit(main())
