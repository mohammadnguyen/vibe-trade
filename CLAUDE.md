# CLAUDE.md — working constraints for this repo

A personal trading journal and review tool for **one user**, built around a
**Bybit** account, **perpetual (linear) futures first**. It runs locally, costs
nothing to operate, and its trade data never goes to the cloud.

These rules exist because a new session starts with no memory of them. Read this
file before writing code. The design decisions behind each rule are in
`docs/journal-v1.1-spec.md` and `docs/schema-and-state-machine.md`.

## Golden rules

1. **Decimal, never float.** Every price, quantity, fee, and PnL is `decimal.Decimal`.
   Parse JSON numbers from their string form (Bybit returns numbers as strings —
   keep them as strings until you wrap them in `Decimal`). A single float in the
   position math silently corrupts every downstream statistic.

2. **Raw dumps are immutable and append-only.** Nothing ever mutates or deletes a
   file under `raw/`. `dump.py` and `stream.py` do **I/O only** — no parsing, no
   transformation, no database writes. Their one job is to land exchange responses
   on disk verbatim. If a response is wrong, you re-fetch into a new file; you
   never edit the old one.

3. **`build.py` is pure, idempotent derivation.** raw → executions → episodes →
   lots. Running it twice on the same raw input produces byte-identical output.
   The database is a cache; `raw/` is the source of truth and can rebuild it.

4. **Episode identity is derived from exec_ids, not assigned.** An episode's stable
   handle is the set of exchange `execId`s it contains. User-supplied data (trade
   intentions, later) links to episodes by **exec_id intersection**, never by a
   generated episode primary key. This is what keeps hand-entered notes from being
   orphaned every time the state machine is fixed and re-run. See
   `docs/schema-and-state-machine.md`.

5. **Reconciliation is a gate.** Reconstructed PnL must match Bybit's Closed-PnL
   within tolerance before any aggregate screen (dashboard, calendar, reports)
   is built or shown. A pretty dashboard with wrong numbers is worse than none —
   it makes false conclusions persuasive. Order is fixed: dump → state machine →
   **reconciliation passes** → trade-detail UI → everything else.

6. **Hedge mode is rejected, not supported.** If both `positionIdx` sides are
   non-zero, refuse to emit an episode and mark the span `unsupported`. This is a
   test case, not a feature.

7. **Dust is never silently zeroed.** Use a Decimal epsilon to close a position,
   and record the residual. Rounding a leftover 0.0001 to zero would hide a
   *missed execution* — exactly the thing worth detecting.

8. **Verify Bybit V5 against the docs — do not write from memory.** Endpoint
   fields, the query-window limit (currently ~7 days), the retention window
   (currently ~2 years), and the cancelled-conditional-order lookback (short,
   ~24h) all change. Confirm current values before relying on them. The reference
   for real field names is `docs/sample_response.json` (produced by `probe.py`),
   not the model's recollection.

## Workflow rules

- **One file at a time.** Don't scaffold six modules in one pass; each becomes
  undebuggable. Get one working, commit, move on.
- **Show code before running**, at least for the first exchange calls.
- **Commit every task that works**, so a later change can't silently break it.
- **Never call a write/trade endpoint.** This tool is read-only by construction.

## Pipeline (target shape)

```
dump.py     REST backfill + daily incremental  → raw/ (append-only JSON)
stream.py   private websocket event logger      → raw/ (events, unparsed)
build.py    raw → executions → episodes → lots   (idempotent) → SQLite
views.sql   metrics + 5 anomaly rules            (SQL views)
mcp.py      query tools exposed to Claude        (ad-hoc questions)
web/        FastAPI (JSON) + Vite/React/TS/Tailwind over the same SQLite
```

Data model: `Fill (execution) → Position episode → Lot → Session/Day`.

Build order for the UI: **trade-detail page first** — it is the state machine's
debugging surface (a mis-counted add or an un-split reversal is visible to the
eye there, invisible in an aggregate).

## Deferred — do not build in v1

Real-time intention capture (push/Telegram), the AI narrative section, MAE/MFE,
counterfactual replay, monthly statistics, multi-asset (US equities, futures),
and 24/7 remote hosting. Rationale and preserved designs are in
`docs/deferred.md`.
