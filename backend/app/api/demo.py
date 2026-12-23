"""Read-only demo status for Milestone 1.

Exposes the current demo session cursor and which sessions are visible. This is
where the 'no future prices before the clock advances' invariant is visible to
the frontend. The mutating controls (POST /demo/next-session, /demo/reset)
arrive in Milestone 2.
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.core.config import get_settings
from app.services import demo_data

router = APIRouter(prefix="/demo", tags=["demo"])


@router.get("/status")
def demo_status() -> dict:
    if get_settings().mode != "demo":
        raise HTTPException(status_code=404, detail="Demo controls are available in demo mode only.")
    cursor = demo_data.initial_cursor()
    visible = demo_data.visible_sessions(cursor)
    return {
        "mode": "demo",
        "provider": demo_data.DEMO_PROVIDER,
        "cursor": cursor.isoformat(),
        "visible_sessions": [s.isoformat() for s in visible],
        "total_sessions": len(demo_data.DEMO_SESSIONS),
        "note": "Future sessions are hidden until the demo clock advances (Milestone 2).",
    }
