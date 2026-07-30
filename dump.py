"""dump.py — full REST backfill of Bybit executions into raw/, resumable.

Only endpoint: /v5/execution/list, category=linear. Other endpoints (order
history, transaction-log, closed-pnl) follow the same pattern later.

This script does I/O only: it lands exchange responses on disk verbatim. No
parsing, no transformation, no database (see CLAUDE.md). Everything downstream
rebuilds from these files.

Two loops:
  - outer: roll a 7-day window from (now - LOOKBACK_DAYS) to now. 7 days is the
    API's per-query range limit; ~2 years is the retention limit. VERIFY current
    values in the docs before trusting them.
  - inner: page with `cursor` until nextPageCursor is empty.

Each page's raw response is written to its own file:
    raw/bybit/{uid}/execution/linear/{window_start_date}/req_{NNNN}.json

Each completed window appends one manifest line (JSONL). A window is only recorded
after all its pages land, so a crash mid-window re-fetches that window cleanly on
the next run. On resume, completed windows are skipped.

    python dump.py

Read it before running. Read-only endpoint; no retry storms, sleeps between calls.

Signing reference (verify current rules): https://bybit-exchange.github.io/docs/v5/guide
Endpoint reference: https://bybit-exchange.github.io/docs/v5/order/execution
"""
import hashlib
import hmac
import json
import os
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

# --- limits to verify against current Bybit docs before trusting -------------
WINDOW_MS = 7 * 24 * 60 * 60 * 1000        # per-query range limit (~7 days)
LOOKBACK_DAYS = 730                         # retention limit (~2 years)
PAGE_LIMIT = 100                            # max rows per page
# ----------------------------------------------------------------------------

RECV_WINDOW = "5000"
ENDPOINT = "/v5/execution/list"
CATEGORY = "linear"
SLEEP_BETWEEN_CALLS = 0.25                  # be polite to the rate limiter


def build_query(params: dict) -> str:
    """Deterministic query string; the exact same string is signed and sent."""
    return urlencode(sorted(params.items()))


def sign(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def signed_get(base_url: str, api_key: str, api_secret: str, params: dict) -> requests.Response:
    query = build_query(params)
    timestamp = str(int(time.time() * 1000))
    signature = sign(api_secret, timestamp + api_key + RECV_WINDOW + query)
    headers = {
        "X-BAPI-API-KEY": api_key,
        "X-BAPI-TIMESTAMP": timestamp,
        "X-BAPI-RECV-WINDOW": RECV_WINDOW,
        "X-BAPI-SIGN": signature,
    }
    url = f"{base_url}{ENDPOINT}?{query}"
    return requests.get(url, headers=headers, timeout=30)


def window_dir(uid: str, start_ms: int) -> str:
    date = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    return os.path.join("raw", "bybit", uid, "execution", CATEGORY, date)


def manifest_path(uid: str) -> str:
    return os.path.join("raw", "bybit", uid, "execution", CATEGORY, "_manifest.jsonl")


def completed_windows(uid: str) -> set:
    """(start_ms, end_ms) pairs already fully fetched, from the manifest."""
    path = manifest_path(uid)
    done = set()
    if not os.path.exists(path):
        return done
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            rec = json.loads(line)
            if rec.get("pagination_complete"):
                done.add((rec["window_start_ms"], rec["window_end_ms"]))
    return done


def append_manifest(uid: str, record: dict) -> None:
    path = manifest_path(uid)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "a", encoding="utf-8") as f:
        f.write(json.dumps(record) + "\n")


def fetch_window(base_url, api_key, api_secret, uid, start_ms, end_ms) -> None:
    """Page through one window, writing each raw page to its own file, then
    record the window in the manifest once every page has landed."""
    out_dir = window_dir(uid, start_ms)
    os.makedirs(out_dir, exist_ok=True)

    cursor = None
    page = 0
    total_rows = 0
    while True:
        params = {
            "category": CATEGORY,
            "startTime": start_ms,
            "endTime": end_ms,
            "limit": PAGE_LIMIT,
        }
        if cursor:
            params["cursor"] = cursor

        resp = signed_get(base_url, api_key, api_secret, params)
        body = json.loads(resp.text)
        if body.get("retCode") != 0:
            raise RuntimeError(f"retCode={body.get('retCode')} retMsg={body.get('retMsg')!r}")

        # Land the page verbatim.
        page_path = os.path.join(out_dir, f"req_{page:04d}.json")
        with open(page_path, "w", encoding="utf-8") as f:
            f.write(resp.text)

        result = body.get("result") or {}
        total_rows += len(result.get("list") or [])
        cursor = result.get("nextPageCursor") or None
        page += 1
        time.sleep(SLEEP_BETWEEN_CALLS)
        if not cursor:
            break

    append_manifest(uid, {
        "window_start_ms": start_ms,
        "window_end_ms": end_ms,
        "pages": page,
        "rows": total_rows,
        "pagination_complete": True,
        "fetched_at_ms": int(time.time() * 1000),
    })
    date = datetime.fromtimestamp(start_ms / 1000, tz=timezone.utc).strftime("%Y-%m-%d")
    print(f"  {date}: {page} page(s), {total_rows} row(s)")


def main() -> int:
    load_dotenv()
    api_key = os.getenv("BYBIT_API_KEY")
    api_secret = os.getenv("BYBIT_API_SECRET")
    base_url = os.getenv("BYBIT_BASE_URL", "https://api.bybit.com")
    uid = os.getenv("BYBIT_ACCOUNT_UID", "default")
    if not api_key or not api_secret:
        print("Missing BYBIT_API_KEY / BYBIT_API_SECRET (see .env.example)", file=sys.stderr)
        return 2

    now_ms = int(time.time() * 1000)
    start = now_ms - LOOKBACK_DAYS * 24 * 60 * 60 * 1000
    done = completed_windows(uid)
    print(f"backfilling executions for uid={uid}; {len(done)} window(s) already complete")

    skipped = 0
    while start < now_ms:
        end = min(start + WINDOW_MS, now_ms)
        if (start, end) in done:
            skipped += 1
        else:
            try:
                fetch_window(base_url, api_key, api_secret, uid, start, end)
            except Exception as exc:  # window not recorded → re-fetched next run
                print(f"  window {start}-{end} failed: {exc}", file=sys.stderr)
                return 1
        start = end

    print(f"done. {skipped} window(s) skipped (already complete).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
