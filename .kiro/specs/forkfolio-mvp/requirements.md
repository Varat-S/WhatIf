# Requirements — forkfolio-mvp

## Introduction

Forkfolio is a small, finished, educational portfolio experimentation application. A single user maintains a *main* portfolio, *forks* it into independent alternatives (branches), changes holdings using *simulated* transactions, and observes and explains differences in performance using EODHD daily closing prices.

The governing metaphor is **branching and diffing in Git**, not a brokerage or trading engine. This is a solo student hackathon project (Stage 1 MVP). The finish line is a **reproducible, runnable MVP** with honest, auditable numbers and clearly disclosed limitations — not an institutional trading system.

Stage 1 is deliberately constrained: single user, USD only, long-only, integer shares, daily data only, price-only accounting (no cash yield, no dividends, no splits, no fees, no external flows after seed). All Stage 2 items are explicit non-goals and must not be implemented in this spec.

### Source of truth and conventions
- This requirements document derives from the handoff brief; the brief remains the unchanged reference.
- Acceptance criteria use EARS phrasing (WHEN/IF/THEN/SHALL) where it adds precision.
- "Simulated trade", "price-only", and "as of {date}" are mandatory, literal UI/label terms.
- Monetary values and prices are decimals (NUMERIC/Decimal); quantities are integers. No float arithmetic for ledger balances.

### Resolved decisions (confirmed by owner — binding for implementation)
1. **Fork baseline timing vs. same-day reallocation — CONFIRMED.** The fork baseline `B0` is the parent state captured at the parent's recorded sequence point (`fork_parent_sequence`); same-day zero-cost trades after the fork change exposure for the *next* interval but do not change fork-date NAV.
2. **EODHD endpoint and plan coverage — CONFIRMED.** The owner has an EODHD API key. Live historical EOD access SHALL be verified during implementation (Milestone 2) using a local gitignored `.env`; deterministic offline demo mode SHALL be retained and must work with no key.
3. **One main per mode — CONFIRMED.** Exactly one `main` portfolio per mode (one in `demo`, one in `live`).
4. **Strict live/demo isolation — CONFIRMED.** `mode` is a hard partition: a live portfolio only ever reads live bars; a demo portfolio only ever reads demo bars. No shared cache; demo controls never modify live data.
5. **Scheduler scope — CONFIRMED (sequenced).** The scheduled daily refresh is in scope for Stage 1 but SHALL be implemented only after the core manual-refresh and comparison workflow works.
6. **Attribution when incomplete — CONFIRMED.** Incomplete intervals SHALL be displayed as *attribution unavailable*, never as an unqualified or fabricated number.

---

## Glossary

- **Main portfolio** — the root portfolio (`kind=main`) a user seeds once.
- **Branch / fork** — an independent copy (`kind=branch`) created from the main at a fork event; has immutable fork metadata and a starting NAV (`B0`).
- **NAV** — Net Asset Value: `cash + Σ(shares_s × raw_close_s)` on a valuation date.
- **Simulated trade** — an append-only ledger entry (buy/sell) booked at a labeled completed-session close price; never an executable market price.
- **B0 / baseline NAV** — the common NAV of main and branch on the fork date.
- **Session / completed close** — a finished, fully observed US regular trading session's raw close, per a trading-session calendar.
- **Mode** — `live` (real EODHD data) or `demo` (deterministic offline fixture). Hard-partitioned.
- **Provenance** — recorded source + fetch timestamp of a price observation.
- **Contribution** — per-symbol decomposition of the branch-vs-main dollar delta over close-to-close intervals.

---

## Requirements

### Requirement 1 — Create and display a main portfolio
**User story:** As a user, I want to create a main portfolio with a name, initial cash, and optionally seeded positions, so that I have a baseline to experiment against.

