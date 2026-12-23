# Forkfolio (WhatIf)

Ever wondered how your portfolio could be different if you sold one stock and bought another?

Forkfolio is a small, educational app for **simulated** portfolio experimentation. You keep a
*main* portfolio, *fork* it into independent branches (like branching in Git), change holdings with
simulated trades, and compare performance using daily closing prices. It is **not** a brokerage,
trading engine, or recommendation tool.

> **Stage 1 MVP.** Single user, USD, long-only, integer shares, daily data only, **price-only**
> (no dividends, no splits, no fees, no cash yield). Simulated prices are an educational
> convention, never executable market prices.

This README documents **Milestone 1** (scaffold + demo vertical slice). Later milestones add the
EODHD adapter, trading/forking, valuation/attribution, and the full UI.

---

## What works in Milestone 1

- FastAPI backend with `GET /health`, `GET /health/ready`, `POST /portfolios`, `GET /portfolios`,
  `GET /portfolios/{id}`, and `GET /demo/status`.
- PostgreSQL schema via SQLAlchemy 2 + Alembic (full schema migrated; Milestone 1 uses the
  portfolio/seed/price tables).
- Deterministic **demo mode** with the mandatory numeric fixture (AAPL/MSFT/NVDA at T0/T1/T2).
  Creating the fixture main portfolio yields **NAV = $10,000** at T0.
- A **demo session cursor** that enforces a key rule: demo mode does not expose a future session's
  prices until the clock advances. At startup only T0 bars are cached.
- React + TypeScript + Vite frontend with a Dashboard that reads the persisted main portfolio and
  shows cash, holdings, and NAV, plus loading / empty / error states and a price-only caveat.
- Docker Compose (db + backend + frontend) with localhost-only published ports and the database on
  the internal network only.
- Automated tests: backend (pytest) and frontend (vitest), plus typecheck and production build.

---

## How the pieces interact (beginner-friendly)

```
Browser  ──HTTP──>  Frontend (React, built to static files, served by nginx)
                         │  calls /api/... 
                         ▼
                    Backend (FastAPI, Python)  ──SQL──>  PostgreSQL (the ledger)
```

- **React (frontend).** Runs in your browser. It is just the user interface: it asks the backend
  for data over HTTP and draws tables and (later) charts. It never does money math or stores the
  ledger. Money arrives as exact decimal **strings** so the browser cannot introduce rounding error.
- **FastAPI (backend).** A Python web server. It owns every financial number: it validates input,
  computes NAV, and reads/writes the database. The browser only ever talks to the backend.
- **PostgreSQL (database).** The single source of truth ("the ledger"). Portfolios, seed positions,
  cash, and cached prices live here. Because it is on a Docker volume, data survives container
  restarts.
- **Docker Compose (glue).** Starts all three as containers on a private network. In development the
  frontend's nginx forwards `/api/*` to the backend; the backend reaches PostgreSQL by the service
  name `db`. Only the frontend and backend expose ports, and only to `127.0.0.1`, so nothing is
  reachable from other machines by default.

In **dev mode without Docker** the Vite dev server (`npm run dev`) serves React with hot reload and
proxies `/api` to a locally running backend (`uvicorn`). Same shape, no containers.

---

## Run it

### Option A — Docker Compose (closest to production)

> Docker is required. This path was authored but **not executed in the authoring sandbox** (no
> Docker there); run it on your machine and report what you see.

```bash
cp .env.example .env            # MODE=demo works with no API key
docker compose up --build
# open http://127.0.0.1:5173
```

The backend applies migrations on start. To confirm persistence:

```bash
docker compose down             # keep the volume
docker compose up               # data is still there
```

### Option B — Run backend and frontend directly (used for the tests below)

Backend (Python 3.12):

```bash
cd backend
python3.12 -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
# Point at any PostgreSQL, or use SQLite for a quick local try:
export MODE=demo
export DATABASE_URL="sqlite:///./forkfolio.db"
alembic upgrade head
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev                     # http://127.0.0.1:5173, proxies /api to :8000
```

Create the fixture main portfolio (demo mode):

```bash
curl -s -X POST http://127.0.0.1:8000/portfolios \
  -H 'content-type: application/json' \
  -d '{"name":"Main","cash":"4800","seed_positions":[
        {"symbol":"AAPL.US","quantity":10},
        {"symbol":"MSFT.US","quantity":5},
        {"symbol":"NVDA.US","quantity":10}]}' | python3 -m json.tool
# nav == "10000.000000"
```

---

## Tests

Backend:

```bash
cd backend && . .venv/bin/activate
python -m pytest -q
```

Frontend:

```bash
cd frontend
npm run typecheck
npm run test
npm run build
```

See **Milestone 1 report** below for the exact results observed during authoring.

---

## Schema overview (Milestone 1)

- `portfolios` — id, name, kind (main/branch), mode (demo/live), fork metadata (unused until forks).
- `seed_positions` — immutable seeded share quantities per portfolio/symbol.
- `portfolio_seed_cash` — seeded cash per portfolio.
- `price_bars` — cached daily closes keyed by (symbol, session_date, provider, mode).
- `trades`, `refresh_runs`, `action_flags` — defined in the migration; wired up in later milestones.

Balances are **reconstructed** from the immutable seed (and later, trades), never stored as mutable
running totals.

## Data assumptions

- Price-only, raw close, daily data only. No dividends/splits/fees. Not total return.
- Demo prices are a labeled offline fixture, never presented as live data.

## Security

- The app binds to `localhost` only and keeps PostgreSQL on the internal Docker network.
- **Authentication and a security review are required before any public or shared-network
  deployment.** Do not expose this to the Internet as-is.
- Secrets live in a gitignored `.env`; `EODHD_API_KEY` is server-side only and never logged or sent
  to the browser.

## Stage 2 backlog (not in scope)

Frozen monthly snapshots, email summaries, backtesting, split/dividend accounting, fees/slippage,
risk metrics, multiple branches charted together, benchmarks, deposits/withdrawals, CSV imports, AI
explanations, multi-currency, PWA/push, authentication + secure public deployment, Kubernetes/
Terraform. See the handoff brief, section 10.
