from __future__ import annotations

from fastapi.testclient import TestClient

from api.main import create_app


def test_post_backtests_returns_run_id(monkeypatch) -> None:
    app = create_app()

    def _noop(run_id: int, request) -> None:  # type: ignore[no-untyped-def]
        return None

    import api.routes as routes

    monkeypatch.setattr(routes, "execute_backtest_run", _noop)

    client = TestClient(app)
    payload = {
        "name": "test-run",
        "tickers": ["AAPL"],
        "benchmark": "SPY",
        "start": "2020-01-02",
        "end": "2020-01-10",
        "rebalance": "M",
        "lookback_days": 5,
        "risk_aversion": 1.0,
        "cost_bps": 0.0,
        "vol_cap": None,
        "max_turnover": None,
        "te_cap": None,
        "te_penalty": None,
        "hard_vol_cap": False,
        "hard_max_turnover": False,
        "hard_te_cap": False,
    }
    response = client.post("/api/backtests", json=payload)
    assert response.status_code == 200
    body = response.json()
    assert isinstance(body.get("run_id"), int)
