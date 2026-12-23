# Tasks — forkfolio-mvp

Implementation plan as discrete, test-driven coding steps. Grouped by the brief's milestones (§7). Each milestone ends at a reviewable, runnable demo gate — **do not proceed past a gate without owner review**. Do not begin any task until requirements and design are approved. Do not implement Stage 2.

Checkbox legend: `[ ]` not started · `[-]` in progress · `[x]` complete.

---

## Milestone 1 — Scaffold and demo vertical slice

- [ ] 1. Initialize backend project skeleton
  - Create FastAPI app, `pyproject`/pinned deps (Python 3.12), settings module reading `MODE` and `EODHD_API_KEY` from env, `.env.example`, `.gitignore`.
  - Add `GET /health` and (optional) readiness.
  - _Requirements: 5.6, 11.1, 12.4, 12.7_

- [ ] 2. Define SQLAlchemy 2 models and initial Alembic migration
  - Models: `portfolios`, `seed_positions`, `portfolio_seed_cash`, `trades`, `price_bars`, `refresh_runs`, optional `action_flags`, with NUMERIC(18,6)/INTEGER types, unique constraints and indexes from the design data model.
  - Partial unique index enforcing one `main` per `mode`.
  - _Requirements: 12.1, 12.6, 1.7, 3.6, 5.2_

- [ ] 3. Implement `DemoPriceSource` and seed the mandatory numeric fixture
  - Deterministic demo bars for AAPL/MSFT/NVDA at T0/T1/T2 (and labels), stored under `mode=demo`.
  - _Requirements: 7.1, 7.2, 7.4, 8.13_

- [ ] 4. Minimal `PortfolioService.create_main` + `GET /portfolios`, `GET /portfolios/{id}`
  - Create main from validated seed (quantity-seed style first), display cash + holdings (reconstructed).
  - _Requirements: 1.1, 1.2, 1.3, 1.4, 1.5, 1.8, 11.1_

- [ ] 5. Frontend scaffold (React/TS/Vite) with Dashboard showing persisted main holdings
  - Typed API client, Dashboard view, locked frontend deps.
  - _Requirements: 10.1, 12.4_

- [ ] 6. Docker Compose (db + backend + frontend), migrations on start, named volume
  - Document run commands; bring the slice up end to end.
  - Bind backend/frontend published ports to `127.0.0.1` only; `db` publishes no host port (internal network only).
  - _Requirements: 12.3, 12.2, 13.5, 13.6_

- [ ] 7. Backend + frontend tests for the slice; record exact commands/results
  - Pytest for `create_main`/health; Vitest render test; both green.
  - _Requirements: 12.5, 12.9_

- **GATE 1:** health + persisted main holdings visible in browser; tests green. Owner inspects before Milestone 2.

---

## Milestone 2 — EODHD adapter and cache

- [ ] 8. `TradingCalendar` wrapper over an exchange-calendar library
  - Answer completed-session / latest-session / sessions-in-range with a fixed-clock test seam.
  - _Requirements: 6.1_

- [ ] 9. `EodhdClient` live adapter with timeouts and bounded retry
  - `httpx` client, connect/read timeouts, bounded retry on transient only, **no retry** on 401/403/429; never logs/forwards token or upstream URL. Verify endpoint/field mapping against current EODHD docs and the user's plan.
  - _Requirements: 5.1, 5.4, 5.6, 5.8_

- [ ] 10. `PriceService` cache: upsert-if-absent, missing-range computation, no overwrite
  - Keyed `(symbol, session_date, provider, mode)`; compute only missing/new ranges via calendar; record provenance + `fetched_at`.
  - _Requirements: 5.2, 5.3, 5.5, 7.3_

- [ ] 11. `RefreshService` manual refresh + `POST /prices/refresh`, `GET /prices/status`
  - Advisory lock prevents duplicate runs; write `refresh_runs`; status reports latest data, errors, missing/stale.
  - _Requirements: 5.7, 6.4, 6.5, 11.1_

- [ ] 12. Adapter + cache tests (fake HTTP, deterministic fixtures)
  - 401/403/429/timeout/malformed/missing-bar detected; cache dedup; missing-range only; no secret in logs; weekends/holidays not counted as missing.
  - _Requirements: 5.8, 6.1, 12.5, 12.9_

- [ ] 12b. `QuoteService` + `GET /quote` (single quote-resolution path)
  - One path serving new-ticker first quotes, trade quotes, and seed prices: read cache → live fetch / demo-fixture miss-fill (upsert-if-absent) → return close + session date + provenance + mode, or explicit not-available/invalid-symbol. Never invents a price.
  - _Requirements: 14.1, 14.2, 14.3, 14.4, 1.9_

- [ ] 12c. `DemoClock` + `POST /demo/next-session`, `POST /demo/reset`
  - Deterministic demo session cursor so historical demo quotes are not stale; advance T0→T1→T2; reset demo ledgers + cursor; demo controls touch only demo data and are inert in live mode.
  - Tests: cursor advance, non-stale historical quote, reset, live-data isolation.
  - _Requirements: 15.1, 15.2, 15.3, 15.4, 15.5_

