"""Health and readiness endpoints."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.base import get_db
from app.schemas import HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut)
def health() -> HealthOut:
    """Liveness: the process is up. Does not touch the database."""
    return HealthOut(status="ok", mode=get_settings().mode)


@router.get("/health/ready", response_model=HealthOut)
def readiness(db: Session = Depends(get_db)) -> HealthOut:
    """Readiness: the database answers a trivial query."""
    db.execute(text("SELECT 1"))
    return HealthOut(status="ready", mode=get_settings().mode)
