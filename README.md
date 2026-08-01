# vibe-trade

A personal, local-first trading journal and review tool for a **Bybit**
perpetual-futures account. It pulls your own trade history, reconstructs it into
whole positions ("episodes"), and turns that into a daily journal and a
TradeZella-style web app — for one user, on your own machine, at zero operating
cost.

It is a **review** tool, not a live dashboard. Watching positions in real time is
Bybit's job; this tool's job is to record what happened and help you see your own
behavior in it.

## Status

Bootstrapping the data-ingestion stage. The design is settled (see `docs/`); the
code is being built in the deliberate order below.

- [x] Project scaffold, constraints (`CLAUDE.md`), specs (`docs/`)
- [ ] `probe.py` — one signed call, capture a real API response *(written, needs your key to run)*
- [ ] `dump.py` — full REST backfill of executions *(written, needs your key to run)*
- [ ] `stream.py` — websocket event logger
- [ ] `build.py` — position reconstruction (executions → episodes → lots)
- [ ] `views.sql` — metrics + anomaly rules
- [ ] `mcp.py` — query tools for Claude
- [ ] web app (FastAPI + React)

## Getting started

New here? Follow **[`TUTORIAL.md`](TUTORIAL.md)** — a full step-by-step walkthrough
from installing Python to landing your first data, with a troubleshooting table.
The short version:

1. **Create a Bybit API key** with the minimum permissions: **read-only**,
   **withdrawal disabled**, **IP-whitelisted**. Worst case for a leaked read-only
   key is trade-data exposure, never loss of funds.

2. **Configure**

   ```bash
   cp .env.example .env      # then fill in your key/secret
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Probe** — confirm signing works and capture the real response shape. Read the
   code first, then:

   ```bash
   python probe.py
   ```

   This writes `docs/sample_response.json` (gitignored — it contains your real
   trade data). That file becomes the ground truth for field names downstream.

4. **Dump** — back-fill your execution history into `raw/`. Resumable; safe to
   re-run.

   ```bash
   python dump.py
   ```

## How it's laid out

See **`CLAUDE.md`** for the hard constraints (Decimal-only math, immutable raw
dumps, reconciliation gate, etc.) and **`docs/`** for the full design:

- `docs/journal-v1.1-spec.md` — product scope, the daily journal, the five
  anomaly rules, the web screens.
- `docs/schema-and-state-machine.md` — SQLite schema, the position state machine,
  and its test cases.
- `docs/deferred.md` — everything intentionally left out of v1, with the reasoning
  and the preserved designs.

> The specs in `docs/` were reconstructed from the design conversation that
> produced this project. If you have the original spec artifacts, reconcile them.
