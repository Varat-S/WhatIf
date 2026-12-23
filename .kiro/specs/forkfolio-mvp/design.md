# Design — forkfolio-mvp

## Overview

Forkfolio is a two-tier web application: a FastAPI backend owning all accounting logic and a PostgreSQL ledger, plus a React/TypeScript single-page frontend. The backend is the single source of truth for every monetary number; the browser never computes NAV or holds the ledger.

The design goal is the **simplest correct implementation** of the brief. Each financial rule in the requirements maps to a specific, testable place in the code. Where the brief leaves a choice, the design picks the option that is easiest to verify and hardest to get subtly wrong, and records the reason in plain English so it is a learning artifact.

### Why this shape
- **Backend-authoritative ledger.** Money correctness and concurrency safety live in one place (Postgres + SQLAlchemy), so the frontend stays a thin, typed view. This directly serves Req 4 (concurrency), Req 8 (accounting), and Req 12 (canonical DB).
- **Append-only ledger + on-demand valuation.** The history is small (hackathon horizon), so we reconstruct positions and NAV from `seed + trades + price_bars` on demand rather than building an event-store/materialized pipeline (brief §3). Any persisted valuation is derived and reproducible.
- **Mode as a hard partition.** `live` and `demo` never share price rows or portfolios, which is the safest way to honor "never substitute demo prices into live portfolios" (Req 5.5, Req 7).

### Tech stack (pinned per brief §2)
- Backend: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, Pydantic v2, `httpx` (timeouts/retries), an exchange-calendar library (e.g. `exchange_calendars` / `pandas-market-calendars` — to be fixed in Milestone 2), Pytest.
- Frontend: React + TypeScript + Vite, Recharts, Vitest + Testing Library.
- Infra: Docker Compose (db, backend, frontend, optional scheduler), GitHub Actions CI.

---

## Architecture

```
                         ┌───────────────────────────────────────────┐
                         │                Browser (SPA)               │
                         │  React + TS + Vite + Recharts               │
                         │  Dashboard · Detail · Comparison · Settings │
                         └───────────────┬─────────────────────────────┘
                                         │ typed JSON over HTTP (OpenAPI)
                                         ▼
          ┌───────────────────────────────────────────────────────────────┐
          │                     FastAPI backend                            │
          │                                                                │
          │  API layer (routers)        ── validation, 4xx/409 semantics   │
          │  Services:                                                     │
          │    PortfolioService  ── create/seed main, fork                 │
          │    TradeService      ── atomic trades, idempotency, locking    │
          │    ValuationService  ── NAV, returns, delta, attribution       │
          │    PriceService      ── cache read/write, missing-range calc   │
          │    RefreshService    ── manual + scheduled, advisory lock      │
          │  Adapters:                                                     │
          │    EodhdClient (live)   ── httpx, timeouts, bounded retry      │
          │    DemoPriceSource      ── deterministic fixture               │
          │  Calendar: TradingCalendar (exchange-calendar wrapper)         │
          └───────┬───────────────────────────────────┬────────────────────┘
                  │ SQLAlchemy 2 (sessions, row locks) │ httpx (live mode only)
                  ▼                                     ▼
       ┌────────────────────┐                 ┌─────────────────────┐
       │   PostgreSQL        │                 │  EODHD EOD API       │
       │  canonical ledger   │                 │  (user-supplied key) │
       └────────────────────┘                 └─────────────────────┘

  Optional scheduler container = same backend code, triggers RefreshService
  once daily via advisory lock (no separate service logic).
```

### Request/data flow highlights
- A **trade** enters the API layer → `TradeService` opens a DB transaction → `SELECT ... FOR UPDATE` on the portfolio → verifies quote (via `PriceService`) and funds/position → inserts the trade with next sequence → commits. Idempotency is a unique `(portfolio_id, client_request_id)` constraint plus a pre-check.
- A **comparison** enters → `ValuationService` builds the symbol union, pulls the relevant `price_bars`, reconstructs as-of holdings from the ledger per session, and computes NAV series / returns / delta / attribution, attaching completeness and freshness flags.
- A **refresh** enters → `RefreshService` acquires a Postgres advisory lock → computes missing `(symbol, date)` ranges → calls the active price source → upserts only missing rows → writes a `refresh_runs` record.

