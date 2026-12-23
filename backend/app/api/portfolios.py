"""Portfolio endpoints (Milestone 1 scope: create main, list, read)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import get_db
from app.models import Portfolio
from app.schemas import CreateMainIn, PortfolioOut, PortfolioSummaryOut
from app.services import demo_data
from app.services.portfolio_service import (
    PortfolioError,
    SeedPositionInput,
    create_main,
    view_portfolio,
)

router = APIRouter(prefix="/portfolios", tags=["portfolios"])


def _current_as_of(mode: str) -> "object":
    """The session date used to value portfolios.

    In demo mode this is the demo cursor (Milestone 1 fixes it at T0). This is
    what keeps future demo prices hidden: we only ever value at the cursor.
    """
    if mode == "demo":
        return demo_data.initial_cursor()
    # Live mode's latest-completed-session logic arrives in Milestone 2.
    raise HTTPException(
        status_code=503,
        detail="Live mode valuation is not available until Milestone 2.",
    )


@router.post("", response_model=PortfolioOut, status_code=201)
def create_portfolio(payload: CreateMainIn, db: Session = Depends(get_db)) -> PortfolioOut:
    mode = get_settings().mode
    as_of = _current_as_of(mode)
    try:
        portfolio = create_main(
            db,
            name=payload.name,
            cash=payload.cash,
            seed_positions=[
                SeedPositionInput(symbol=p.symbol, quantity=p.quantity)
                for p in payload.seed_positions
            ],
            mode=mode,
            seed_date=as_of,
        )
    except PortfolioError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc

    view = view_portfolio(db, portfolio, as_of=as_of)
    return _to_out(view, as_of)


@router.get("", response_model=list[PortfolioSummaryOut])
def list_portfolios(db: Session = Depends(get_db)) -> list[Portfolio]:
    mode = get_settings().mode
    return list(
        db.execute(select(Portfolio).where(Portfolio.mode == mode)).scalars().all()
    )


@router.get("/{portfolio_id}", response_model=PortfolioOut)
def get_portfolio(portfolio_id: int, db: Session = Depends(get_db)) -> PortfolioOut:
    portfolio = db.get(Portfolio, portfolio_id)
    if portfolio is None:
        raise HTTPException(status_code=404, detail="Portfolio not found.")
    as_of = _current_as_of(portfolio.mode)
    try:
        view = view_portfolio(db, portfolio, as_of=as_of)
    except PortfolioError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    return _to_out(view, as_of)


def _to_out(view, as_of) -> PortfolioOut:
    return PortfolioOut(
        id=view.id,
        name=view.name,
        kind=view.kind,
        mode=view.mode,
        seed_date=view.seed_date,
        as_of=as_of,
        cash=view.cash,
        nav=view.nav,
        holdings=[
            {
                "symbol": h.symbol,
                "quantity": h.quantity,
                "close": h.close,
                "market_value": h.market_value,
            }
            for h in view.holdings
        ],
    )
