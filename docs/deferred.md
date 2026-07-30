# Deferred — out of v1, with reasoning and preserved designs

Nothing here is rejected; it is sequenced later. Kept so the decisions aren't
re-argued and the good designs aren't lost.

## Real-time intention capture

Capture what you *intended* (stop price, entry reason) **at the moment you open**,
because anything filled in after the close is contaminated by knowing the outcome.
Mechanically easy — a private-websocket handler detects 0→non-zero and pushes to
the phone (Telegram bot is the cheap channel). Two-phase input: the push asks only
for the stop price; the reason is backfilled at the close. Two timestamps
(`entry_at`, `recorded_at`) record the lag; no threshold until there's data.

Why deferred despite being the one thing TradeZella structurally cannot do: at
this trader's frequency (~10–30 trades/month, roughly half already carrying a real
conditional stop on the exchange) the marginal data is thin, and the realistic
fill-in rate is ~60–70%, not 90%. The first analysis to run instead — free, from
Week-1 data — is **hard-stop group vs mental-stop group**: same trader, same
period, one natural control experiment. Its result likely decides whether the bot
is even worth building.

### The reversed-link intention design (preserve verbatim)

The correct schema when intentions arrive:

```
trade_intentions          (immutable, never rebuilt)
    anchor_exec_ids        -- exec_ids in the position at capture time
    anchor_symbol / position_idx / captured_at
    intended_stop_price ...

episode_intention_links   (derived, rebuilt with episodes)
    intention_id / episode_id / match_method / resolved_at
```

Match rule: **exec_id intersection**. exec_id is an immutable exchange fact, so it
survives every state-machine fix. Backfilling an earlier execution grows the
episode but the anchors still intersect → still matches. A fix that splits an
episode → intersection lands on both → mark `unresolved` and let the UI resolve it
with one tap. Never delete, never orphan. With this, `episode_id` can be anything
(even a UUID); identity lives in the exec_id set.

Also record `stop_intention_status` as a small state machine (NULL cannot tell
"no plan" from "not delivered"), and split system-delay from user-delay.

## AI narrative section

The journal's section 3. LLM stitches the computed facts + flags into ≤150 words,
citing only structured fields, never inferring emotion/cause, saying "no flags"
rather than inventing one. Exposed via an **MCP server** (`get_trades`,
`get_metrics`, `get_chart_context`) so Claude Code / Claude Desktop is the query
UI — no chat UI to build. Deferred because it's last in line and lowest value; the
first three sections must stand alone.

## Analytics deferred to a monthly report

MAE / MFE (needs full 1m mark-price path backfill — a subsystem; the only v1 rule
needing mark price, "adding to a losing position," is a single point lookup, not a
path). Cluster bootstrap, pre-registered hypotheses, and sliced win-rate stats:
meaningful only past ~60 trading days, and with ≤5 pre-written hypotheses to avoid
"Thursday-afternoon SOL win-rate 80%" noise.

## Counterfactual replay

"What you'd have made under perfectly mechanical execution." Highest degrees of
freedom, easiest to fool yourself with. If ever built: freeze the rule spec to a
committed file *before* running, output a sensitivity sweep (stop ±20%, entry
delay ±1 bar, high/low slippage) not a single number, and include a random-entry
benchmark with the same exit rules. A separate project, not part of the journal.

## Multi-asset

US equities and futures. The original goal was crypto + US stocks + futures, but
each broker integration is its own ingestion + reconstruction problem. If breadth
matters more than depth, that is the strongest argument to *buy* (e.g. TradeZella,
500+ broker imports) and self-build only the thin intention-capture layer.

## 24/7 remote hosting

The app runs locally; the daily REST dump is the completeness backstop, so a
laptop that sleeps loses nothing except "open it while the machine is off." When
always-on matters, in rough order of convenience:

- **Cloudflare Tunnel + Access** — no inbound ports, TLS handled, email-code auth,
  free for one user; nothing to install on phone/laptop. Traffic transits
  Cloudflare (they terminate TLS).
- **Tailscale / WireGuard** — VPN, no third party sees traffic; needs a client.
- **Cheap VPS (~$5/mo)** — always on, also keeps `stream.py` from missing the
  short-lookback cancelled-stop records.
- **Oracle Always Free** — genuinely free VPS but capacity-constrained and
  idle-reclaimed; less reliable than your own machine for "anytime."

Risk calibration for all of these: the API key is read-only with withdrawal
disabled, so the worst case is trade-data exposure, not fund loss. Don't
over-engineer the auth. This choice touches zero application code; defer it until
the app works locally.