---

## Components and interfaces

### API layer (FastAPI routers)
Endpoints exactly as Req 11.1 (no extras). Pydantic models define request/response shapes; FastAPI emits OpenAPI. Error contract:
- `400` — validation (bad quantity, bad symbol, negative cash).
- `409` — stale quote, or same `client_request_id` with a different payload, or second main for a mode.
- `422` — Pydantic schema violations (FastAPI default) normalized into the same error envelope.
- `502/503` — provider failure / data unavailable (never leaking tokens or upstream URLs).

Standard error envelope: `{ "error": { "code": str, "message": str, "details": {...} } }`.

### PortfolioService
- `create_main(name, cash, seed_positions, mode)` → validates single-main-per-mode, resolves the seed close via `PriceService`, writes `portfolios` + `seed_positions` + seed-cash in one transaction. Rejects if any seed price missing/stale.
- `fork(parent_id, name)` → opens a transaction and `SELECT ... FOR UPDATE` on the **parent** portfolio row (Req 4.6) so no concurrent parent trade interleaves the snapshot; then selects the latest eligible common completed close, snapshots current holdings+cash, computes `B0 = NAV(parent, fork_date)`, refuses if `B0` not reliably valuable or `≤ 0`. Stores `fork_date`, `fork_parent_sequence` (parent's max sequence observed under the lock), `baseline_nav`, and commits atomically.
- `resolve_seed_prices(seed_positions)` → for each seed symbol, resolves the seed-close price through the shared quote-resolution path (`QuoteService`, below); rejects creation if any symbol cannot be resolved (Req 1.9). This is the same path trades use, so there is one cache and one price code path.

### TradeService
- `place_trade(portfolio_id, symbol, side, qty, client_request_id, expected_quote_date)`:
  - Open a DB transaction and `SELECT ... FOR UPDATE` on the portfolio row **first**.
  - **Idempotency check inside the lock (Req 4.5):** after acquiring the lock, re-read `(portfolio_id, client_request_id)`. If a record exists with an identical payload → return the prior result (exactly one effect); if it exists with a different payload → `409`. Because the check runs under the row lock, two concurrent identical submissions serialize: the first commits the trade, the second acquires the lock, observes the committed row, and returns it. A unique `(portfolio_id, client_request_id)` constraint is the backstop.
  - Verify `expected_quote_date` equals the latest valid completed session and a price exists (via `PriceService`/quote resolution); else reject (409 stale / 400 missing).
  - Reconstruct current cash/holdings; validate buy ≤ cash, sell ≤ owned, integer qty > 0.
  - Insert trade with next monotonic `sequence`, `executed_at`, `price_date`, `price`, provenance.
  - Commit atomically. Concurrency safety comes from the row lock (Req 4.3).

### ValuationService (the accounting core)
Pure functions over `Decimal`, no float:
- `as_of_holdings(portfolio_id, date)` — replays seed + trades up to and including `date` by sequence.
- `nav(portfolio_id, date)` — `cash + Σ shares × raw_close`; `None` if any nonzero position lacks a valid same-session close.
- `comparison(branch_id)` — builds symbol union, iterates common valid sessions from `fork_date`, computes NAV series, `Return = NAV/B0 − 1`, `DollarDelta`, `ReturnDeltaPP = 100×(R_b − R_m)`, and interval attribution `Δshares(u) × (close(v) − close(u))`.
- Attribution reconciliation: when the full window is valid, assert `Σ contributions ≈ DollarDelta(endpoint)` within tolerance; if any interval is incomplete, mark **attribution unavailable** (Req 8.8).
- Guards: never look ahead (`date ≤ latest valid session`), never chart before `fork_date`, never forward-fill.
- **Zero delta is derived, not assumed (Req 8.14).** The comparison always computes both sides' NAV series from their own ledgers. A zero delta emerges only when exposure and cash histories match (e.g. neither side trades after the fork, or both hold identically on a date). A frozen branch against a main that trades after the fork generally yields a nonzero delta; the code never short-circuits "branch idle ⇒ delta 0".

### Corporate-action handling (minimal manual annotation — resolves Req 9 consistency)
The MVP does **not** implement corporate-action accounting. It implements exactly one honesty mechanism and nothing more:
- `action_flags(symbol, action_date, reason, source)` is a manual annotation only; no automatic split detection is claimed.
- When a comparison's date window includes an `action_date` for any symbol in the union, `ValuationService` marks the affected comparison (from that date onward) **invalid / qualified** and the comparison response carries an explicit `corporate_action_invalid` flag with the reason. The endpoint and UI SHALL NOT present an unqualified delta past a flagged date.
- The price-only caveat is always present regardless of flags. Requirements (§9), this design, and the task list (Milestone 4) all describe exactly this single mechanism — no divergence.

### PriceService + price sources
- `PriceSource` protocol: `get_eod(symbol, start, end) -> list[Bar]`.
- `EodhdClient` (live): `httpx` with connect/read timeouts, bounded retry (e.g. 2 retries with backoff) on transient errors only; **no retry** on 401/403/429. Reads `EODHD_API_KEY` from env, never logs it, never returns upstream URL to callers.
- `DemoPriceSource`: deterministic in-repo fixture (JSON), including the mandatory numeric fixture bars; labeled demo; never presented as live.
- Cache: `price_bars` keyed `(symbol, session_date, provider, mode)` unique. Upsert is "insert if absent" — never overwrite a valid observation. Missing-range computation uses the `TradingCalendar` so weekends/holidays are not treated as gaps.

### QuoteService (single quote-resolution path — Req 14)
One code path serves first quotes for brand-new tickers, repeat quotes for trades, and seed-price resolution, so there is exactly one cache and one validation surface.
- `resolve(symbol, mode) -> Quote | NotAvailable`:
  1. Determine the target session: in live mode the latest completed session from `TradingCalendar`; in demo mode the session at the `DemoClock` cursor.
  2. Read `price_bars` for `(symbol, session_date, provider, mode)`.
  3. On a cache miss: live mode fetches the missing bar via `EodhdClient` and upserts-if-absent (with provenance); demo mode reads the demo fixture at the cursor. Never invents a price.
  4. Return `{symbol, close_raw, session_date, provenance, mode}` or an explicit not-available/invalid-symbol result.
- `GET /quote` is a thin wrapper over `resolve`. `TradeService` quote verification and `PortfolioService.resolve_seed_prices` both call `resolve` — no parallel fetch logic.
- The frontend quote-confirmation flow calls `GET /quote`, shows the resolved price and "as of" session date, and submits the trade/seed with that `expected_quote_date`; a changed quote surfaces as validation feedback (409 stale), never a silent substitution.

### DemoClock (deterministic session cursor — Req 15)
- Holds the demo "current session" cursor (starts at T0). In demo mode, "latest completed session" resolves to the cursor, so historical demo quotes are not rejected as stale against the real calendar.
- `advance()` moves the cursor to the next demo session (T0→T1→T2); exposed as `POST /demo/next-session`.
- `reset()` resets demo ledgers and the cursor to initial state; exposed as `POST /demo/reset`.
- Isolation: demo controls mutate only `mode=demo` data. They are inert/unavailable in live mode, which always uses the real `TradingCalendar`. This is the mechanism that guarantees "demo controls never modify live data" (Req 15.4).

### RefreshService
- `refresh(symbols, mode)` — advisory lock (`pg_advisory_lock`) to prevent duplicate runs; compute missing ranges; fetch; upsert missing only; record `refresh_runs`.
- Scheduled path (optional scheduler container) calls the same method once daily after a configurable time, with bounded retry if the latest close is not yet available. Manual `POST /prices/refresh` always available.

### TradingCalendar
Wraps the chosen exchange-calendar library to answer: "is `d` a completed US regular session?", "what is the latest completed session as of now?", "list sessions in `[a,b]`". This isolates the one external correctness dependency behind a small interface so it can be tested with fixed clocks.

### Frontend
- Typed API client generated from / aligned with OpenAPI.
- Views: **Portfolio creation** (name, cash, seed positions with the quote-confirmation flow), Dashboard, Portfolio detail (+ simulated-trade dialog with quote confirmation), Comparison (Recharts), Settings/help (+ demo controls in demo mode: next-session, reset). Missing points render as chart gaps (null), never `0`. Mobile-first CSS, accessible labels, mandatory price-only caveat on the comparison.
- **Quote-confirmation flow (Req 14.5):** seed entries and trades first call `GET /quote`, display the resolved price and "as of" session date, and submit with that `expected_quote_date`; a changed quote surfaces as validation feedback.
- **Scripted demo path (Req 15):** a documented click-path exercises create → fork → branch trade → `next-session` → compare → `reset`, used both as the two-minute demo and as a frontend test.
- No API-key input anywhere in the UI.

---

## Data model

PostgreSQL via SQLAlchemy 2 + Alembic. `NUMERIC(18,6)` for money/prices (serialized to the client as strings), `INTEGER` for quantities.

```
portfolios
  id PK · name · kind(main|branch) · parent_id FK? · fork_date? ·
  fork_parent_sequence? · baseline_nav NUMERIC? · created_at · mode(live|demo)
  constraints: unique(kind=main per mode) via partial unique index;
               branch requires parent_id + fork_date + baseline_nav

seed_positions
  portfolio_id FK · symbol · quantity INT · seed_date
  unique(portfolio_id, symbol) · immutable

portfolio_seed_cash            (seed cash stored separately per brief §4)
  portfolio_id FK unique · amount NUMERIC · seed_date

trades
  id PK · portfolio_id FK · symbol · side(buy|sell) · quantity INT>0 ·
  price NUMERIC>0 · price_date · executed_at · sequence BIGINT ·
  client_request_id · provenance
  unique(portfolio_id, client_request_id) · unique(portfolio_id, sequence)
  append-only (no update/delete in app layer)

price_bars
  id PK · symbol · session_date · close_raw NUMERIC · fetched_at ·
  provider · mode(live|demo) · (open/high/low/volume optional)
  unique(symbol, session_date, provider, mode)

refresh_runs
  id PK · started_at · finished_at? · status · error_summary? · counts(json)
  (never stores secrets)

action_flags (optional)
  id PK · symbol · action_date · reason · source
```

Positions and cash balances are **reconstructed** from `seed_positions + portfolio_seed_cash + trades`; they are not stored as mutable running totals. This keeps the ledger honest and append-only (Req 3.6).

### Decimal and serialization rules
- All ledger math uses Python `Decimal`; no float ever touches a balance.
- API serializes money/prices as **strings** (e.g. `"10330.000000"`); the frontend formats for display only (presentation rounding).
- Rounding tolerance for attribution reconciliation is documented (e.g. `1e-6`) and applied only at the equality assertion, not during accumulation.

---

## Correctness: the mandatory numeric fixture as a design contract

The fixture from brief §3 is encoded as fixed demo `price_bars` and a scripted ledger, and becomes the backbone test of `ValuationService`:

| Date | AAPL | MSFT | NVDA | Main NAV | Branch NAV | Δ$ | Δpp |
|------|------|------|------|----------|------------|----|-----|
| T0   | 200  | 400  | 120  | 10,000   | 10,000     | 0    | 0.00 |
| T1   | 220  | 390  | 138  | 10,330   | 10,430     | +100 | +1.00 |
| T2   | 210  | 410  | 138  | 10,330   | 10,390     | +60  | +0.60 |

(Δpp at T2 = 100 × (10,390/10,000 − 10,330/10,000) = 100 × (0.039 − 0.033) = **+0.60 percentage points**.)

- Branch at T0 buys 4 AAPL, sells 2 MSFT (self-financed, zero net cash, zero immediate P&L) → shares 14/3/10.
- T1 contributions: AAPL `(14−10)×(220−200)=+80`, MSFT `(3−5)×(390−400)=+20`, NVDA `0` → sum +100 = Δ$. ✓
- At T1 branch sells 4 AAPL @220 → cash 5,680, shares 10/3/10.
- T2 interval AAPL contribution `(10−10)×(210−220)=0` → cumulative AAPL stays +80; MSFT cumulative `+20 + (3−5)×(410−390) = +20 − 40 = −20`; total +60 = Δ$. ✓

This dynamic-holdings case is the explicit guard against simplistic "today's share diff × full price change" attribution (Req 8.7, Req 8.13).

---

## Error handling

| Condition | Layer | Result |
|-----------|-------|--------|
| Bad quantity/symbol/cash | API/validation | 400, no write |
| Stale `expected_quote_date` | TradeService | 409, no write |
| Missing required quote | TradeService / ValuationService | 400 (trade) / explicit gap (valuation) |
| Insufficient cash / oversell | TradeService | 400, no write, inside txn |
| Duplicate `client_request_id`, same payload | TradeService | prior result, one effect |
| Duplicate `client_request_id`, different payload | TradeService | 409 |
| Second main for a mode | PortfolioService | 409 |
| New ticker not in cache | QuoteService | fetch (live) / fixture (demo), else not-available — never invented |
| Invalid symbol on `GET /quote` | QuoteService | 4xx not-available, no secret leak |
| Demo control invoked in live mode | Demo routers | inert/unavailable; never touches live data |
| Comparison window crosses `action_flags` date | ValuationService | `corporate_action_invalid`, qualified (no unqualified delta) |
| Provider 401/403/429 | EodhdClient | no retry, surfaced error, no secret leak |
| Provider timeout/transient | EodhdClient | bounded retry then clear error |
| Malformed/missing bars | PriceService | detected, missing-data state |
| Concurrent refresh | RefreshService | advisory lock serializes |
| Incomplete attribution window | ValuationService | attribution unavailable |

Live mode never silently falls back to demo (Req 7.3): a live portfolio with unavailable data shows missing/stale, not fabricated numbers.

---

## Testing strategy

### Backend (Pytest)
- **Accounting unit tests**: the full numeric fixture (T0/T1/T2), including the dynamic-holdings attribution and reconciliation equality within tolerance; no-trade zero-delta case; zero-cost reallocation preserves NAV.
- **Ledger/fork tests**: independence (branch trades don't touch parent/siblings), immutable fork snapshot, fork refused when baseline unvaluable, distinct forks use distinct `B0`.
- **Validation/rejection tests**: insufficient cash, oversell, zero/negative/fractional qty, invalid symbol, stale/missing quote — all reject with no writes.
- **Idempotency/concurrency (real PostgreSQL, in Milestone 3)**: same id same payload → one effect; same id different payload → 409; idempotency re-checked under the row lock; concurrent buys cannot overspend; fork snapshot taken under parent lock. These run against a real test Postgres (not sqlite) because row-level locking and concurrent transactions are the behavior under test — they live in Milestone 3, not deferred to delivery.
- **Zero-delta regression**: frozen (idle) branch vs. a main that trades after the fork produces the correct nonzero delta; identical histories produce zero delta.
- **Quote-resolution tests**: brand-new ticker resolves a first quote (live fetch / demo fixture) and caches it; invalid symbol → not-available; one shared path across quote/trade/seed.
- **Demo-clock tests**: cursor advances T0→T1→T2; historical demo quotes not stale; reset restores initial state; demo controls never touch live data.
- **Adapter tests**: fake HTTP (respx/monkeypatched `httpx`) for 401/403/429/timeout/malformed/missing-bar; cache dedup; missing-range only; no secret in logs; no overwrite of valid rows.
- **Calendar tests**: weekends/holidays not counted as missing; latest-completed-session logic with a fixed clock.
- **Integration test (Milestone 6)**: against a real test PostgreSQL (Docker), end-to-end create→fork→trade→compare (full-path coverage; complements the Milestone 3 concurrency/idempotency DB tests).
- A process-local config override is used for tests (e.g. test settings / env), never editing a committed `.env`.

### Frontend (Vitest + Testing Library)
- Renders fixture numbers correctly; missing points render as gaps not `$0`; price-only caveat present; trade dialog validation feedback; empty/error states; mobile layout smoke test.

### Live verification (separate, user-gated)
Passing mock tests is distinct from live EODHD verification. Live checks run only locally with a user-supplied key via `.env`, during Milestone 2, and are reported with exact commands and observed output — never fabricated.

---

## Deployment and packaging

- `docker-compose.yml`: `db` (Postgres, named volume for persistence), `backend` (FastAPI + Alembic migrations on start), `frontend` (Vite build served statically or dev server), optional `scheduler` (same image, scheduled-refresh entrypoint).
- **Network binding (Req 13.5/13.6):** backend and frontend publish ports bound to `127.0.0.1` only (e.g. `127.0.0.1:8000:8000`), so the app is not reachable from other hosts by default. `db` publishes **no** host port; it is reachable only on the internal Compose network by `backend`/`scheduler`. The README states plainly that authentication and a security review are prerequisites for any public or shared-network deployment.
- Restart persistence verified by the named volume (Req 12.2).
- CI (GitHub Actions): install pinned deps, run Alembic, run Pytest (with a Postgres service), run Vitest + typecheck + frontend build.
- `.env.example` with `EODHD_API_KEY=` placeholder and `MODE=demo` default; real `.env` gitignored.
- README: architecture diagram, setup, test commands with real output, schema overview, data assumptions (price-only, raw close, daily only), two-minute demo script, Stage 2 backlog.

---

## Design decisions explained (learning notes)

1. **On-demand valuation over an event store.** The history is tiny and must be auditable; recomputing from the immutable ledger is simpler and impossible to desync. We revisit only if performance demands it (YAGNI).
2. **Row locks, not optimistic retries, for cash safety.** `SELECT ... FOR UPDATE` on the portfolio is the plainest way to prevent concurrent overspend without inventing a retry protocol.
3. **Strings for money on the wire.** JSON numbers are floats in most clients; serializing `Decimal` as strings keeps the browser from re-introducing float error into displayed money.
4. **Mode partition instead of a shared cache.** Cheaper to reason about and impossible to leak demo prices into live valuations, at the small cost of duplicate bars across modes.
5. **Attribution "unavailable" over "estimated".** For incomplete windows, an honest gap beats a number that won't reconcile — matching the brief's Stage 1 preference and the "distinguish missing from zero" rule.
6. **Calendar library, not weekend heuristics.** Market holidays are irregular; a validated calendar is the only correct way to tell a closed session from a missing one.
7. **One quote-resolution path.** New-ticker first quotes, trade quotes, and seed prices all route through `QuoteService`, so there is a single cache and a single validation surface — fewer places to get "invent a price" wrong.
8. **Idempotency inside the lock.** Checking `client_request_id` under the row lock (not before it) is what makes two simultaneous identical submissions resolve to one effect; the unique constraint is a backstop, not the primary mechanism.
9. **Demo clock instead of mocking the system date.** A dedicated demo cursor keeps historical fixture dates valid and advanceable without touching live time or live data, which keeps demo and live cleanly isolated.
