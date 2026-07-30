"""probe.py — one signed call to Bybit, to confirm auth and capture a real response.

Deliberately minimal. Its whole job is to prove the V5 HMAC signature works and to
land one real /v5/execution/list body on disk so downstream code can read actual
field names instead of guessing.

Read it before running. It only touches a read endpoint. No retry, no pagination,
no database.

    python probe.py

Writes the full response verbatim to docs/sample_response.json (gitignored — it
holds your real trade data). Prints retCode / retMsg / count to stdout.

Signing reference (verify current rules): https://bybit-exchange.github.io/docs/v5/guide
"""
import hashlib
import hmac
import json
import os
import sys
import time
from urllib.parse import urlencode

import requests
from dotenv import load_dotenv

RECV_WINDOW = "5000"
ENDPOINT = "/v5/execution/list"
SAMPLE_PATH = os.path.join("docs", "sample_response.json")


def build_query(params: dict) -> str:
    """Deterministic query string. The exact same string is signed and sent, so the
    server's signature check reconstructs identically. Sorting fixes the order."""
    return urlencode(sorted(params.items()))


def sign(secret: str, payload: str) -> str:
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def signed_get(base_url: str, api_key: str, api_secret: str, params: dict) -> requests.Response:
    query = build_query(params)
    timestamp = str(int(time.time() * 1000))
    # V5 GET signature: timestamp + apiKey + recvWindow + queryString
    signature = sign(api_secret, timestamp + api_key + RECV_WINDOW + query)
    headers = {
        "X-BAPI-API-KEY": api_key,
        "X-BAPI-TIMESTAMP": timestamp,
        "X-BAPI-RECV-WINDOW": RECV_WINDOW,
        "X-BAPI-SIGN": signature,
    }
    url = f"{base_url}{ENDPOINT}?{query}"
    return requests.get(url, headers=headers, timeout=30)


def main() -> int:
    load_dotenv()
    api_key = os.getenv("BYBIT_API_KEY")
    api_secret = os.getenv("BYBIT_API_SECRET")
    base_url = os.getenv("BYBIT_BASE_URL", "https://api.bybit.com")
    if not api_key or not api_secret:
        print("Missing BYBIT_API_KEY / BYBIT_API_SECRET (see .env.example)", file=sys.stderr)
        return 2

    params = {"category": "linear", "limit": 10}
    resp = signed_get(base_url, api_key, api_secret, params)

    # Store the body exactly as received — this file is the field-name ground truth.
    os.makedirs(os.path.dirname(SAMPLE_PATH), exist_ok=True)
    with open(SAMPLE_PATH, "w", encoding="utf-8") as f:
        f.write(resp.text)

    # Parse only to report; do not coerce numbers to float here.
    try:
        body = json.loads(resp.text)
    except json.JSONDecodeError:
        print(f"HTTP {resp.status_code}, non-JSON body written to {SAMPLE_PATH}", file=sys.stderr)
        return 1

    ret_code = body.get("retCode")
    ret_msg = body.get("retMsg")
    count = len(((body.get("result") or {}).get("list")) or [])
    print(f"retCode={ret_code} retMsg={ret_msg!r} count={count}")
    print(f"full response written to {SAMPLE_PATH}")
    return 0 if ret_code == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
