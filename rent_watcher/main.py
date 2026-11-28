"""Entry point: python -m rent_watcher.main"""
from __future__ import annotations

import json
import os
from pathlib import Path

from . import config
from .ikman import IkmanClient, area_ok, basic_filters_ok, final_filters_ok
from .notify import append_to_sheet, format_telegram, send_telegram

STATE_FILE = Path(os.environ.get("STATE_FILE", "state/seen.json"))
MAX_SEEN = 5000  # keep the state file small


def load_seen() -> list[str] | None:
    if not STATE_FILE.exists():
        return None
    return json.loads(STATE_FILE.read_text())


def save_seen(seen: list[str]) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    STATE_FILE.write_text(json.dumps(seen[-MAX_SEEN:], indent=0))


def run() -> None:
    seen_list = load_seen()
    first_run = seen_list is None
    seen = set(seen_list or [])

    client = IkmanClient()
    results = client.search(pages=config.FIRST_RUN_PAGES if first_run else 1)
    print(f"[info] fetched {len(results)} listings from search pages")
    if not results:
        # Probably blocked or the site changed - don't touch state, or the next
        # successful run would treat every listing as new and flood you.
        raise SystemExit("[error] no listings fetched - check the warnings above")

    new = [l for l in results if l.id not in seen]
    # Cheap filters first, then open each remaining ad for description/phone/parking
    candidates = [l for l in new if basic_filters_ok(l)]
    matches = []
    for l in candidates:
        l = client.enrich(l)
        if not area_ok(l):
            continue
        if not final_filters_ok(l):
            print(f"[skip] {l.title} - {l.reject_reason}")
            continue
        matches.append(l)

    # Mark everything we looked at as seen, so non-matches aren't re-checked
    seen_list = (seen_list or []) + [l.id for l in new]
    print(f"[info] {len(new)} new, {len(matches)} match your filters")

    append_to_sheet(matches)
    if first_run:
        send_telegram(
            f"✅ Rent watcher is running.\nFound {len(matches)} current listings that match - "
            "they're in your Google Sheet. From now on you'll get a message for each new one."
        )
    else:
        # Parking-mentioned first, then cheapest
        for l in sorted(matches, key=lambda x: (not x.parking, x.price or 0)):
            send_telegram(format_telegram(l))

    save_seen(seen_list)


if __name__ == "__main__":
    run()
