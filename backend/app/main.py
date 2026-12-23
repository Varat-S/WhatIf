"""FastAPI application factory.

On startup in demo mode we ensure the price cache contains the demo bars that
are visible at the current cursor. Future-session bars are NOT inserted until
the demo clock advances (Milestone 2), which enforces the owner's invariant at
the data layer: demo mode cannot expose future prices before the clock moves.
"""

from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select

from app.api import demo, health, portfolios
from app.core.config import get_settings
from app.db.base import SessionLocal
from app.models import PriceBar
from app.services import demo_data


def seed_demo_bars_up_to_cursor() -> None:
    """Insert demo bars with session_date <= cursor, upsert-if-absent.

    Never overwrites an existing bar. Only inserts visible sessions.
    """
    settings = get_settings()
    if settings.mode != "demo":
        return
    cursor = demo_data.initial_cursor()
    visible = set(demo_data.visible_sessions(cursor))
    with SessionLocal() as db:
        for bar in demo_data.all_demo_bars():
            if bar.session_date not in visible:
                continue  # hidden future session
            exists = db.execute(
                select(PriceBar.id).where(
                    PriceBar.symbol == bar.symbol,
                    PriceBar.session_date == bar.session_date,
                    PriceBar.provider == demo_data.DEMO_PROVIDER,
                    PriceBar.mode == "demo",
                )
            ).scalar_one_or_none()
            if exists is not None:
                continue
            db.add(
                PriceBar(
                    symbol=bar.symbol,
                    session_date=bar.session_date,
                    close_raw=bar.close_raw,
                    provider=demo_data.DEMO_PROVIDER,
                    mode="demo",
                )
            )
        db.commit()


@asynccontextmanager
async def lifespan(app: FastAPI):
    seed_demo_bars_up_to_cursor()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Forkfolio API",
        version="0.1.0",
        summary="Educational portfolio forking (Stage 1 MVP). Simulated, price-only.",
        lifespan=lifespan,
    )
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[settings.frontend_origin],
        allow_methods=["*"],
        allow_headers=["*"],
    )
    app.include_router(health.router)
    app.include_router(portfolios.router)
    app.include_router(demo.router)
    return app


app = create_app()
