from __future__ import annotations

import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.explain import explain_metric_key, explain_report


def test_explain_report_returns_readable_sentences() -> None:
    metrics = {
        "total_return": 0.25,
        "annualized_volatility": 0.18,
        "max_drawdown": -0.12,
        "tracking_error": 0.06,
        "information_ratio": 0.4,
        "average_turnover": 0.35,
        "Sharpe_ratio": 0.9,
        "active_return_total": 0.05,
        "benchmark_total_return": 0.20,
    }

    summary = explain_report(metrics=metrics, initial_capital=10000)

    assert "THE BOTTOM LINE" in summary
    assert "$10,000" in summary
    assert "Sharpe ratio" in summary
    assert "S&P 500" in summary


def test_explain_metric_key_includes_sharpe_ratio() -> None:
    key = explain_metric_key(metrics={})

    assert "Sharpe_ratio" in key
    assert "Measures return per unit of risk" in key
