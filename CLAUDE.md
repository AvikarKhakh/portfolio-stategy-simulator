# Portfolio Optimizer

## Project Goal
Build a portfolio optimizer that proposes tradable allocations and evaluates them through historical backtests under realistic risk and cost assumptions.

## Working Instructions
- Read this file before making any code changes.
- All new code and modifications must align with the architecture and spec sections below.
- If a change requires architecture or spec updates, update this file **before** implementing code.
- If code and docs diverge, bring this file back in sync immediately as part of the same task.
- Do not introduce new modules, interfaces, or data flows that conflict with the architecture below.
- Do not implement behavior outside the agreed scope unless this file is updated first.
- This file is the single source of truth for implementation decisions.

---

## Tech Stack
- **Backend**: Python 3.11+, FastAPI, SQLAlchemy, cvxpy, pandas, numpy
- **Frontend**: React 18 + TypeScript (Vite), Tailwind CSS, Recharts
- **Data**: yfinance for market data
- **Database**: SQLite (stored at `data/portfolio.db`)
- **Testing**: pytest

## Setup

```bash
# Install Python dependencies
pip install fastapi uvicorn sqlalchemy pandas numpy cvxpy yfinance

# Run the API server (from src/)
cd src && python -m api.main
# Serves at http://localhost:8000

# Run the frontend (requires Node 18+)
cd web && npm install && npm run dev
# Serves at http://localhost:5173

# Run tests
python -m pytest tests/ -q
```

## CLI Commands

Run from `src/` directory:

```bash
# Ingest market data
python -m cli ingest --tickers AAPL MSFT NVDA --start 2020-01-01 --end 2024-01-01

# Run a backtest
python -m cli backtest --tickers AAPL MSFT NVDA --start 2020-01-01 --end 2024-01-01 \
  --benchmark SPY --lookback 120 --risk-aversion 1.0 --cost-bps 10 \
  --vol-cap 0.20 --name "my-strategy"

# Compare past runs
python -m cli compare --run-ids 1 2 3
```

### Backtest CLI Flags
| Flag | Default | Description |
|------|---------|-------------|
| `--rebalance` | `M` | Rebalance frequency (M only in v1) |
| `--lookback` | `90` | Trailing lookback window in days |
| `--risk-aversion` | `1.0` | Mean-variance risk aversion parameter |
| `--cost-bps` | `0.0` | Linear transaction cost in basis points |
| `--vol-cap` | None | Annualized volatility cap |
| `--hard-vol-cap` | off | Enforce vol cap as hard constraint |
| `--max-turnover` | None | Max turnover per rebalance (L1 weight change) |
| `--hard-max-turnover` | off | Enforce turnover cap as hard constraint |
| `--te-cap` | None | Tracking error cap (annualized) |
| `--te-penalty` | `10.0` | Soft tracking error violation penalty |
| `--hard-te-cap` | off | Enforce TE cap as hard constraint |
| `--benchmark` | `SPY` | Benchmark ticker |
| `--name` | None | Optional backtest run label |

## API Endpoints

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/backtests` | Create and run a backtest (async) |
| GET | `/api/runs` | List all backtest runs |
| GET | `/api/runs/{run_id}` | Get run details, metrics, and explanation |
| GET | `/api/runs/{run_id}/timeseries` | Get NAV, benchmark, weights, turnover series |
| POST | `/api/compare` | Compare metrics across multiple runs |

---

## Architecture

### Data Flow
```text
[Data Sources]
      |
      v
[Data Ingestion] --> [Storage: Raw/Clean]
      |                     |
      v                     v
 [Analytics] ---------> [Optimization]
      |                     |
      +---- features -------+
                            v
                     [Backtesting Engine]
                            |
                            v
                   [Storage: Results/Metrics]
                            |
                            v
                      [API / Web UI]
