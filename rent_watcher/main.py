"""Entry point: python -m rent_watcher.main

Each run:
  1. reads page 1 of every search (area x type)
  2. opens new ads to read the description, but stops before the time budget
     runs out; ads it didn't get to are saved as "pending" for the next run
  3. sends matches to Telegram + Google Sheet and saves state

First run ("backlog mode"): there are lots of existing ads, so they are worked
through over several runs and only logged to the Sheet. When the backlog is
done you get one summary message; after that, one message per new ad.
"""
from __future__ import annotations

import json
import os
import time
from dataclasses import asdict
from pathlib import Path

from . import config
from .ikman import IkmanClient, Listing, area_ok, basic_filters_ok, final_filters_ok
from .notify import append_to_sheet, format_telegram, send_telegram

STATE_FILE = Path(os.environ.get("STATE_FILE", "state/seen.json"))
MAX_SEEN = 8000  # keep the state file small


def load_state() -> dict | None:
    if not STATE_FILE.exists():
        return None
    data = json.loads(STATE_FILE.read_text())
    if isinstance(data, list):  # old format: just a list of ids
        data = {"seen": data}
    data.setdefault("seen", [])
    data.setdefault("pending", [])
    data.setdefault("backlog_mode", False)
    data.setdefault("backlog_matches", 0)
    return data


def save_state(state: dict) -> None:
    state["seen"] = state["seen"][-MAX_SEEN:]
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(state, ensure_ascii=False, indent=0))


def run() -> None:
    started = time.monotonic()
    deadline = started + config.RUN_TIME_BUDGET_SECONDS

    state = load_state()
    first_run = state is None
    if first_run:
        state = {"seen": [], "pending": [], "backlog_mode": True, "backlog_matches": 0}
        print("[info] first run - working through existing ads (backlog mode)")
    seen = set(state["seen"])

    client = IkmanClient()
    results = client.search(pages=config.FIRST_RUN_PAGES if first_run else 1, deadline=deadline)
    print(f"[info] fetched {len(results)} listings from search pages "
          f"in {time.monotonic() - started:.0f}s")
    if not results and not state["pending"]:
        # Probably blocked or the site changed - don't touch state, or the next
        # successful run would treat every listing as new and flood you.
        raise SystemExit("[error] no listings fetched - check the warnings above")

    pending = [Listing(**d) for d in state["pending"]]
    pending_ids = {l.id for l in pending}
    new = [l for l in results if l.id not in seen and l.id not in pending_ids]

    # Cheap filters on search data; rejected ones are done with
    queue = pending + [l for l in new if basic_filters_ok(l)]
    done_ids = [l.id for l in new if not basic_filters_ok(l)]

    # Open ads one by one until we hit the per-run limits
    matches, processed = [], 0
    for l in queue:
        if processed >= config.MAX_DETAILS_PER_RUN or time.monotonic() > deadline:
            break
        l = client.enrich(l)
        processed += 1
        done_ids.append(l.id)
        if not area_ok(l):
            continue
        if not final_filters_ok(l):
            print(f"[skip] {l.title} - {l.reject_reason}")
            continue
        matches.append(l)

    left_over = queue[processed:]
    state["pending"] = [asdict(l) for l in left_over]
    state["seen"] = state["seen"] + done_ids
    print(f"[info] {len(new)} new, opened {processed} ads, {len(matches)} match, "
          f"{len(left_over)} left for next run ({time.monotonic() - started:.0f}s)")

    append_to_sheet(matches)

    if state["backlog_mode"]:
        state["backlog_matches"] += len(matches)
        if not left_over:
            state["backlog_mode"] = False
            send_telegram(
                f"✅ Rent watcher is running.\nFound {state['backlog_matches']} current "
                "listings that match - they're in your Google Sheet. From now on you'll "
                "get a message for each new one."
            )
        elif first_run:
            send_telegram(
                "⏳ Rent watcher started. Going through the existing ads over the next "
                "few runs (they'll appear in your Google Sheet). I'll message you when done."
            )
    else:
        # Parking-mentioned first, then cheapest
        for l in sorted(matches, key=lambda x: (not x.parking, x.price or 0)):
            send_telegram(format_telegram(l))

    save_state(state)


if __name__ == "__main__":
    run()
