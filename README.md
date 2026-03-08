# Portfolio Strategy Simulator

A full-stack portfolio optimizer that designs tradable allocations using mean-variance optimization and evaluates them through historical walk-forward backtests with realistic risk constraints and transaction costs.

## What It Does

- **Optimize** portfolio weights using configurable mean-variance optimization with cvxpy
- **Backtest** strategies with walk-forward simulation, point-in-time data slicing, and transaction costs
- **Compare** multiple strategies side-by-side with key performance metrics
- **Visualize** results through an interactive web UI with NAV charts and weight allocation breakdowns

## Features

- Mean-variance optimization with soft/hard constraints (volatility cap, turnover limit, tracking error)
- Automatic constraint relaxation when problems are infeasible
- Benchmark comparison (default: SPY) with tracking error and information ratio
- Stress testing (worst 5-day, worst month, COVID crash window returns)
- Plain-English performance summaries
- Run history with the ability to reload and compare past backtests
- Full REST API for programmatic access

## Tech Stack

| Layer | Technology |
|-------|-----------|
| Optimization | Python, cvxpy, numpy, pandas |
| Backend API | FastAPI, SQLAlchemy, SQLite |
| Frontend | React 18, TypeScript, Tailwind CSS, Recharts |
| Data | yfinance |
| Testing | pytest |

## Quick Start

### Prerequisites
- Python 3.11+
- Node.js 18+ (for the web UI)

### Setup

```bash
# Install Python dependencies
pip install fastapi uvicorn sqlalchemy pandas numpy cvxpy yfinance

# Start the API server
cd src && python -m api.main
# API at http://localhost:8000

# In another terminal, start the frontend
cd web && npm install && npm run dev
# UI at http://localhost:5173
```

### CLI Usage

```bash
cd src

# Ingest market data
python -m cli ingest --tickers AAPL MSFT NVDA GOOGL --start 2020-01-01 --end 2024-01-01

# Run a backtest
python -m cli backtest --tickers AAPL MSFT NVDA GOOGL --start 2020-01-01 --end 2024-01-01 \
  --benchmark SPY --lookback 120 --risk-aversion 1.0 --cost-bps 10

# Compare runs
python -m cli compare --run-ids 1 2
```

## API

| Method | Endpoint | Description |
|--------|----------|-------------|
| `POST` | `/api/backtests` | Create and run a backtest (async) |
| `GET` | `/api/runs` | List all backtest runs |
| `GET` | `/api/runs/{id}` | Get metrics, explanation, and config |
| `GET` | `/api/runs/{id}/timeseries` | Get NAV, weights, turnover series |
| `POST` | `/api/compare` | Compare multiple runs |

## Architecture

```
Data Sources -> Ingestion -> Storage (SQLite)
                                |
                            Analytics -> Optimization (cvxpy)
                                |
                          Backtest Engine
                                |
                        Storage (Results)
                                |
                          API / Web UI
```

Each module is independently testable. The optimizer uses strict point-in-time data slicing to prevent look-ahead bias.

## Project Structure

```
src/
  ingestion/     # yfinance data fetching
  storage/       # SQLAlchemy models and repos
  analytics/     # Returns, risk, stress testing
  optimization/  # cvxpy mean-variance solver
  backtest/      # Walk-forward engine, reporting, comparison
  api/           # FastAPI endpoints
  cli.py         # Command-line interface
web/             # React + TypeScript frontend
tests/           # pytest test suite
data/            # SQLite database (auto-created)
```

## Key Design Decisions

- **Point-in-time slicing**: For rebalance date `t`, all inputs use data with date `< t` only
- **Adjusted close**: Returns computed from adjusted close to handle splits/dividends
- **Constraint fallback**: Optimizer progressively relaxes hard constraints if infeasible, falling back to equal-weight as last resort
- **Soft vs hard constraints**: Volatility cap, turnover limit, and tracking error cap can be enforced as soft penalties or hard constraints
- **Monthly rebalancing**: v1 supports monthly rebalancing only

## Testing

```bash
python -m pytest tests/ -q
```

## Assumptions

- Returns are built from adjusted close prices
- Backtests enforce no look-ahead bias with strict point-in-time slicing
- Trade execution uses adjusted close prices
- Trading calendar is the intersection of available dates across selected assets
