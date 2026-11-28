"""Telegram alerts and Google Sheets logging."""
from __future__ import annotations

import html
import json
import os
from datetime import datetime, timedelta, timezone

import requests

from .ikman import Listing

SL_TZ = timezone(timedelta(hours=5, minutes=30))
SHEET_HEADERS = [
    "Found at", "Posted", "Site", "Type", "Location", "Title", "Price (LKR)",
    "Beds", "Baths", "Parking", "Extras", "Contact", "Phone", "Link", "Status", "Notes",
]


def now_sl() -> str:
    return datetime.now(SL_TZ).strftime("%Y-%m-%d %H:%M")


def parking_label(p: bool | None) -> str:
    return {True: "Mentioned", False: "No / bike only"}.get(p, "Not mentioned")


def beds_label(l: Listing) -> str:
    if l.bedrooms is None:
        return "?"
    if l.beds_from_text and l.beds_field and l.beds_from_text != l.beds_field:
        return f"{l.bedrooms} (field says {l.beds_field})"
    return str(l.bedrooms)


# ---------------- Telegram ----------------

def format_telegram(l: Listing) -> str:
    e = html.escape
    lines = [
        f"🏠 <b>{e(l.kind)} · {e(l.location)}</b>",
        f"<b>{e(l.title)}</b>",
        f"💰 {e(l.price_text)}   🛏 {e(beds_label(l))}   🛁 {l.bathrooms or '?'}",
        f"🚗 Parking: {'✅ mentioned' if l.parking else '❓ not mentioned - ask'}",
    ]
    if l.extras:
        lines.append("✨ " + " · ".join(e(x) for x in l.extras))
    if l.phones:
        lines.append(f"📞 {e(l.contact_name)} " + ", ".join(e(p) for p in l.phones))
    lines.append(f'🔗 <a href="{e(l.url)}">Open on {e(l.site)}</a>')
    return "\n".join(lines)


def send_telegram(text: str) -> None:
    token = os.environ.get("TELEGRAM_BOT_TOKEN")
    chat_id = os.environ.get("TELEGRAM_CHAT_ID")
    if not token or not chat_id:
        print("[info] Telegram not configured; message:\n" + text)
        return
    r = requests.post(
        f"https://api.telegram.org/bot{token}/sendMessage",
        json={"chat_id": chat_id, "text": text, "parse_mode": "HTML",
              "disable_web_page_preview": False},
        timeout=20,
    )
    if not r.ok:
        print(f"[warn] Telegram error {r.status_code}: {r.text[:200]}")


# ---------------- Google Sheets ----------------

def _sheet():
    raw = os.environ.get("GOOGLE_SERVICE_ACCOUNT_JSON")
    sheet_id = os.environ.get("GOOGLE_SHEET_ID")
    if not raw or not sheet_id:
        return None
    import gspread  # imported lazily so tests don't need credentials
    gc = gspread.service_account_from_dict(json.loads(raw))
    ws = gc.open_by_key(sheet_id).sheet1
    if ws.row_values(1) != SHEET_HEADERS:
        ws.update(range_name="A1", values=[SHEET_HEADERS])
        ws.freeze(rows=1)
    return ws


def listing_row(l: Listing, found_at: str) -> list:
    return [
        found_at, l.posted[:16].replace("T", " "), l.site, l.kind, l.location, l.title,
        l.price or "", beds_label(l), l.bathrooms or "", parking_label(l.parking),
        ", ".join(l.extras), l.contact_name, ", ".join(l.phones), l.url, "New", "",
    ]


def append_to_sheet(listings: list[Listing]) -> None:
    if not listings:
        return
    try:
        ws = _sheet()
    except Exception as e:
        print(f"[warn] Google Sheets error: {e}")
        return
    if ws is None:
        print(f"[info] Google Sheet not configured; would add {len(listings)} rows")
        return
    found_at = now_sl()
    ws.append_rows([listing_row(l, found_at) for l in listings],
                   value_input_option="USER_ENTERED")
