"""Guard the owner's invariant: demo mode must not expose future session prices
before the demo clock advances.

At the initial cursor (T0) only the T0 bars are visible/seeded; T1 and T2 bars
must be absent from the cache.
"""

from datetime import date

from sqlalchemy import select

from app.models import PriceBar
from app.services import demo_data


def test_only_t0_bars_seeded_at_initial_cursor(client, db_session):
    session, _ = db_session
    rows = session.execute(select(PriceBar.session_date)).scalars().all()
    seeded_dates = set(rows)
    assert seeded_dates == {demo_data.T0}
    assert demo_data.T1 not in seeded_dates
    assert demo_data.T2 not in seeded_dates


def test_demo_status_hides_future_sessions(client):
    r = client.get("/demo/status")
    assert r.status_code == 200
    body = r.json()
    assert body["cursor"] == demo_data.T0.isoformat()
    assert body["visible_sessions"] == [demo_data.T0.isoformat()]
    assert body["total_sessions"] == 3


def test_visible_sessions_helper():
    assert demo_data.visible_sessions(demo_data.T0) == [demo_data.T0]
    assert demo_data.visible_sessions(demo_data.T1) == [demo_data.T0, demo_data.T1]
    assert demo_data.visible_sessions(date(2024, 1, 4)) == demo_data.DEMO_SESSIONS
