"""Pydantic request/response models.

Money and prices are serialized as strings so the browser never re-introduces
float error into displayed dollars (design: 'strings for money on the wire').
Quantities are integers.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer

# A Decimal that serializes to a JSON string (never a float), so displayed
# money keeps exact decimal precision in the browser.
MoneyStr = Annotated[Decimal, PlainSerializer(lambda v: str(v), return_type=str)]


class SeedPositionIn(BaseModel):
    symbol: str = Field(min_length=1, max_length=20)
    quantity: int = Field(gt=0, description="Positive integer share count (long-only).")


class CreateMainIn(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    cash: Decimal = Field(ge=0, description="Initial cash, marked at the seed close.")
    seed_positions: list[SeedPositionIn] = Field(default_factory=list)


class HoldingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    symbol: str
    quantity: int
    close: MoneyStr
    market_value: MoneyStr


class PortfolioOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    kind: str
    mode: str
    seed_date: date
    as_of: date
    cash: MoneyStr
    nav: MoneyStr
    holdings: list[HoldingOut]


class PortfolioSummaryOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: int
    name: str
    kind: str
    mode: str


class HealthOut(BaseModel):
    status: str
    mode: str


class ErrorOut(BaseModel):
    error: "ErrorBody"


class ErrorBody(BaseModel):
    code: str
    message: str


ErrorOut.model_rebuild()
