"""Milestone 1 portfolio behavior, anchored on the mandatory numeric fixture.

At T0 the fixture portfolio holds 10 AAPL @200, 5 MSFT @400, 10 NVDA @120,
cash 4,800 -> NAV 10,000.
"""

from decimal import Decimal


FIXTURE_SEED = {
    "name": "Main",
    "cash": "4800",
    "seed_positions": [
        {"symbol": "AAPL.US", "quantity": 10},
        {"symbol": "MSFT.US", "quantity": 5},
        {"symbol": "NVDA.US", "quantity": 10},
    ],
}


def test_create_main_matches_fixture_nav(client):
    r = client.post("/portfolios", json=FIXTURE_SEED)
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["kind"] == "main"
    assert body["mode"] == "demo"
    assert Decimal(body["cash"]) == Decimal("4800")
    # NAV must be exactly 10,000 at T0 (the mandatory fixture).
    assert Decimal(body["nav"]) == Decimal("10000")
    # Money comes back as strings, not JSON floats.
    assert isinstance(body["nav"], str)
    assert isinstance(body["cash"], str)


def test_holdings_marked_at_t0_closes(client):
    r = client.post("/portfolios", json=FIXTURE_SEED)
    holdings = {h["symbol"]: h for h in r.json()["holdings"]}
    assert Decimal(holdings["AAPL.US"]["close"]) == Decimal("200")
    assert Decimal(holdings["AAPL.US"]["market_value"]) == Decimal("2000")
    assert Decimal(holdings["MSFT.US"]["market_value"]) == Decimal("2000")
    assert Decimal(holdings["NVDA.US"]["market_value"]) == Decimal("1200")


def test_only_one_main_per_mode(client):
    assert client.post("/portfolios", json=FIXTURE_SEED).status_code == 201
    second = client.post("/portfolios", json={**FIXTURE_SEED, "name": "Another"})
    assert second.status_code == 409


def test_reject_negative_cash(client):
    bad = {**FIXTURE_SEED, "cash": "-1"}
    r = client.post("/portfolios", json=bad)
    assert r.status_code == 422  # pydantic ge=0 validation


def test_reject_zero_quantity(client):
    bad = {
        "name": "Main",
        "cash": "100",
        "seed_positions": [{"symbol": "AAPL.US", "quantity": 0}],
    }
    r = client.post("/portfolios", json=bad)
    assert r.status_code == 422  # pydantic gt=0 validation


def test_reject_unknown_symbol_no_partial_write(client):
    bad = {
        "name": "Main",
        "cash": "100",
        "seed_positions": [{"symbol": "ZZZZ.US", "quantity": 1}],
    }
    r = client.post("/portfolios", json=bad)
    assert r.status_code == 400
    # No portfolio should have been created.
    assert client.get("/portfolios").json() == []


def test_list_and_get_roundtrip(client):
    created = client.post("/portfolios", json=FIXTURE_SEED).json()
    listed = client.get("/portfolios").json()
    assert len(listed) == 1
    assert listed[0]["id"] == created["id"]

    fetched = client.get(f"/portfolios/{created['id']}").json()
    assert Decimal(fetched["nav"]) == Decimal("10000")
    assert fetched["as_of"] == "2024-01-02"  # demo cursor at T0


def test_get_missing_portfolio_404(client):
    assert client.get("/portfolios/999").status_code == 404
