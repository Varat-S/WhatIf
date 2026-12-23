"""Portfolio creation and read (Milestone 1 scope).

Milestone 1 implements the quantity-seed style: the user provides existing share
quantities plus cash, marked at the seed close. Starting NAV = marked holdings +
cash. We never infer a historical acquisition return (brief section 2).

Only one main portfolio may exist per mode. The seed close must be resolvable
for every seeded symbol, else creation is rejected with no partial write.

Trades, forks, and the cash+buys seed style arrive in later milestones.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Portfolio, PortfolioSeedCash, SeedPosition
from app.services.pricing import get_close


class PortfolioError(Exception):
    """Base class for validation failures the API maps to 4xx responses."""

    status_code = 400


class MainAlreadyExists(PortfolioError):
    status_code = 409


class SeedPriceUnavailable(PortfolioError):
    status_code = 400


@dataclass(frozen=True)
class SeedPositionInput:
    symbol: str
    quantity: int


@dataclass(frozen=True)
class HoldingView:
    symbol: str
    quantity: int
    close: Decimal
    market_value: Decimal


@dataclass(frozen=True)
class PortfolioView:
    id: int
    name: str
    kind: str
    mode: str
    seed_date: date
    cash: Decimal
    holdings: list[HoldingView]
    nav: Decimal


def create_main(
    db: Session,
    *,
    name: str,
    cash: Decimal,
    seed_positions: list[SeedPositionInput],
    mode: str,
    seed_date: date,
) -> Portfolio:
    """Create the single main portfolio for a mode from a validated seed.

    Raises PortfolioError subclasses on validation failure; performs no partial
    writes (the transaction is committed only once everything validates).
    """
    name = name.strip()
    if not name:
        raise PortfolioError("Portfolio name is required.")
    if cash < 0:
        raise PortfolioError("Initial cash cannot be negative.")

    # One main per mode.
    existing = db.execute(
        select(Portfolio).where(Portfolio.kind == "main", Portfolio.mode == mode)
    ).scalar_one_or_none()
    if existing is not None:
        raise MainAlreadyExists(f"A main portfolio already exists for mode '{mode}'.")

    # Validate quantities and resolve every seed close before writing anything.
    seen: set[str] = set()
    for pos in seed_positions:
        symbol = pos.symbol.strip().upper()
        if not symbol:
            raise PortfolioError("Seed position symbol is required.")
        if symbol in seen:
            raise PortfolioError(f"Duplicate seed symbol: {symbol}.")
        seen.add(symbol)
        if pos.quantity <= 0:
            raise PortfolioError(f"Quantity for {symbol} must be a positive integer.")
        close = get_close(db, symbol=symbol, session_date=seed_date, mode=mode)
        if close is None:
            raise SeedPriceUnavailable(
                f"No completed-session close for {symbol} at {seed_date} in {mode} mode."
            )

    portfolio = Portfolio(name=name, kind="main", mode=mode)
    portfolio.seed_cash = PortfolioSeedCash(amount=cash, seed_date=seed_date)
    for pos in seed_positions:
        portfolio.seed_positions.append(
            SeedPosition(
                symbol=pos.symbol.strip().upper(),
                quantity=pos.quantity,
                seed_date=seed_date,
            )
        )

    db.add(portfolio)
    db.commit()
    db.refresh(portfolio)
    return portfolio


def view_portfolio(db: Session, portfolio: Portfolio, *, as_of: date) -> PortfolioView:
    """Reconstruct cash, holdings, and NAV as of a session date.

    Milestone 1: holdings are the seed positions (no trades yet). NAV is marked
    at `as_of` using cached closes. If a required close is missing, we raise
    rather than invent a price.
    """
    cash = portfolio.seed_cash.amount if portfolio.seed_cash else Decimal("0")
    holdings: list[HoldingView] = []
    nav = cash
    for sp in sorted(portfolio.seed_positions, key=lambda s: s.symbol):
        close = get_close(db, symbol=sp.symbol, session_date=as_of, mode=portfolio.mode)
        if close is None:
            raise SeedPriceUnavailable(
                f"No close for {sp.symbol} at {as_of}; cannot value portfolio."
            )
        market_value = close * sp.quantity
        holdings.append(
            HoldingView(
                symbol=sp.symbol,
                quantity=sp.quantity,
                close=close,
                market_value=market_value,
            )
        )
        nav += market_value

    return PortfolioView(
        id=portfolio.id,
        name=portfolio.name,
        kind=portfolio.kind,
        mode=portfolio.mode,
        seed_date=portfolio.seed_cash.seed_date if portfolio.seed_cash else as_of,
        cash=cash,
        holdings=holdings,
        nav=nav,
    )
