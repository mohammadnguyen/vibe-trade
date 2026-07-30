# Schema and position state machine

> Reconstructed from the design conversation. The schema is a starting point for
> `build.py`; adjust field names to whatever `docs/sample_response.json` actually
> returns. All monetary/quantity columns hold **strings that are read as Decimal**
> — SQLite has no Decimal type, so store the exact string and wrap in
> `decimal.Decimal` on read. Never store these as REAL/float.

## Tables

### `executions` — the immutable fact layer

One row per exchange fill. Loaded from `raw/` by `build.py`; never edited by hand.

```sql
CREATE TABLE executions (
    account_uid   TEXT NOT NULL,
    category      TEXT NOT NULL,      -- 'linear' in v1
    exec_id       TEXT NOT NULL,      -- Bybit execId
    -- Composite PK: execId is NOT guaranteed unique across categories.
    PRIMARY KEY (account_uid, category, exec_id),

    symbol        TEXT NOT NULL,
    side          TEXT NOT NULL,      -- 'Buy' | 'Sell'
    position_idx  INTEGER NOT NULL,   -- 0 one-way; 1/2 hedge (see rejection rule)
    exec_price    TEXT NOT NULL,      -- Decimal-as-string
    exec_qty      TEXT NOT NULL,      -- Decimal-as-string
    exec_fee      TEXT NOT NULL,      -- Decimal-as-string
    exec_type     TEXT NOT NULL,      -- 'Trade' | 'Funding' | 'AdlTrade' | ...
    exec_time_ms  INTEGER NOT NULL,   -- exchange ms timestamp
    seq           INTEGER,            -- exchange sequence, tie-breaker only
    order_id      TEXT,
    order_link_id TEXT,
    closed_size   TEXT,               -- Decimal-as-string, when provided
    raw_ref       TEXT NOT NULL       -- path of the raw/ file this row came from
);
```

Ordering rule: sort by `exec_time_ms`, then `seq`, then `exec_id` as a final
tie-breaker. When two fills share a timestamp and `seq` cannot separate them,
mark the affected episode `ambiguous_execution_order` rather than pretend the
order is known.

### `episodes` — derived position lifecycles

```sql
CREATE TABLE episodes (
    episode_id     TEXT PRIMARY KEY,  -- any stable id; identity is the exec_id set, not this
    account_uid    TEXT NOT NULL,
    symbol         TEXT NOT NULL,
    position_idx   INTEGER NOT NULL,
    direction      TEXT NOT NULL,     -- 'long' | 'short'
    opened_at_ms   INTEGER NOT NULL,
    closed_at_ms   INTEGER,           -- NULL while open
    qty_opened     TEXT NOT NULL,
    avg_entry      TEXT NOT NULL,
    avg_exit       TEXT,
    realized_pnl   TEXT,              -- from lots; excludes funding in v1
    fees_total     TEXT NOT NULL,
    funding_pnl    TEXT,              -- NULLABLE — not allocated to episodes in v1
    status         TEXT NOT NULL,     -- 'open' | 'closed' | 'unsupported'
    unsupported_reason TEXT,          -- e.g. 'hedge_mode'
    flags          TEXT               -- JSON: ambiguous_execution_order, dust_residual, ...
);

CREATE TABLE episode_executions (   -- the exec_id set that defines the episode
    episode_id TEXT NOT NULL,
    account_uid TEXT NOT NULL,
    category   TEXT NOT NULL,
    exec_id    TEXT NOT NULL,
    PRIMARY KEY (episode_id, account_uid, category, exec_id)
);
```

### `lots` — FIFO lots for realized-PnL attribution

```sql
CREATE TABLE lots (
    lot_id       INTEGER PRIMARY KEY AUTOINCREMENT,
    episode_id   TEXT NOT NULL,
    open_exec_id TEXT NOT NULL,
    close_exec_id TEXT,
    qty          TEXT NOT NULL,
    entry_price  TEXT NOT NULL,
    exit_price   TEXT,
    realized_pnl TEXT
);
```

Convention (frozen — do not re-litigate): episode-level average entry uses the
exchange's average, lot-level realized PnL uses **FIFO**.

