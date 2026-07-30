# Journal v1.1 — product spec

> Reconstructed from the design conversation. It captures the decisions that
> survived several rounds of review. Treat `CLAUDE.md` as the binding constraints
> and this as the "what and why."

## One line

A tool that runs after the close, reconstructs the day's Bybit trading from raw
fills, and produces **one page**: the day's facts, any behavioral flags, and a
place for your own reflection. Everything else exists to make that one page
accurate.

The failure mode of tools like this is not being wrong — it's being **built and
then not used**. So the daily loop is the product; the rigorous data layer is the
foundation that keeps the loop honest.

## Scope of v1

- **One exchange: Bybit.** One account.
- **Linear perpetuals first.** Other categories come later.
- **Review, not real-time.** The websocket records events; it does not drive a
  live view.
- **Local, single user, zero operating cost.** No auth system, no cloud.

Out of scope for v1: real-time intention capture, AI narrative, MAE/MFE,
counterfactual replay, monthly statistics, multi-asset. See `docs/deferred.md`.

## Data flow

```
Bybit V5 REST  ── dump.py ─┐
Bybit V5 WS    ── stream.py ┤→  raw/  (immutable, append-only JSON)
                            │
                            └→  build.py  →  SQLite: executions → episodes → lots
                                                │
                                     views.sql (metrics + 5 anomaly rules)
                                                │
                          FastAPI (JSON)  ←─────┘
                                │
                    Vite + React + TS + Tailwind  (the web app)
```

Data model, every layer traceable back to the one below it:

```
Fill (execution)  →  Position episode  →  Lot  →  Session / Day
```

- **Fill / execution** — one exchange `execId`. The atomic fact. Never derived.
- **Episode** — a complete position lifecycle: open → adds/reduces → close (or
  reversal, which splits into a close + a new open). The unit you actually review.
- **Lot** — FIFO lots within an episode, for realized-PnL attribution.
- **Session / Day** — the journal's unit.

## The daily journal page

Four sections, in order. Only section 4 needs you; section 3 (AI) is deferred, so
v1 ships sections 1, 2, and 4.

1. **Facts** — pure template, zero AI. Number of episodes, net PnL, fee + funding
   drag, largest position as a share of equity, longest hold.

2. **Flags** — rule engine, zero AI. Only triggered rules are listed; a quiet day
   says "no flags," it does not invent one. The five rules:
   1. Position size enlarged **> 50%** on the trade immediately after a loss.
   2. **Adding to a position that is currently in unrealized loss.**
   3. Hold duration **> 2× your own P75**.
   4. A stop (conditional) order was **placed and then cancelled**.
   5. Daily trade count **> your own P90**.

   These are your behavioral fingerprints (revenge-sizing, averaging down, the
   disposition effect, moving stops, overtrading). The point of the tool is
   pattern recognition, not signal prediction.

3. **Narrative** *(deferred to a later version)* — the only part AI owns. It
   stitches sections 1–2 into ≤150 plain words, under three hard prompt rules:
   cite only computed fields, never infer emotion or cause, and if there are no
   flags say so rather than manufacture one.

4. **Your input** — reflection, and (later) intended-stop / entry-reason backfill.
   Kept to two minutes on a phone; friction here is what kills the habit.

## Web app — five screens

TradeZella's form, reduced to what one person needs:

1. **Dashboard** — metric cards + equity curve + calendar heatmap.
2. **Calendar** — month grid, each day colored by net PnL; click into the day.
3. **Trade log** — episode list, filter + sort.
4. **Trade detail** — one episode's full timeline (fills, adds, exits) over the
   candles.
5. **Daily journal** — sections 1/2/4 above.

**Build screen 4 first.** It is the state machine's debugging surface: a
mis-counted add, an un-split reversal, or un-collapsed dust is obvious to the eye
on a timeline and invisible in any aggregate. It must exist before any dashboard.

Reports, Playbook, Notebook come later. Replay / backtesting is not built.

## The reconciliation gate

**No aggregate screen ships until reconstructed PnL matches Bybit's Closed-PnL
within tolerance.** The tempting failure is to build the fun frontend first and
leave the fact layer "80% done" forever, producing a beautiful dashboard with
wrong numbers. Order is fixed: dump → state machine → reconciliation passes →
trade detail → the rest. If a day fails reconciliation, the journal shows a red
line at the top ("N episodes don't reconcile today; figures are indicative") — it
does not hide the discrepancy.

## Product form and deployment

A web app (React/Vite/TS/Tailwind + FastAPI + SQLite), served locally as a single
process, installable as a PWA on the phone. It runs on your own computer; the
daily REST dump is the completeness backstop, the websocket is insurance. Remote
"open it anywhere" access (Cloudflare Tunnel / Tailscale / a cheap or free VPS) is
a deployment choice deferred until the app works locally — see `docs/deferred.md`.
