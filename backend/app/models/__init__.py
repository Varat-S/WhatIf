"""ORM models for the Forkfolio ledger.

Monetary amounts and prices use NUMERIC/Decimal; quantities are integers.
No float arithmetic ever touches a ledger balance. Balances are reconstructed
from the immutable seed + trades (not stored as mutable running totals).

Milestone 1 uses: Portfolio, SeedPosition, PortfolioSeedCash, PriceBar.
The remaining tables (Trade, RefreshRun, ActionFlag) are defined now so the
initial migration is complete, and are wired up in later milestones.
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

# Shared NUMERIC precision for dollars and prices.
MONEY = Numeric(18, 6)


class Portfolio(Base):
    __tablename__ = "portfolios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(10), nullable=False)  # "main" | "branch"
    mode: Mapped[str] = mapped_column(String(10), nullable=False)  # "demo" | "live"

    # Fork metadata (null for a main portfolio).
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("portfolios.id"), nullable=True)
    fork_date: Mapped[date | None] = mapped_column(nullable=True)
    fork_parent_sequence: Mapped[int | None] = mapped_column(Integer, nullable=True)
    baseline_nav: Mapped[Decimal | None] = mapped_column(MONEY, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    seed_positions: Mapped[list["SeedPosition"]] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan"
    )
    seed_cash: Mapped["PortfolioSeedCash | None"] = relationship(
        back_populates="portfolio", cascade="all, delete-orphan", uselist=False
    )

    __table_args__ = (
        # Exactly one main per mode is enforced in the service layer and, on
        # PostgreSQL, by a partial unique index added in the migration.
        UniqueConstraint("name", "mode", name="uq_portfolio_name_mode"),
    )


class SeedPosition(Base):
    __tablename__ = "seed_positions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)  # long-only, integer
    seed_date: Mapped[date] = mapped_column(nullable=False)

    portfolio: Mapped[Portfolio] = relationship(back_populates="seed_positions")

    __table_args__ = (
        UniqueConstraint("portfolio_id", "symbol", name="uq_seed_portfolio_symbol"),
    )


class PortfolioSeedCash(Base):
    __tablename__ = "portfolio_seed_cash"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    seed_date: Mapped[date] = mapped_column(nullable=False)

    portfolio: Mapped[Portfolio] = relationship(back_populates="seed_cash")


class PriceBar(Base):
    __tablename__ = "price_bars"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    session_date: Mapped[date] = mapped_column(nullable=False)
    close_raw: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    provider: Mapped[str] = mapped_column(String(40), nullable=False)
    mode: Mapped[str] = mapped_column(String(10), nullable=False)  # "demo" | "live"
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "symbol", "session_date", "provider", "mode", name="uq_pricebar_sdpm"
        ),
    )


class Trade(Base):
    """Append-only simulated trade. Wired up in Milestone 3."""

    __tablename__ = "trades"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    portfolio_id: Mapped[int] = mapped_column(
        ForeignKey("portfolios.id", ondelete="CASCADE"), nullable=False
    )
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    side: Mapped[str] = mapped_column(String(4), nullable=False)  # "buy" | "sell"
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    price_date: Mapped[date] = mapped_column(nullable=False)
    executed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    client_request_id: Mapped[str] = mapped_column(String(80), nullable=False)
    provenance: Mapped[str] = mapped_column(String(80), nullable=False)

    __table_args__ = (
        UniqueConstraint("portfolio_id", "client_request_id", name="uq_trade_idempotency"),
        UniqueConstraint("portfolio_id", "sequence", name="uq_trade_sequence"),
    )


class RefreshRun(Base):
    """Audit record of a price refresh. Wired up in Milestone 2."""

    __tablename__ = "refresh_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False)
    error_summary: Mapped[str | None] = mapped_column(String(500), nullable=True)
    counts: Mapped[str | None] = mapped_column(String(500), nullable=True)  # JSON string


class ActionFlag(Base):
    """Manual corporate-action annotation. Wired up in Milestone 4."""

    __tablename__ = "action_flags"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    symbol: Mapped[str] = mapped_column(String(20), nullable=False)
    action_date: Mapped[date] = mapped_column(nullable=False)
    reason: Mapped[str] = mapped_column(String(200), nullable=False)
    source: Mapped[str] = mapped_column(String(80), nullable=False)