### `equity_snapshots` — one per day, event-driven

```sql
CREATE TABLE equity_snapshots (
    account_uid TEXT NOT NULL,
    as_of_ms    INTEGER NOT NULL,
    equity      TEXT NOT NULL,       -- Decimal-as-string, reconstructed from wallet flows
    PRIMARY KEY (account_uid, as_of_ms)
);
```

Position size is normalized against **equity at the time**, not nominal notional —
otherwise a growing account disguises normal sizing as "emotional add-ons."

### Deferred (documented, not created in v1)

`trade_intentions` (immutable, holds `anchor_exec_ids`) and
`episode_intention_links` (derived, matched by exec_id intersection). See
`docs/deferred.md` for the full reversed-link design. The point they encode: a
**derived** table (episodes) must never hold the foreign key of an **immutable**
one (intentions); reverse it so re-running `build.py` can never orphan a
hand-entered note.

## Position state machine

Consume executions per `(account_uid, symbol, position_idx)` in fill order.
Signed quantity: Buy `+qty`, Sell `-qty`. Track running Decimal `position`.

- `position` goes **0 → non-zero**: open a new episode (direction from the sign).
- Same-sign fill while open: **add**. If it takes the position to a new extreme,
  emit both `add_to_position` and `new_position_high`. (A re-fill after a partial
  close that grows the position again is still an add — Buy10 / Sell5 / Buy3 is an
  add, not a "backfill." Do not special-case it away.)
- Opposite-sign fill smaller than `position`: **reduce** (close FIFO lots).
- Opposite-sign fill that **crosses zero**: split it — close the remaining
  position (episode closes), then open a new episode in the new direction with the
  leftover quantity. Never fold a reversal into one episode.
- `position` reaches **|position| ≤ dust epsilon** (Decimal): close the episode,
  record any residual on the episode's `flags`. **Never round dust to zero
  silently** — a stuck residual can mean a missed execution, which is the thing
  most worth catching.
- **Hedge mode**: if both `position_idx` 1 and 2 are non-zero for a symbol at the
  same time, **refuse** to emit episodes for that span; mark `unsupported` with
  `hedge_mode`. Do not emit something that looks like a real episode.

Idempotency: the same raw input must reconstruct byte-identical episodes and lots
every run. This is the one failure mode that silently destroys value, so it is a
CI test.

## Test cases (write these as pytest before implementing)

Aim for ~19; the essential ones:

1. **Idempotent reconstruction** — run `build.py` twice, output identical. *(in CI)*
2. Single open + full close → one episode, correct realized PnL.
3. Add to position → `add_to_position` + `new_position_high`, avg entry correct.
4. Partial scale-out → FIFO lots closed in order.
5. Re-add after partial close (Buy10/Sell5/Buy3) is an add, **not** a backfill.
6. **Reversal** (Buy10 then Sell15) → close 10 long + open 5 short, two episodes.
7. Multiple reversals in a row each split correctly.
8. **Dust residual** below epsilon closes the episode and is flagged, not zeroed.
9. A residual *above* epsilon keeps the episode open (surfaces a missed fill).
10. **Hedge mode** (positionIdx 1 & 2 both non-zero) → `unsupported`, no episode.
11. Backfilling an earlier execution grows the episode; its exec_id set still
    contains the original anchors (no orphaning). *(guards the intention link)*
12. A fix that splits one episode into two leaves intention links `unresolved`,
    never deleted. *(deferred-table behavior, but assert the exec_id-set semantics)*
13. Composite PK: same `execId` under two categories are distinct rows.
14. Ambiguous order (equal timestamp, no usable seq) → `ambiguous_execution_order`.
15. Fees accumulate at episode level from the constituent fills.
16. Funding executions do **not** enter episode realized PnL; `funding_pnl` stays
    NULL in v1.
17. **Closed-PnL reconciliation**: reconstructed realized PnL matches Bybit's
    closed-pnl per symbol within tolerance.
18. Equity-normalized position size uses equity-at-the-time, not nominal notional.
19. Empty / no-trade window reconstructs cleanly (no spurious episodes).
