"""Your search settings. Edit this file to change what you get alerted about."""

# Maximum monthly rent in LKR
MAX_PRICE = 70_000

# Minimum bedrooms (2 means 2, 3, 4... are all OK).
# Read from the ad description first (most owners write it there), then
# from ikman's "Beds" field.
MIN_BEDROOMS = 2

# If neither the description nor the Beds field says how many bedrooms,
# still alert you? (True = yes, marked "beds ?", so you can ask)
ALLOW_UNKNOWN_BEDROOMS = True

# Parking:
#   "flag"    -> alert on everything, but mark whether the ad mentions parking
#   "require" -> only alert if the ad text mentions parking / vehicle / garage
# Many owners forget to write "parking", so "flag" is safer: you won't miss good ones.
PARKING_MODE = "flag"

# ikman.lk location pages to check (slug as used in ikman URLs).
# Koswatte -> under Battaramulla, Mulleriyawa/Aggona -> near Angoda/Kotikawatta/Kaduwela.
IKMAN_LOCATIONS = [
    "malabe",
    "piliyandala",
    "kaduwela",
    "athurugiriya",
    "rajagiriya",
    "angoda",
    "nugegoda",
    "battaramulla",
    "kotikawatta",
]

# Ads are accepted if ikman's location is one of these...
ACCEPTED_LOCATION_NAMES = {
    "malabe", "piliyandala", "kaduwela", "athurugiriya",
    "rajagiriya", "angoda", "nugegoda",
}

# ...or if the title/description mentions one of these words.
# (This is how Koswatte / Aggona / Mulleriyawa ads get caught, since ikman
# files them under Battaramulla / Kotikawatta / Kaduwela.)
AREA_KEYWORDS = [
    "malabe", "piliyandala", "kaduwela", "athurugiriya", "rajagiriya",
    "koswatta", "koswatte", "angoda", "aggona", "mulleriyawa", "nugegoda",
]

# What to search on ikman. Annex ads live in "Room & Annex Rentals";
# "portion" = part of a house with its own entrance, which is usually what
# people mean by annex. Remove "portion" if you only want strict annexes.
IKMAN_SEARCHES = [
    {"label": "House", "category": "house-rentals", "item_types": None},
    {"label": "Annex", "category": "room-annex-rentals", "item_types": ["annex", "portion"]},
]

# Skip ads whose TITLE has any of these (the annex category is full of
# single rooms, boarding places and hostels)
EXCLUDE_TITLE_WORDS = [
    "room for", "rooms for", "room rent", "single room", "boarding", "hostel", "hostal",
    "ladies only", "girls", "boys", "students", "student", "bed space", "sharing",
]

PARKING_WORDS = [
    "parking", "vehicle", "car port", "carport", "garage", "car space",
    "vahana", "වාහන", "ගරාජ්",
]

# Ad says there is NO car parking (or bike only) -> always skipped
NO_PARKING_WORDS = [
    "no parking", "no vehicle", "no car park", "no car parking", "without parking",
    "parking not available", "parking unavailable", "no space for car",
    "no space for vehicle", "bike parking only", "bike only", "motorbike only",
    "motor bike only", "only bike", "only motorbike", "only for bike",
    "වාහන නැත", "වාහන නවතා තැබීමට ඉඩ නැත",
]

# Skip ads whose DESCRIPTION says any of these (title is checked separately above).
# Edit to suit you - e.g. remove "ladies only" etc. if they apply to you.
EXCLUDE_DESCRIPTION_WORDS = [
    "students only", "only for students", "only students",
    "ladies only", "girls only", "females only", "female only", "boys only",
    "short term only", "daily rent", "per day", "room only",
]

# Shown as tags in the Telegram alert and the Sheet
EXTRA_FLAGS = {
    "Separate entrance": ["separate entrance", "private entrance", "own entrance", "separate gate"],
    "Separate meters": ["separate meter", "separate electricity", "separate water",
                        "separate ceb", "own meter", "individual meter"],
    "Furnished": ["furnished"],
    "A/C": [" a/c", " ac ", "air condition", "air-condition"],
    "Hot water": ["hot water", "geyser", "water heater"],
    "Gated / walled": ["parapet wall", "gated", "boundary wall"],
    "Newly built": ["newly built", "brand new", "new house", "newly constructed"],
}

# Be polite to the site: seconds between requests
REQUEST_DELAY_SECONDS = 2.5

# How many result pages per search on the very first run (later runs check page 1 only)
FIRST_RUN_PAGES = 2

# Per-run limits so a run always finishes well inside GitHub's job timeout.
# Ads not opened in time are kept as "pending" and handled in the next run.
RUN_TIME_BUDGET_SECONDS = 6 * 60
MAX_DETAILS_PER_RUN = 100
