from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
SRC_DIR = PROJECT_ROOT / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

from backtest.compare import compare_backtest_runs
from storage import db
from storage.repo import create_backtest_run, finish_backtest_run


def test_compare_includes_missing_results_and_failed_rows(tmp_path) -> None:
    db_file = tmp_path / "test_portfolio.db"

    db.DATA_DIR = tmp_path
    db.DB_PATH = db_file
    db.DATABASE_URL = f"sqlite:///{db_file}"
    db.engine = create_engine(
        db.DATABASE_URL,
        future=True,
        connect_args={"check_same_thread": False},
    )
    db.SessionLocal = sessionmaker(bind=db.engine, autoflush=False, future=True)

    db.init_db()

    with db.SessionLocal() as session:
        missing_results_run_id = create_backtest_run(session=session, config_dict={"name": "missing"})
        finish_backtest_run(session=session, run_id=missing_results_run_id, status="success", message=None)

        failed_run_id = create_backtest_run(session=session, config_dict={"name": "failed"})
        finish_backtest_run(session=session, run_id=failed_run_id, status="failed", message="optimization failed")
        session.commit()

    comparison = compare_backtest_runs([missing_results_run_id, failed_run_id])

    assert comparison.loc[missing_results_run_id, "status"] == "missing_results"
    assert comparison.loc[failed_run_id, "status"] == "failed"
    assert str(comparison.loc[failed_run_id, "message"]).startswith("optimization failed")

    db.engine.dispose()
