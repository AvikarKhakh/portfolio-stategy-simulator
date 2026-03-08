"""Database initialization and session factory for SQLite storage."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from .models import Base


PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DB_PATH = DATA_DIR / "portfolio.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

# Ensure the data directory exists before establishing SQLite connections.
DATA_DIR.mkdir(parents=True, exist_ok=True)

engine = create_engine(
    DATABASE_URL,
    future=True,
    connect_args={"check_same_thread": False},
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, future=True)


def init_db() -> None:
    """Create database tables if they do not already exist."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)
    _migrate_backtest_run_name_column()


def recreate_db() -> None:
    """Drop and recreate all tables (v1 migration helper)."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    _migrate_backtest_run_name_column()


def _migrate_backtest_run_name_column() -> None:
    """Add backtest_runs.name for pre-migration SQLite databases."""
    with engine.begin() as conn:
        columns = conn.execute(text("PRAGMA table_info(backtest_runs)")).all()
        if not columns:
            return
        column_names = {str(row[1]) for row in columns}
        if "name" in column_names:
            return
        conn.execute(text("ALTER TABLE backtest_runs ADD COLUMN name VARCHAR(255)"))