#### Acceptance criteria
1. WHEN the user submits a portfolio name, initial cash ≥ 0, and zero or more seed positions, THEN the system SHALL create exactly one `main` portfolio and persist it in PostgreSQL.
2. The system SHALL support two seeding styles with the *same* accounting meaning for initial capital: (a) initial cash plus simulated buys at the latest verified completed close, and (b) existing share quantities plus cash marked at that close.
3. WHEN positions are seeded by existing quantities, THEN starting NAV SHALL equal `marked holdings + cash` (marked at the seed close), and the system SHALL NOT infer or display any historical acquisition return.
4. The system SHALL store one immutable seed record per position and the seed cash amount; these SHALL NOT be editable afterward.
5. The system SHALL display current cash and holdings for the main portfolio.
6. IF a required seed-close price is missing or stale, THEN the system SHALL reject creation with a clear message and SHALL NOT write a partial portfolio.
9. WHEN a seed position references a symbol not yet in the price cache, THEN portfolio creation SHALL resolve its seed-close price through the same quote-resolution path as trades (Requirement 14): read the cache, and in live mode fetch the missing bar via the EODHD adapter; in demo mode read the demo fixture at the demo session cursor. Seed resolution SHALL NOT invent a price and SHALL reject creation if the symbol cannot be resolved.
7. IF a main portfolio already exists for the active mode, THEN the system SHALL reject creating a second main for that mode (see resolved decision #3).
8. The system SHALL reject non-integer, zero, or negative share quantities and negative cash with a 4xx validation response and no writes.

### Requirement 2 — Fork a portfolio into an independent branch
**User story:** As a user, I want to fork my portfolio at a common daily close, so that I can explore an alternative without affecting the original.

#### Acceptance criteria
1. WHEN the user forks a portfolio with a branch name, THEN the system SHALL select the latest eligible common completed-session close and copy the parent's current share quantities and cash into a new independent `branch` portfolio.
2. The system SHALL persist immutable fork metadata: `parent_id`, `fork_date`, `fork_parent_sequence`, and `baseline_nav` (`B0`).
3. On the fork date, the system SHALL guarantee `NAV(main, f) == NAV(branch, f) == B0`, with `B0 > 0`.
4. IF the common baseline cannot be valued reliably (missing/stale quote for any nonzero position), THEN the system SHALL refuse the fork and SHALL NOT create a branch.
5. The system SHALL support multiple independently named branches of the same main; each branch SHALL be compared against the main; exactly one branch SHALL be charted at a time.
6. Trades on a branch SHALL NOT alter the parent or any sibling branch (independence), and the fork snapshot SHALL be immutable (no retroactive edits).
7. The baseline SHALL be defined as the parent state at `fork_parent_sequence`; same-day later zero-cost trades SHALL NOT change fork-date NAV but SHALL change exposure for the next interval (see resolved decision #1).

### Requirement 3 — Simulated buy/sell transactions (append-only ledger)
**User story:** As a user, I want to modify holdings via simulated buys and sells at a labeled close, so that I can model changes honestly.

#### Acceptance criteria
1. WHEN the user submits a trade (symbol, side, integer quantity > 0, `client_request_id`, `expected_quote_date`), THEN the system SHALL verify the quote and funds/position and, if valid, record an immutable trade with timestamp, price_date, simulated price, side, monotonic sequence, and provenance — atomically.
2. The system SHALL use the same latest completed and fully observed close for a trade and SHALL label the quote date; it SHALL NEVER present the price as an executable market price.
3. IF `expected_quote_date` does not match the latest valid completed session (stale), OR the required price is missing, THEN the system SHALL reject the trade with a 409 (stale) / 4xx (missing) and SHALL NOT write.
4. IF a buy exceeds available cash, OR a sell exceeds owned quantity, THEN the system SHALL reject the trade with no writes.
5. IF quantity is zero, negative, or fractional, OR the symbol is invalid, THEN the system SHALL reject the trade with a 4xx and no writes.
6. The system SHALL be append-only: previously recorded trades SHALL NOT be edited or deleted. Mistakes are corrected only by a compensating simulated trade (within constraints) or an explicit demo-data reset.
7. The system SHALL NOT permit deposits/withdrawals after creation; all branch changes SHALL self-finance from cash/sales. No shorting, margin, or fractional units.
8. Multiple same-day trades SHALL be ordered by immutable monotonic sequence; a daily valuation SHALL reflect holdings after all recorded same-date trades for that date.

### Requirement 4 — Idempotency and concurrency safety
**User story:** As a user, I want duplicate submissions and concurrent trades handled safely, so that I never double-spend or double-book.

#### Acceptance criteria
1. WHEN the same `client_request_id` is submitted twice with an identical payload, THEN the system SHALL apply exactly one effect and return the original result.
2. IF the same `client_request_id` is submitted with a different payload, THEN the system SHALL return a 409 conflict and SHALL NOT write.
3. WHEN concurrent buys race against the same cash, THEN the system SHALL use DB transactions and row-level locking (or equivalent atomic writes) so total spending SHALL NOT exceed available cash.
4. `client_request_id` SHALL be unique per portfolio.
5. The idempotency check SHALL be performed *inside* the locked database transaction: after acquiring the portfolio row lock, the system SHALL re-check for an existing `(portfolio_id, client_request_id)` record before writing, so that two concurrent identical submissions resolve to exactly one effect (the second observes the first's committed row and returns it, or conflicts on different payload).
6. WHEN creating a fork snapshot, THEN the system SHALL acquire the parent portfolio row lock so the snapshot is taken from a stable parent state (no concurrent parent trade can interleave the copied holdings/cash and `fork_parent_sequence`).

### Requirement 5 — EODHD market-data adapter and cache
**User story:** As a user, I want daily US equity/ETF prices fetched, cached, and reused, so that valuations are consistent and fetches are economical.

#### Acceptance criteria
1. The system SHALL fetch daily raw OHLCV from the documented EODHD EOD endpoint (verified against current docs and the user's plan during implementation), using raw close for valuation, with symbols in provider convention (e.g. `AAPL.US`).
2. The system SHALL cache observations by `(symbol, session_date, provider, mode)`, uniquely, and reuse them across all portfolios; it SHALL request only missing/new ranges where possible.
3. The system SHALL NEVER overwrite or duplicate a valid cached observation accidentally, and SHALL record provenance and fetch timestamp.
4. The system SHALL use request timeouts and bounded retries for transient failures, with NO retry storm on 401/403/429, and SHALL report failures clearly.
5. The system SHALL NEVER silently substitute demo prices into live portfolios; demo and live bars SHALL be hard-partitioned by `mode` (see resolved decision #4).
6. The system SHALL read `EODHD_API_KEY` server-side only from a gitignored `.env`; it SHALL NOT log tokens or forward them or secret-bearing URLs to the browser. A `.env.example` with placeholders SHALL be provided.
7. The system SHALL provide a manual refresh and a `GET /prices/status` reporting latest provider data, refresh errors, and missing/stale instruments.
8. IF provider returns 401/403/429, a timeout, malformed data, or missing bars, THEN the system SHALL detect it and surface a clear error without leaking secrets.

### Requirement 6 — Trading-session calendar and scheduled refresh
**User story:** As a user, I want weekends and holidays treated correctly and a once-daily refresh, so that data freshness is accurate and sessions are not mistaken for gaps.

#### Acceptance criteria
1. The system SHALL use an exchange-calendar library (or a clearly validated trading-session calendar) and SHALL NOT treat weekends/market holidays as missing sessions.
2. The system SHALL support one configurable once-daily scheduled refresh that runs after expected data availability, with bounded retry if the provider close is not yet available (see resolved decision #5).
3. Manual refresh SHALL always be available regardless of the schedule.
4. The system SHALL use a database lock (or equivalent) to prevent duplicate concurrent refresh runs.
5. The system SHALL record each refresh in `refresh_runs` (started/finished/status/error summary/counts) and SHALL never store or log secrets.

### Requirement 7 — Deterministic offline demo mode
**User story:** As a user (or judge), I want a demo that runs with no API key, so that the app is reproducible without a subscription.

#### Acceptance criteria
1. WHEN no `EODHD_API_KEY` is configured, THEN demo mode SHALL work fully using a deterministic, clearly labeled offline fixture.
2. Demo fixtures SHALL be separate from live ledgers and SHALL NOT be represented as live data.
3. IF the app is in live mode and live data is unavailable, THEN the system SHALL NOT silently fall back to demo prices; it SHALL surface a missing/stale-data state.
4. The demo fixture SHALL reproduce the mandatory numeric fixture (Requirement 8) exactly.

### Requirement 8 — Valuation, comparison, and attribution (accounting correctness)
**User story:** As a user, I want correct NAV, returns, deltas, and per-symbol attribution, so that the comparison is auditable and honest.

#### Acceptance criteria
1. The system SHALL compute `NAV(p,t) = cash(p,t) + Σ_s [shares(p,s,t) × raw_close(s,t)]`.
2. The system SHALL compute `Return(p,t) = NAV(p,t)/B0 − 1`, using the same `B0` denominator for both sides and permitting no external flows.
3. The system SHALL compute `DollarDelta(t) = NAV(branch,t) − NAV(main,t)`.
4. The system SHALL compute `ReturnDeltaPP(t) = 100 × (Return(branch,t) − Return(main,t))` and SHALL label it as **percentage points**, never conflating it with relative percent difference.
5. The system SHALL compute per-symbol contribution over each close-to-close interval `u→v` as `[shares(branch,s,u after close trades) − shares(main,s,u after close trades)] × [close(s,v) − close(s,u)]`, summed over consecutive valid sessions from the fork baseline.
6. WHEN all required sessions in the window are valid, THEN the cumulative sum of per-symbol contributions SHALL equal the endpoint dollar delta within a documented rounding/display tolerance.
7. The system SHALL NEVER use today's share difference times the full historical price change when holdings changed during the period (no simplistic attribution).
8. IF any attribution interval is incomplete, THEN the system SHALL show **attribution unavailable** (preferred for Stage 1) rather than an unqualified or fabricated number (see resolved decision #6).
9. The system SHALL build, per comparison, the union of instruments held on either side over the date range; a valuation date SHALL require valid same-session quotes for all nonzero positions and any trades needed; interval attribution SHALL require both closes for carried positions.
10. The system SHALL NOT forward-fill or interpolate prices; incomplete data SHALL show an explicit missing-data state, not a misleading number, while retaining past valid dates.
11. The system SHALL value a branch from its fork date onward only; it SHALL NOT chart a branch before it existed and SHALL NOT use any future (look-ahead) close.
12. Self-financed trades at a close SHALL create zero immediate P&L; cash SHALL have zero yield.
13. The mandatory numeric fixture SHALL hold exactly: NAV $10,000 at T0; at T1 delta +$100, returns 3.30% / 4.30%, delta +1.00 pp, contributions AAPL +80 / MSFT +20 / NVDA 0; at T2 delta +$60 with AAPL cumulative +80, MSFT cumulative −20, total +60 (dynamic-holdings case).
14. A zero delta SHALL follow from *identical exposure and cash histories*, not merely from the branch being idle. Specifically: WHEN neither portfolio trades after the fork, OR both sides have identical holdings and cash on a valuation date, THEN their returns SHALL be identical and the delta SHALL be zero. A frozen (idle) branch compared against a main that trades after the fork SHALL generally produce a nonzero delta; the system SHALL NOT assume a no-trade branch implies zero delta.
15. Distinct forks SHALL each use their own `B0`; comparisons SHALL use common dates only.

### Requirement 9 — Corporate-actions caveat (price-only honesty)
**User story:** As a user, I want splits/dividends limitations disclosed, so that I am not misled by raw prices.

#### Acceptance criteria
1. The system SHALL be price-only: it SHALL NOT automatically adjust shares for splits or account for dividends, and SHALL NOT claim total return.
2. A price-only / corporate-actions caveat SHALL always be visible on the comparison chart and in the README.
3. The system SHALL provide a manual `action_flags` annotation for a suspected unsupported corporate action; it SHALL NOT claim automatic split detection.
4. IF a split is known (from available data or a user annotation), THEN the system SHALL flag the affected comparison as invalid from that date and SHALL NOT present an unqualified delta.
5. The system SHALL NOT mix adjusted-close series with raw share counts and execution prices.

### Requirement 10 — Comparison views and data-quality presentation
**User story:** As a user, I want clear views of value, diffs, history, and freshness, so that I can read and trust the comparison.

#### Acceptance criteria
1. The system SHALL provide a Dashboard showing main value, cash, total return since seed (if valid), a list of branches with common-date delta, and quote mode/date and freshness.
2. The system SHALL provide a Portfolio detail view with holdings, cash, transaction history, a create-branch button (on main), and a simulated-trade dialog showing quote date, cost/proceeds, post-trade estimate, and validation feedback.
3. The system SHALL provide a Comparison view: selected branch vs main rebased to the fork date, a value/return chart, dollar and percentage-point delta, holdings differences, a contribution table/bar chart, and the price-only caveat.
4. The system SHALL render missing valuations as explicit gaps, distinct from `$0` values.
5. The system SHALL provide a Settings/help view with a live/demo indicator, manual refresh, last refresh status, and limitations; it SHALL NOT offer any API-key input in the frontend.
6. The system SHALL provide empty-state and backend/network-error states.
7. The UI SHALL be mobile-first and responsive, with accessible form labels, and SHALL use precise labels ("simulated trade", "price-only", "as of"); it SHALL NOT display recommendation badges or clone proprietary product designs.

### Requirement 11 — API contract and error semantics
**User story:** As a developer, I want a stable, documented API, so that the frontend and tests are reliable.

#### Acceptance criteria
1. The system SHALL expose: `GET /health` (readiness separable if useful); `POST /portfolios`; `GET /portfolios`; `GET /portfolios/{id}`; `POST /portfolios/{id}/fork`; `POST /portfolios/{id}/trades`; `GET /portfolios/{id}/trades`; `GET /quote` (quote resolution, Requirement 14); `POST /prices/refresh`; `GET /prices/status`; `GET /comparisons/{branch_id}`; and, in demo mode only, `POST /demo/next-session` and `POST /demo/reset` (Requirement 15).
2. The comparison endpoint SHALL return baseline, dates, NAV series, cumulative returns, monetary and percentage-point delta, holdings diff, attribution, and completeness/freshness flags plus the price-only caveat.
3. The system SHALL use consistent 4xx validation responses and 409 for stale-quote / duplicate-conflicting-intent conflicts, with meaningful provider errors.
4. The system SHALL return stable, typed response shapes and SHALL NEVER leak raw tokens or secret-bearing upstream URLs.
5. The system SHALL publish generated OpenAPI documentation of exact contracts and SHALL NOT implement nonessential endpoints.

### Requirement 12 — Persistence, packaging, delivery, and CI
**User story:** As a user, I want to run everything from documented Docker Compose commands and keep my data across restarts, so that the MVP is reproducible.

#### Acceptance criteria
1. PostgreSQL SHALL be canonical; browser local storage SHALL NOT be the portfolio ledger.
2. WHEN containers are restarted, THEN portfolios, trades, and prices SHALL be retained.
3. The system SHALL run from documented Docker Compose commands with services: database, one application backend, a frontend (separate build/container allowed), and an optional lightweight scheduler sharing backend code — no services beyond these.
4. The system SHALL pin backend dependencies and lock frontend dependencies.
5. The system SHALL provide automated backend tests (Pytest), frontend tests (Vitest), at least one integration test against a real test PostgreSQL, and a CI workflow.
6. The system SHALL use Alembic migrations with constraints and indexes, and SHALL NOT over-normalize.
7. The system SHALL NOT commit credentials; `.env` SHALL be gitignored and `.env.example` provided.
8. The README SHALL include an architecture diagram, setup, tests, schema overview, data assumptions, demo instructions, and a Stage 2 backlog; a fresh-clone setup SHALL be verified.
9. All test runs SHALL record exact commands and observed results; the system SHALL NOT report fabricated test counts or unverified deployments.

### Requirement 13 — Scope guardrails (Stage 2 non-goals)
**User story:** As the project owner, I want Stage 2 features kept out, so that the MVP stays simple and finishable.

#### Acceptance criteria
1. The system SHALL NOT implement any Stage 2 item: real money, broker connections, orders, trading recommendations, LLMs, forecasts, auto-trading, notifications, imports, retroactive historical forks, multiple currencies, user-defined strategies, automated frozen branches, dividend/split accounting, transaction costs/slippage, post-creation deposits/withdrawals, portfolio merges, ratios needing extra data, multi-user auth, Kubernetes, Kafka, Redis, Terraform, microservices, or public cloud deployment.
2. The app SHALL be single-user, USD, long-only, integer shares, daily data only, price-only, with no cash yield and no external flows after seed.
3. The app SHALL be private/local use and SHALL NOT be exposed to the public Internet without authentication and further security review.
4. The system SHALL prefer the simplest correct implementation over extensibility for hypothetical scale, and SHALL NOT begin Stage 2 without explicit approval.
5. Local deployment SHALL bind only to `localhost`/`127.0.0.1` by default (backend and frontend published ports), so the app is not reachable from other hosts out of the box.
6. PostgreSQL SHALL remain on the internal Docker Compose network and SHALL NOT publish a host port by default; only the application services reach it.
7. The README SHALL state explicitly that authentication and a security review are required before any public or shared-network deployment.

### Requirement 14 — Quote resolution for new and existing tickers
**User story:** As a user, I want a symbol I have never held to receive a first quote before I trade or seed it, so that creation and trades always use a real, cached, labeled close.

#### Acceptance criteria
1. The system SHALL provide `GET /quote` taking a symbol (and implicitly the active mode) and returning the latest valid completed-session close with its session date, provenance, and mode — or an explicit not-available/invalid-symbol result. It SHALL NOT return an executable or future price.
2. WHEN a requested symbol is absent from the price cache, THEN quote resolution SHALL attempt to populate it through the existing adapter path: live mode fetches the missing bar via the EODHD adapter and caches it (upsert-if-absent, with provenance); demo mode reads the deterministic demo fixture at the current demo session cursor.
3. The same quote-resolution path SHALL back trade quote verification (Requirement 3) and seed-price resolution (Requirement 1.9), so there is one code path and one cache for all first and repeat quotes.
4. IF the symbol is invalid, or no completed-session close is available, THEN `GET /quote` SHALL return a clear 4xx/not-available state without inventing a price and without leaking secrets.
5. The frontend SHALL provide a quote-confirmation flow: before a seed entry or a simulated trade is submitted, the UI SHALL request the quote, display the resolved price and "as of" session date for the user to confirm, and submit the follow-on request with that `expected_quote_date`. A stale/changed quote SHALL surface as validation feedback, not a silent substitution.

### Requirement 15 — Deterministic demo clock and session cursor
**User story:** As a user demonstrating the app, I want historical demo quotes accepted and advanceable on a fixed timeline, so that demos are reproducible and not rejected as stale against the real calendar.

#### Acceptance criteria
1. Demo mode SHALL use a deterministic demo session cursor (a demo "current session") rather than the real current date; the latest valid completed close in demo mode SHALL be the bar at the cursor, so historical demo quotes are NOT rejected as stale.
2. The system SHALL provide `POST /demo/next-session` to advance the demo cursor to the next demo session (e.g. T0 → T1 → T2), enabling a scripted, reproducible demonstration.
3. The system SHALL provide `POST /demo/reset` to reset demo ledgers and the demo cursor to the initial state for a clean repeat demonstration.
4. Demo controls SHALL operate only on demo-mode data; they SHALL NEVER modify, advance, or reset any live portfolio, live price bar, or live refresh state.
5. The demo cursor and demo controls SHALL be unavailable (or inert) in live mode; live mode SHALL continue to use the real trading-session calendar and real latest-completed-session logic.
