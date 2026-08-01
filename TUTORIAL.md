# Getting started — a full walkthrough

This is the step-by-step guide to go from nothing to "my trade history is landing
on my computer." No prior backend experience assumed. Budget ~30 minutes.

You only do Steps 1–4 once. After that, the daily routine is a single command
(Step 6).

---

## What you're building (30-second picture)

```
Bybit  ──►  probe.py   one test call, proves your key works
Bybit  ──►  dump.py    downloads all your executions → raw/ (files on your disk)
                         │
                         ▼   (built later, with Claude Code)
                       build.py → database → web app you open on phone/computer
```

Right now we set up the first two. Everything after that is built on top of the
data these land, so getting data on disk is the only thing with a deadline —
Bybit only keeps ~2 years of history and drops some records (cancelled stop
orders) after ~24 hours.

---

## Step 1 — Install the basics

You need three things: **Python**, **Git**, and a **terminal**. Check what you
already have — open a terminal (macOS: *Terminal* app; Windows: *PowerShell*) and
run:

```bash
python --version      # or: python3 --version   (Windows: py --version)
git --version
```

If both print a version, skip to Step 2. Otherwise:

**Python 3.11 or newer**
- **Windows** — download from [python.org](https://www.python.org/downloads/). In
  the installer, **tick "Add python.exe to PATH"** before clicking Install.
- **macOS** — `brew install python` (if you have Homebrew), or the python.org
  installer.

**Git**
- **Windows** — [git-scm.com](https://git-scm.com/download/win), default options.
- **macOS** — `brew install git`, or just run `git --version` and macOS offers to
  install it.

**(Optional but recommended) Claude Code** — this is what you'll use to build the
rest of the pipeline (`build.py`, the web app). You can install it later; it isn't
needed for Steps 5–6.

---

## Step 2 — Get the code onto your computer

```bash
git clone https://github.com/mohammadnguyen/vibe-trade.git
cd vibe-trade
git checkout claude/shared-conversation-7oife9
```

That third line switches to the branch that has all the code and specs. (The
`main` branch is still empty — later you can make this branch your `main`, but
don't worry about that now.)

Confirm you see the files:

```bash
ls        # Windows PowerShell: dir
# you should see: probe.py  dump.py  CLAUDE.md  docs/  requirements.txt ...
```

---

## Step 3 — Create your Bybit API key (the important one)

This is the step to slow down on. The goal is a key that can **read** your trade
history and **nothing else** — it must not be able to move money.

1. Log in to Bybit → hover your profile icon (top right) → **API**.
2. Click **Create New Key** → choose **System-generated API Keys**.
3. **API key permissions — set these exactly:**
   - **Read-Only** (not Read-Write).
   - Under permissions, enable read access to **Unified Trading → Positions,
     Orders** (and **Wallet**, used later for the equity curve).
   - **Leave "Withdraw" OFF.** A read-only key with no withdrawal permission means
     the worst case — if the key ever leaks — is that someone can *see* your trade
     history. They cannot touch your funds.
4. **IP restriction:** choose **"Only IPs with permission can access the API"** and
   add your computer's current IP address (search "what is my IP" to find it).
   - Why: Bybit expires un-restricted keys after ~90 days, and binding the IP is
     just good hygiene.
   - Caveat: home internet IPs can change. If the scripts suddenly get an "IP"
     error weeks later, come back here and update the whitelisted IP.
5. Click through the confirmation. **Copy the API Key and API Secret immediately** —
   the secret is shown **only once**. Paste them somewhere safe for the next step.

> Bybit occasionally changes the exact wording/layout of these screens. The
> principle is what matters: **read-only, no withdrawal, IP-bound.**

---

## Step 4 — Configure the project

Do these from inside the `vibe-trade` folder.

**4a. Create an isolated Python environment** (keeps this project's packages
separate from the rest of your system):

```bash
# macOS / Linux
python3 -m venv .venv
source .venv/bin/activate

# Windows (PowerShell)
py -m venv .venv
.venv\Scripts\Activate.ps1
```

You'll know it worked when your prompt shows `(.venv)` at the front. You need to
run that `activate` line again each time you open a new terminal for this project.

**4b. Install the dependencies:**

```bash
pip install -r requirements.txt
```

**4c. Create your config file** and paste in your key:

```bash
# macOS / Linux
cp .env.example .env

# Windows (PowerShell)
copy .env.example .env
```

Open `.env` in any text editor and fill it in:

```
BYBIT_API_KEY=paste_your_key_here
BYBIT_API_SECRET=paste_your_secret_here
BYBIT_BASE_URL=https://api.bybit.com
BYBIT_ACCOUNT_UID=default
```

`.env` is git-ignored, so your keys never get committed. `BYBIT_ACCOUNT_UID` can
be any label (it just names the folder your data lands in) — leave it `default`
if unsure.

---

## Step 5 — Run the probe (your first real call)

This makes **one** signed request and saves the response. It's how you confirm the
signing and your key work before downloading anything.

```bash
python probe.py       # Windows: py probe.py
```

**Success looks like:**

```
retCode=0 retMsg='OK' count=3
full response written to docs/sample_response.json
```

- `retCode=0` means everything worked. **That's the goal.**
- `count` is just how many recent fills came back. **`count=0` is still a success**
  — it only means you had no trades in the default lookback; the signing worked,
  which is all the probe is testing.

Open `docs/sample_response.json` and glance at it — that's your real data shape,
and the rest of the project reads field names from it instead of guessing.

**If it didn't print `retCode=0`,** jump to [Troubleshooting](#troubleshooting)
below — the number it printed tells you exactly what's wrong.

---

## Step 6 — Download your history

Now the real backfill. This walks backward ~2 years in 7-day windows, pages
through each, and writes every response to `raw/` as a separate file.

```bash
python dump.py        # Windows: py dump.py
```

You'll see progress like:

```
backfilling executions for uid=default; 0 window(s) already complete
  2024-08-05: 1 page(s), 12 row(s)
  2024-08-12: 1 page(s), 0 row(s)
  ...
done. 0 window(s) skipped (already complete).
```

- It's polite to Bybit (pauses between calls), so a full 2-year backfill takes a
  couple of minutes.
- **It's resumable.** If your Wi-Fi drops or you close the laptop, just run
  `python dump.py` again — it reads the manifest, skips windows it already
  finished, and picks up where it stopped. Re-running when it's already done is
  safe and cheap (it skips everything).

**Verify the data landed:**

```bash
ls raw/bybit/default/execution/linear/         # dated folders + _manifest.jsonl
```

Each dated folder holds `req_0000.json`, `req_0001.json`, … (one per page), and
`_manifest.jsonl` records which windows are complete. **Never edit these files by
hand** — they're your source of truth (see `CLAUDE.md`).

---

## Step 7 — Make it a daily habit

For now, the rule is simple: **run `python dump.py` at least once a day.** That's
what guarantees no records slip past the retention window. (A note in the terminal
or a phone reminder is enough at this stage; automating it with a scheduler comes
later.)

That's the entire operational routine until the next pieces are built:

```bash
cd vibe-trade
source .venv/bin/activate      # Windows: .venv\Scripts\Activate.ps1
python dump.py
```

---

## Step 8 — What's next (the roadmap)

You now have a reliable, growing archive of your trades. The build order from here
(don't skip ahead — each stage checks the one before it):

1. **`dump.py` for the other endpoints** — same pattern applied to order history,
   transaction log, and closed-pnl.
2. **`build.py`** — turns raw fills into whole positions (episodes) in a database.
   This is the hard, interesting part (the "state machine" in
   `docs/schema-and-state-machine.md`).
3. **Reconciliation** — prove the reconstructed numbers match Bybit's before
   trusting any chart. This is a hard gate.
4. **Trade-detail page** — the first screen, and the debugging surface for step 2.
5. **The rest of the web app** — dashboard, calendar, journal.

This is where **Claude Code** does the heavy lifting. The pattern that works: open
Claude Code in the `vibe-trade` folder and give it one focused task at a time. For
the next step, a prompt like:

> Read `CLAUDE.md` and `docs/schema-and-state-machine.md`. Write the 19 test cases
> in `docs/schema-and-state-machine.md` as a `pytest` file first — don't implement
> `build.py` yet. I'll review the tests before you build against them.

Building tests first, then code to pass them, is exactly the kind of well-specified
work Claude Code is best at — and it's how you keep the position math trustworthy.

---

## Troubleshooting

The number after `retCode=` tells you what's wrong. Common ones:

| retCode | Meaning | Fix |
|--------|---------|-----|
| `10003` | API key invalid | Re-check `BYBIT_API_KEY` in `.env` — no stray spaces, no quotes. |
| `10004` | Signature error | Usually a wrong `BYBIT_API_SECRET`. Re-paste it. If you can't find it, the secret is only shown once — just create a new key. |
| `10005` | Permission denied | Your key lacks read permission for this endpoint. Edit the key on Bybit and enable Unified Trading read (Positions/Orders). |
| `10010` | IP not allowed | Your current IP isn't on the key's whitelist (or it changed). Update the whitelisted IP on Bybit, or temporarily allow all IPs to test. |
| `10002` | Timestamp / recv_window expired | Your computer's clock is off. Enable automatic date & time sync in your OS settings and retry. |
| `33004` | API key expired | Keys expire (especially un-IP-bound ones). Create a fresh key. |
| `10006` / `10018` | Rate limited | You're calling too fast. `dump.py` already sleeps between calls; just wait a minute and re-run. |

> `retCode` numbers can change — the authoritative list is Bybit's V5 error-codes
> page. Search "Bybit V5 error codes."

**Other issues**

- **`ModuleNotFoundError: No module named 'requests'`** — your virtual environment
  isn't active (no `(.venv)` in the prompt) or deps aren't installed. Run the Step
  4a `activate` line, then `pip install -r requirements.txt`.
- **`Missing BYBIT_API_KEY / BYBIT_API_SECRET`** — you haven't created `.env`, or
  it's empty. Redo Step 4c.
- **`command not found: python`** — try `python3` (macOS) or `py` (Windows).
- **Values to confirm against the live docs** before a serious run (they've changed
  before): the 7-day query-window limit and 2-year retention in `dump.py`
  (`WINDOW_MS`, `LOOKBACK_DAYS`), and the signing rules. Sources are linked at the
  top of `probe.py` and `dump.py`.

---

## Safety recap

- Key is **read-only**, **withdrawal disabled**, **IP-bound**. Worst case is data
  exposure, never fund loss.
- `.env` (keys) and `raw/` (your trade data) are git-ignored — they stay on your
  machine and never get pushed.
- These scripts only ever **read** from Bybit. Nothing here can place or cancel a
  trade.
