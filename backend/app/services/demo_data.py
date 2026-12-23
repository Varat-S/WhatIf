"""Deterministic offline demo fixture and demo session cursor.

This encodes the mandatory numeric fixture from the handoff brief (section 3):

    T0: AAPL 200, MSFT 400, NVDA 120
    T1: AAPL 220, MSFT 390, NVDA 138
    T2: AAPL 210, MSFT 410, NVDA 138

The demo "clock" (session cursor) guarantees a core invariant required by the
owner: in demo mode the app MUST NOT expose a future session's price before the
cursor is advanced to that session. `visible_bars()` returns only bars whose
session_date is <= the current cursor date.

Milestone 1 seeds these bars at the T0 cursor and shows the main portfolio
valued at T0. Advancing the cursor (POST /demo/next-session) arrives in
Milestone 2; here we expose a read-only view and the invariant it enforces.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

DEMO_PROVIDER = "demo-fixture"

# Fixed, labeled demo session dates. Chosen as plain consecutive weekdays;
# they are demo sessions, not claims about real market dates.
T0 = date(2024, 1, 2)
T1 = date(2024, 1, 3)
T2 = date(2024, 1, 4)

DEMO_SESSIONS: list[date] = [T0, T1, T2]

# session_date -> {symbol: close_raw}
DEMO_CLOSES: dict[date, dict[str, Decimal]] = {
    T0: {"AAPL.US": Decimal("200"), "MSFT.US": Decimal("400"), "NVDA.US": Decimal("120")},
    T1: {"AAPL.US": Decimal("220"), "MSFT.US": Decimal("390"), "NVDA.US": Decimal("138")},
    T2: {"AAPL.US": Decimal("210"), "MSFT.US": Decimal("410"), "NVDA.US": Decimal("138")},
}


@dataclass(frozen=True)
class DemoBar:
    symbol: str
    session_date: date
    close_raw: Decimal


def all_demo_bars() -> list[DemoBar]:
    """Every demo bar across all sessions (used to seed the cache once)."""
    bars: list[DemoBar] = []
    for session_date, closes in DEMO_CLOSES.items():
        for symbol, close_raw in closes.items():
            bars.append(DemoBar(symbol=symbol, session_date=session_date, close_raw=close_raw))
    return bars


def initial_cursor() -> date:
    """The demo clock starts at the first session (T0)."""
    return DEMO_SESSIONS[0]


def visible_sessions(cursor: date) -> list[date]:
    """Sessions that are 'completed' as of the cursor: session_date <= cursor."""
    return [s for s in DEMO_SESSIONS if s <= cursor]