- [ ] 12d. Live EODHD verification with owner-supplied `.env`
  - Confirm live historical EOD access and field mapping locally using the owner's key; report exact commands + observed output; retain offline demo mode. (Distinct from mock tests.)
  - _Requirements: 5.1, 12.9 (clarification #2)_

- [ ] 13. Scheduled once-daily refresh (optional scheduler container)
  - Configurable timing, bounded retry if close not yet available; manual always available. Add only after manual refresh **and** the comparison workflow (Milestone 4) work (clarification #5).
  - _Requirements: 6.2, 6.3, 12.3_

- **GATE 2:** mock tests green; `GET /quote` and demo clock working; live key verified locally with owner's `.env`, reported separately with real output. Owner inspects.

---

## Milestone 3 — Ledger and forks

- [ ] 14. `PortfolioService.fork` + `POST /portfolios/{id}/fork`
  - Acquire the **parent** portfolio row lock (`SELECT ... FOR UPDATE`) before snapshotting so no concurrent parent trade interleaves holdings/cash/`fork_parent_sequence`; select latest eligible common completed close; compute `B0`; store immutable fork metadata; refuse if baseline unvaluable or `≤ 0`.
  - _Requirements: 2.1, 2.2, 2.3, 2.4, 2.7, 4.6, 11.1_

- [ ] 15. `TradeService.place_trade` + `POST /portfolios/{id}/trades`, `GET /.../trades`
  - Open txn and `SELECT ... FOR UPDATE` first; quote/funds/position checks (via `QuoteService`); monotonic sequence; append-only; cash-seed/buy styles for main creation reuse this path.
  - _Requirements: 3.1, 3.2, 3.3, 3.4, 3.5, 3.6, 3.7, 3.8, 11.1_

- [ ] 16. Idempotency inside the lock + concurrency
  - Re-check `(portfolio_id, client_request_id)` **after** acquiring the row lock (Req 4.5): same payload → return prior result (one effect); different payload → 409. Unique constraint as backstop. Concurrent buys cannot overspend.
  - _Requirements: 4.1, 4.2, 4.3, 4.4, 4.5, 4.6_

- [ ] 17. Second-seed style (cash + buys at close) and demo-data reset path
  - Finish Req 1.2 style (a); explicit reset for demo data (shared with the `POST /demo/reset` path).
  - _Requirements: 1.2, 3.6_

- [ ] 18. Ledger/fork tests (first or alongside code)
  - Independence, immutable snapshot, rejection cases (insufficient cash, oversell, zero/neg/fractional, invalid symbol, stale/missing quote) with no writes.
  - _Requirements: 2.6, 3.3, 3.4, 3.5, 12.5, 12.9_

- [ ] 18b. Real-PostgreSQL concurrency & idempotency integration tests (moved earlier, correction #7)
  - Against a real test Postgres (Docker), with parallel transactions: idempotency re-checked under lock (same id/same payload → one effect; same id/different payload → 409); concurrent buys cannot overspend; fork snapshot taken under parent lock is consistent. These run here, not deferred to Milestone 6.
  - _Requirements: 4.1, 4.2, 4.3, 4.5, 4.6, 12.5, 12.9_

- **GATE 3:** atomic trade/fork, duplicate handling under lock, independence/chronology, and real-DB concurrency/idempotency all demonstrated. Owner inspects.

---

## Milestone 4 — Valuation and attribution

- [ ] 19. `ValuationService` NAV, returns, delta
  - `as_of_holdings`, `nav`, `Return = NAV/B0 − 1`, `DollarDelta`, `ReturnDeltaPP` (labeled percentage points). No float; no look-ahead; no pre-fork charting.
  - _Requirements: 8.1, 8.2, 8.3, 8.4, 8.11, 8.12_

- [ ] 20. Interval attribution + reconciliation
  - `Δshares(u) × (close(v) − close(u))` over consecutive valid sessions; assert cumulative == endpoint delta within tolerance; **attribution unavailable** for incomplete windows; no simplistic attribution.
  - _Requirements: 8.5, 8.6, 8.7, 8.8_

- [ ] 21. Symbol-union, completeness/freshness, missing-not-zero, corporate-action flags
  - Build union; require valid same-session quotes; no forward fill/interpolation. Implement the single corporate-action mechanism (correction #5): manual `action_flags` annotation only; a window crossing an `action_date` sets `corporate_action_invalid` and the delta past that date is never presented unqualified. No automatic detection, no corporate-action accounting. Price-only caveat always present.
  - _Requirements: 8.9, 8.10, 8.15, 9.1, 9.2, 9.3, 9.4, 9.5_

- [ ] 22. `GET /comparisons/{branch_id}`
  - Return baseline, dates, NAV series, cumulative returns, monetary + pp delta, holdings diff, attribution, completeness/freshness flags, price-only caveat.
  - _Requirements: 11.1, 11.2_

- [ ] 23. Mandatory fixture + dynamic-holdings + missing-quote tests
  - T1 (+100 / **+1.00 pp** / AAPL+80, MSFT+20, NVDA 0); T2 (+60 / **+0.60 pp** / AAPL cum +80, MSFT cum −20, total +60); reallocation preserves NAV; missing quote → unavailable not zero.
  - _Requirements: 8.13, 10.4, 12.5, 12.9_

- [ ] 23b. Zero-delta regression: frozen branch vs. actively traded main (correction #1)
  - A branch that makes no trades compared against a main that trades after the fork produces the correct **nonzero** delta (not assumed zero). Identical exposure/cash histories, or neither side trading after the fork, produce zero delta. Guards against "no-trade branch ⇒ zero delta".
  - _Requirements: 8.14, 12.5, 12.9_

- **GATE 4:** fixture numbers (incl. T2 +0.60 pp), dynamic/missing cases, and the frozen-vs-active zero-delta regression pass; comparison endpoint live. Owner inspects.
  - Note: the scheduled refresh (task 13) may be implemented after this gate, since clarification #5 sequences it after the comparison workflow.

---

## Milestone 5 — UI

- [ ] 23c. Portfolio-creation UI + quote-confirmation flow (correction #8, correction #2)
  - Creation form: name, initial cash, seed positions. Each seed symbol and each trade first calls `GET /quote`, shows the resolved price and "as of" session date for confirmation, then submits with that `expected_quote_date`; a changed/stale quote surfaces as validation feedback, never a silent substitution.
  - _Requirements: 1.1, 1.9, 14.5, 10.7_

- [ ] 24. Portfolio detail view + simulated-trade dialog
  - Holdings, cash, history, create-branch button (main), trade dialog with quote confirmation (reuses the flow above), cost/proceeds, post-trade estimate, validation feedback. Precise labels.
  - _Requirements: 10.2, 14.5, 10.7_

- [ ] 25. Comparison view with Recharts
  - Branch vs main rebased to fork date; value/return chart; dollar + pp delta; holdings diff; contribution table/bar chart; price-only caveat; missing points as gaps.
  - _Requirements: 10.3, 10.4, 9.2_

- [ ] 26. Dashboard branch list + Settings/help (+ demo controls)
  - Branch list with common-date delta, mode/date/freshness; live/demo indicator; manual refresh; last refresh status; limitations; no API-key input. In demo mode only: next-session and reset controls (inert/hidden in live mode).
  - _Requirements: 10.1, 10.5, 9.2, 15.2, 15.3, 15.5_

- [ ] 27. Empty/error states, mobile-first CSS, accessible labels
  - Backend/network error and empty states; responsive layout; accessible form labels.
  - _Requirements: 10.6, 10.7_

- [ ] 28. Frontend tests + scripted full demo path (correction #8)
  - Fixture numbers render (incl. T2 +0.60 pp); gaps not `$0`; caveat visible; quote-confirmation validation feedback; mobile smoke. Exercise the documented scripted path end to end: create → fork → branch trade → `next-session` → compare → `reset`.
  - _Requirements: 10.4, 14.5, 15.2, 15.3, 12.5, 12.9_

- **GATE 5:** full scripted demo path works (create→fork→trade→next-session→compare→reset), meaningful states, no dummy data in live mode. Owner inspects.

---

## Milestone 6 — Delivery

- [ ] 29. Restart-persistence test
  - Rebuild + restart containers; portfolios/trades/prices retained via named volume.
  - _Requirements: 12.2_

- [ ] 30. Full-path integration test against real test PostgreSQL
  - End-to-end create→fork→trade→compare against a Dockerized Postgres. Complements (does not replace) the Milestone 3 concurrency/idempotency DB tests, which already ran earlier.
  - _Requirements: 12.5_

- [ ] 31. CI workflow (GitHub Actions)
  - Pinned install, Alembic, Pytest (Postgres service), Vitest + typecheck + frontend build.
  - _Requirements: 12.5, 12.9_

- [ ] 32. OpenAPI publication and typed contract alignment
  - Generated OpenAPI; stable typed shapes; no secret leakage; no nonessential endpoints.
  - _Requirements: 11.4, 11.5_

- [ ] 33. README and two-minute demo script; verify fresh-clone setup
  - Architecture diagram, setup, test commands with real output, schema overview, data assumptions, demo instructions (the scripted path), Stage 2 backlog, price-only caveat. State plainly that the app binds to localhost by default and that authentication + a security review are required before any public/shared-network deployment. Verify fresh clone + `.env.example` → `.env` flow.
  - _Requirements: 12.8, 9.2, 13.3, 13.5, 13.6, 13.7_

- [ ] 34. Final must-have audit (no Stage 2)
  - Confirm every must-have complete; if anything remains, report exactly what; do not start Stage 2.
  - _Requirements: 13.1, 13.2, 13.4, 12.9_

- **GATE 6:** Definition of Done (brief §9) demonstrably met with reproducible commands and real output.