```

### Source Layout
- `src/ingestion/` — Market data fetching
  - `yfinance_client.py` — yfinance adapter, stores raw prices via repo
- `src/storage/` — Persistence layer (SQLite + SQLAlchemy)
  - `db.py` — Engine, SessionLocal, init_db()
  - `models.py` — ORM models: Asset, Price, IngestRun, BacktestRun, BacktestResult, BacktestWeight, BacktestStress
  - `repo.py` — Read/write helpers: get_or_create_asset, upsert_prices, create/finish runs, store results
- `src/analytics/` — Metric computation and optimizer input preparation
  - `returns.py` — compute_returns (log/simple), trailing_window
  - `risk.py` — cov_matrix (sample/ewma), annualize_vol, tracking_error, rolling_tracking_error
  - `stress.py` — historical_stress_scenarios (worst 5 days, worst month, COVID crash window)
- `src/optimization/` — Portfolio weight solvers
  - `mean_variance.py` — cvxpy-based mean-variance optimizer with constraint fallback chain
- `src/backtest/` — Walk-forward simulation
  - `engine.py` — BacktestConfig, BacktestEngine, BacktestResult dataclasses and simulation loop
  - `costs.py` — Transaction cost and turnover models
  - `compare.py` — Multi-run comparison with persisted stress scenarios
  - `report.py` — Performance metrics: CAGR, Sharpe, drawdown, tracking error, etc.
  - `explain.py` — Plain-English summaries and metric key
- `src/api/` — FastAPI backend
  - `main.py` — App factory with CORS, uvicorn runner
  - `routes.py` — API endpoints (backtests, runs, timeseries, compare)
  - `schemas.py` — Pydantic request/response models
- `src/cli.py` — Command-line interface (ingest, backtest, compare)
- `web/` — React + TypeScript frontend
  - `src/App.tsx` — Main app with polling, run history, results display
  - `src/components/BacktestForm.tsx` — Strategy configuration form
  - `src/components/ResultsPanel.tsx` — Metrics cards, NAV chart, weight allocation chart
  - `src/components/RunHistory.tsx` — Past runs sidebar

### Key Implementation Details

#### Optimizer Fallback Chain
When hard constraints make the problem infeasible, the optimizer relaxes constraints in order:
1. Try with all requested constraints
2. Drop vol cap (if hard)
3. Drop max turnover (if hard)
4. Drop TE cap (if hard)
5. Drop all hard constraints
6. Project previous weights to feasible set
7. Fall back to equal-weight portfolio

The fallback status is tracked and can be returned via `return_fallback=True`.

#### Soft vs Hard Constraints
- **Soft** (default): Violations are penalized in the objective function
- **Hard**: Enforced as strict optimizer constraints (may cause infeasibility)
- Applies to: vol cap, max turnover, tracking error cap

#### Trade Execution Timing
Trades execute at adjusted close prices. For rebalance date `t`, all model inputs use data with date `< t` (strict point-in-time). Portfolio returns between rebalances use actual adjusted close returns.

---

## Specification

### Core Capabilities

#### Portfolio Optimization
- Mean-variance objective with configurable risk aversion
- Fully invested constraint (`sum(weights) = 1`)
- Long-only by default; configurable per-asset bounds
- Soft/hard volatility cap, turnover limit, and tracking error cap

#### Historical Backtesting
- Walk-forward with monthly rebalancing
- Trailing lookback window for estimator inputs
- Transaction costs in basis points on traded notional
- Output: NAV, weights, turnover, predicted volatility time series
- Stress scenarios: worst 5 days, worst month, COVID crash window

#### Estimators
- Expected returns: historical mean (default), EWMA (optional, implemented)
- Covariance: sample covariance (default), EWMA (optional, implemented)
- Shrinkage estimators: out of scope for v1

#### Market Data
- Adjusted close prices by default for return calculations
- Trading calendar: intersection of available dates across assets
- Forward-fill disallowed for return computation unless explicitly configured

### Outputs
- Optimized weights per rebalance date
- Performance metrics: CAGR, annualized volatility, Sharpe, max drawdown, turnover, tracking error, information ratio, active return
- Benchmark comparison (default: SPY)
- Plain-English performance summary
- Stress test results

### Quality
- Deterministic runs given same input/config
- Point-in-time slicing enforced strictly (date `< t` for rebalance date `t`)
- Unit tests for optimizer constraints, cost model, and metrics

### Non-Goals (v1)
- Intraday execution modeling
- Market impact/slippage based on order book simulation
- Live trading connectivity
- Covariance shrinkage estimators
- Sector/group exposure limits
- Max drawdown constraint in optimizer
- Fixed ticket costs per asset
- Daily/weekly rebalancing support
