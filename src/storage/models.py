"""SQLAlchemy ORM models for assets, prices, ingestion runs, and backtest results."""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


class Base(DeclarativeBase):
    """Declarative base for all ORM models."""


class Asset(Base):
    """Asset master record."""

    __tablename__ = "assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ticker: Mapped[str] = mapped_column(String(32), unique=True, index=True, nullable=False)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    sector: Mapped[str | None] = mapped_column(String(128), nullable=True)

    prices: Mapped[list["Price"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
    )
    backtest_weights: Mapped[list["BacktestWeight"]] = relationship(
        back_populates="asset",
        cascade="all, delete-orphan",
    )


class Price(Base):
    """Daily price record for an asset."""

    __tablename__ = "prices"
    __table_args__ = (UniqueConstraint("asset_id", "date", name="uq_prices_asset_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("assets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    adj_close: Mapped[float] = mapped_column(Float, nullable=False)
    close: Mapped[float | None] = mapped_column(Float, nullable=True)
    volume: Mapped[float | None] = mapped_column(Float, nullable=True)

    asset: Mapped[Asset] = relationship(back_populates="prices")


class IngestRun(Base):
    """Metadata for a single ingestion execution."""

    __tablename__ = "ingest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    source: Mapped[str] = mapped_column(String(255), nullable=False)
    params_json: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str | None] = mapped_column(String(512), nullable=True)


class BacktestRun(Base):
    """Metadata for a single backtest execution."""

    __tablename__ = "backtest_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    config_json: Mapped[str] = mapped_column(String, nullable=False)
    status: Mapped[str] = mapped_column(String(64), nullable=False)
    message: Mapped[str | None] = mapped_column(String(512), nullable=True)

    results: Mapped[list["BacktestResult"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    weights: Mapped[list["BacktestWeight"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )
    stress: Mapped[list["BacktestStress"]] = relationship(
        back_populates="run",
        cascade="all, delete-orphan",
    )


class BacktestResult(Base):
    """Per-date backtest summary result (NAV and turnover)."""

    __tablename__ = "backtest_results"
    __table_args__ = (UniqueConstraint("run_id", "date", name="uq_backtest_results_run_date"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    nav: Mapped[float] = mapped_column(Float, nullable=False)
    turnover: Mapped[float] = mapped_column(Float, nullable=False)

    run: Mapped[BacktestRun] = relationship(back_populates="results")


class BacktestWeight(Base):
    """Per-date per-asset portfolio weight for a backtest run."""

    __tablename__ = "backtest_weights"
    __table_args__ = (UniqueConstraint("run_id", "date", "asset_id", name="uq_backtest_weights_run_date_asset"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    asset_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("assets.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    weight: Mapped[float] = mapped_column(Float, nullable=False)

    run: Mapped[BacktestRun] = relationship(back_populates="weights")
    asset: Mapped[Asset] = relationship(back_populates="backtest_weights")


class BacktestStress(Base):
    """Stored stress scenario return for a backtest run."""

    __tablename__ = "backtest_stress"
    __table_args__ = (UniqueConstraint("run_id", "scenario_name", name="uq_backtest_stress_run_scenario"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    run_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("backtest_runs.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    scenario_name: Mapped[str] = mapped_column(String(128), nullable=False)
    scenario_return: Mapped[float] = mapped_column(Float, nullable=False)

    run: Mapped[BacktestRun] = relationship(back_populates="stress")
