"""Read-only price lookups over the cached price_bars.

Milestone 1 only needs: given a symbol, session_date, and mode, return the raw
close if a bar exists. The demo cursor invariant (no future prices) is enforced
by callers that pass a session_date <= cursor.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import PriceBar


def get_close(
    db: Session, *, symbol: str, session_date: date, mode: str
) -> Decimal | None:
    """Return the raw close for (symbol, session_date, mode), or None if absent.

    Returns None (an explicit missing-data signal) rather than inventing a price.
    """
    stmt = select(PriceBar.close_raw).where(
        PriceBar.symbol == symbol,
        PriceBar.session_date == session_date,
        PriceBar.mode == mode,
    )
    return db.execute(stmt).scalar_one_or_none()
