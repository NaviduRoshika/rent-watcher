"""Scraper for ikman.lk rental listings.

ikman embeds all page data as JSON in `window.initialData = {...}` inside a
<script> tag, so we read that instead of parsing HTML.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field

import requests

from . import config

BASE = "https://ikman.lk"
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
        "(KHTML, like Gecko) Chrome/131.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}
_INITIAL_DATA_RE = re.compile(r"window\.initialData\s*=\s*(\{.*?\})\s*</script>", re.DOTALL)


@dataclass
class Listing:
    id: str
    site: str
    kind: str  # House / Annex
    title: str
    url: str
    price: int | None
    price_text: str
    bedrooms: int | None
    bathrooms: int | None
    location: str
    description: str = ""
    posted: str = ""
    phones: list[str] = field(default_factory=list)
    contact_name: str = ""
    parking: bool | None = None  # True = mentioned, False = says no / bike only, None = not mentioned
    beds_field: int | None = None  # what the seller put in ikman's "Beds" field
    beds_from_text: int | None = None  # what we read from the title/description
    extras: list[str] = field(default_factory=list)
    reject_reason: str = ""
    image: str = ""


# ---------- parsing helpers (pure functions, unit tested) ----------

def decode_page(raw: bytes) -> str:
    """ikman sends 'text/html' with no charset, so requests guesses Latin-1 and
    mangles Sinhala. The pages are UTF-8 - decode them as such."""
    return raw.decode("utf-8", errors="replace")


def extract_initial_data(html: str) -> dict:
    m = _INITIAL_DATA_RE.search(html)
    if not m:
        raise ValueError("window.initialData not found - ikman page layout may have changed")
    return json.loads(m.group(1))


def parse_price(text: str) -> int | None:
    digits = re.sub(r"[^\d]", "", (text or "").split("/")[0])
    return int(digits) if digits else None


def parse_details(details: str) -> tuple[int | None, int | None]:
    beds = re.search(r"Beds?:\s*(\d+)", details or "")
    baths = re.search(r"Baths?:\s*(\d+)", details or "")
    return (int(beds.group(1)) if beds else None, int(baths.group(1)) if baths else None)


def parse_serp(data: dict, kind: str) -> list[Listing]:
    ads = (((data.get("serp") or {}).get("ads") or {}).get("data") or {}).get("ads") or []
    out = []
    for a in ads:
        if a.get("adType") not in (None, "for_rent"):
            continue  # skip "wanted to rent" ads
        beds, baths = parse_details(a.get("details", ""))
        title = a.get("title", "").strip()
        out.append(Listing(
            id=f"ikman:{a['id']}",
            site="ikman.lk",
            kind=kind,
            title=title,
            url=f"{BASE}/en/ad/{a['slug']}",
            price=parse_price(a.get("price", "")),
            price_text=a.get("price", ""),
            bedrooms=beds,
            bathrooms=baths,
            location=a.get("location", ""),
            beds_field=beds,
            image=a.get("imgUrl", ""),
        ))
    return out


def enrich_from_detail(listing: Listing, data: dict) -> Listing:
    ad = ((data.get("adDetail") or {}).get("data") or {}).get("ad") or {}
    listing.description = ad.get("description", "") or ""
    listing.posted = ad.get("adDate", "") or ""
    card = ad.get("contactCard") or {}
    listing.contact_name = (card.get("name") or "").strip("() ")
    listing.phones = [p.get("number") for p in card.get("phoneNumbers") or [] if p.get("number")]
    if (ad.get("location") or {}).get("name"):
        listing.location = ad["location"]["name"]
    for prop in ad.get("properties") or []:
        if prop.get("key") == "bedrooms" and listing.beds_field is None:
            listing.beds_field = parse_price(prop.get("value", ""))
    analyse_text(listing)
    return listing


def analyse_text(listing: Listing) -> Listing:
    """Read bedrooms, parking, deal-breakers and extras from title + description."""
    text = f"{listing.title}\n{listing.description}"
    listing.beds_from_text = bedrooms_from_text(text)
    # The description is usually more accurate than the dropdown; fall back to the field
    listing.bedrooms = listing.beds_from_text or listing.beds_field
    listing.parking = parking_status(text)
    listing.extras = find_extras(text)
    low = text.lower()
    bad = next((w for w in config.EXCLUDE_DESCRIPTION_WORDS if w in low), None)
    if bad:
        listing.reject_reason = f'says "{bad}"'
    return listing


# ---------- reading the free text ----------

_NUM_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6,
              "single": 1, "double": 2}
_NUM = r"(\d{1,2}|one|two|three|four|five|six|single|double)"
# "room" must not be glued to a word before it (bathroom, storeroom, livingroom...)
_ROOM = r"(?:bed\s*-?\s*rooms?|(?<![a-z])rooms?|br\b|bhk\b|beds?\b|b/r\b)"
_BED_PATTERNS = [
    re.compile(_NUM + r"\s*(?:x\s*)?(?:nos?\.?\s*(?:of\s*)?)?(?:large\s+|spacious\s+|big\s+|a/?c\s+)?" + _ROOM),
    re.compile(r"(?:bed\s*rooms?|(?<![a-z])rooms?|beds?)\s*[:=\-]?\s*" + _NUM + r"(?![\d,])"),
    re.compile(r"කාමර\s*(\d{1,2})"),
    re.compile(r"(\d{1,2})\s*(?:ක්\s*)?(?:නිදන\s*)?කාමර"),
]
# Rooms that aren't bedrooms, e.g. "1 servant room", "2 bathrooms" (handled by lookbehind)
_NOT_BEDROOM = re.compile(r"(servant|store|maid|prayer|pooja|wash|living|dining|tv|study)\s*rooms?$")


def _to_int(tok: str) -> int | None:
    tok = tok.lower()
    if tok.isdigit():
        return int(tok)
    return _NUM_WORDS.get(tok)


def bedrooms_from_text(text: str) -> int | None:
    """Best guess of bedroom count from free text, or None if not mentioned.

    Takes the largest count mentioned (e.g. "2 bedroom house... master bedroom"
    -> 2; "upstairs 3 rooms" -> 3). Ignores servant/store/bath rooms and
    numbers over 10 (those are usually addresses or prices).
    """
    low = text.lower()
    found = []
    for pat in _BED_PATTERNS:
        for m in pat.finditer(low):
            if _NOT_BEDROOM.search(low[max(0, m.start() - 15):m.end()]):
                continue
            n = _to_int(m.group(1))
            if n and 1 <= n <= 10:
                found.append(n)
    return max(found) if found else None


def parking_status(text: str) -> bool | None:
    """True = parking mentioned, False = explicitly no / bike only, None = not mentioned."""
    low = text.lower()
    if any(w in low for w in config.NO_PARKING_WORDS):
        return False
    return True if any(w in low for w in config.PARKING_WORDS) else None


# Kept for backwards compatibility with older code/tests
def mentions_parking(text: str) -> bool | None:
    return parking_status(text)


def find_extras(text: str) -> list[str]:
    low = text.lower()
    return [label for label, words in config.EXTRA_FLAGS.items() if any(w in low for w in words)]


def final_filters_ok(listing: Listing) -> bool:
    """Checks that need the description (run after opening the ad page)."""
    if listing.reject_reason:
        return False
    if listing.bedrooms is not None and listing.bedrooms < config.MIN_BEDROOMS:
        listing.reject_reason = f"{listing.bedrooms} bedroom(s)"
        return False
    if listing.bedrooms is None and not config.ALLOW_UNKNOWN_BEDROOMS:
        listing.reject_reason = "bedrooms not mentioned"
        return False
    if listing.parking is False:
        listing.reject_reason = "no car parking"
        return False
    if config.PARKING_MODE == "require" and not listing.parking:
        listing.reject_reason = "parking not mentioned"
        return False
    return True


def area_ok(listing: Listing) -> bool:
    if listing.location.lower() in config.ACCEPTED_LOCATION_NAMES:
        return True
    text = f"{listing.title} {listing.description} {listing.url}".lower()
    return any(k in text for k in config.AREA_KEYWORDS)


def basic_filters_ok(listing: Listing) -> bool:
    """Cheap checks on search-page data, before opening the ad.

    Bedrooms are NOT checked here: the field is often missing or wrong and the
    real number is in the description, which we only see after opening the ad.
    """
    if listing.price is None or listing.price > config.MAX_PRICE:
        return False
    title = listing.title.lower()
    if any(w in title for w in config.EXCLUDE_TITLE_WORDS):
        return False
    return True


# ---------- network ----------

def search_url(location: str, category: str, item_types: list[str] | None, page: int) -> str:
    # No bedroom filter on purpose - many sellers leave "Beds" empty or wrong and
    # only write it in the description. We check bedrooms ourselves later.
    url = f"{BASE}/en/ads/{location}/{category}?money.price.maximum={config.MAX_PRICE}"
    if item_types:
        url += "&enum.item_type=" + ",".join(item_types)
    if page > 1:
        url += f"&page={page}"
    return url


class IkmanClient:
    def __init__(self):
        self.s = requests.Session()
        self.s.headers.update(HEADERS)

    def _get_data(self, url: str) -> dict:
        time.sleep(config.REQUEST_DELAY_SECONDS)
        r = self.s.get(url, timeout=(10, 20))
        r.raise_for_status()
        return extract_initial_data(decode_page(r.content))

    def search(self, pages: int = 1, deadline: float | None = None) -> list[Listing]:
        found: dict[str, Listing] = {}
        failures_in_a_row = 0
        for search in config.IKMAN_SEARCHES:
            for loc in config.IKMAN_LOCATIONS:
                for page in range(1, pages + 1):
                    if deadline and time.monotonic() > deadline:
                        print("[warn] time budget reached during search")
                        return list(found.values())
                    url = search_url(loc, search["category"], search["item_types"], page)
                    try:
                        items = parse_serp(self._get_data(url), search["label"])
                        failures_in_a_row = 0
                        print(f"[ok] {search['label']:5} {loc:13} p{page}: {len(items)} ads")
                    except Exception as e:  # one bad page shouldn't kill the run
                        print(f"[warn] {url}: {e}")
                        failures_in_a_row += 1
                        if failures_in_a_row >= 4:
                            print("[error] 4 failures in a row - site is probably blocking "
                                  "this server; stopping")
                            return list(found.values())
                        break
                    for it in items:
                        found.setdefault(it.id, it)
                    if len(items) < 20:
                        break  # no more pages
        return list(found.values())

    def enrich(self, listing: Listing) -> Listing:
        try:
            return enrich_from_detail(listing, self._get_data(listing.url))
        except Exception as e:
            print(f"[warn] detail {listing.url}: {e}")
            return analyse_text(listing)
