import json

from rent_watcher import ikman
from rent_watcher.notify import format_telegram, listing_row


def wrap(data):
    return ('<html><script type="text/javascript">\n      window.initialData = '
            + json.dumps(data) + '\n  </script></html>')


SERP = {"serp": {"ads": {"type": "Success", "data": {"ads": [
    {"id": "a1", "slug": "house-for-rent-in-arangala-malabe-for-rent-colombo",
     "title": "House For Rent In Arangala", "details": "Beds: 2 | Baths: 1",
     "price": "Rs 65,000 /month", "location": "Malabe", "adType": "for_rent"},
    {"id": "a2", "slug": "house-for-rent-hanwella", "title": "House For Rent – Hanwella",
     "details": "Beds: 2 | Baths: 1", "price": "Rs 35,000 /month", "location": "Hanwella",
     "adType": "for_rent"},
    {"id": "a3", "slug": "2-units-house-for-rent-mulleriyawa", "title": "2 Units House Mulleriyawa",
     "details": "Beds: 2 | Baths: 1", "price": "Rs 55,000 /month", "location": "Kotikawatta",
     "adType": "for_rent"},
    {"id": "a4", "slug": "pricey", "title": "Luxury house Malabe", "details": "Beds: 3 | Baths: 2",
     "price": "Rs 120,000 /month", "location": "Malabe", "adType": "for_rent"},
    {"id": "a5", "slug": "wanted", "title": "Wanted house", "details": "",
     "price": "Rs 50,000 /month", "location": "Malabe", "adType": "to_rent"},
    {"id": "a6", "slug": "one-bed", "title": "Annex Malabe", "details": "Beds: 1 | Baths: 1",
     "price": "Rs 30,000 /month", "location": "Malabe", "adType": "for_rent"},
]}}}}

DETAIL = {"adDetail": {"type": "Success", "data": {"ad": {
    "description": "TWO STORY HOUSE\nPARAPET WALL AND GATE\nVehicle parking for 1 car",
    "adDate": "2026-11-27T15:16:52+05:30",
    "location": {"name": "Malabe"},
    "contactCard": {"name": "(mr.ernest)", "phoneNumbers": [{"number": "0770000000"}]},
    "properties": [{"key": "bedrooms", "value": "2"}],
}}}}


def test_parse_and_filter():
    listings = ikman.parse_serp(ikman.extract_initial_data(wrap(SERP)), "House")
    ids = [l.id for l in listings]
    assert "ikman:a5" not in ids  # wanted-to-rent skipped
    by = {l.id: l for l in listings}
    assert by["ikman:a1"].price == 65000 and by["ikman:a1"].bedrooms == 2
    assert ikman.basic_filters_ok(by["ikman:a1"])
    assert not ikman.basic_filters_ok(by["ikman:a4"])  # over budget
    # 1 bed in the field is NOT rejected yet - the description might say more
    assert ikman.basic_filters_ok(by["ikman:a6"])
    assert ikman.area_ok(by["ikman:a1"])
    assert not ikman.area_ok(by["ikman:a2"])  # Hanwella
    assert ikman.area_ok(by["ikman:a3"])      # Mulleriyawa via keyword


def test_excludes_rooms_and_hostels():
    l = ikman.Listing(id="x", site="ikman.lk", kind="Annex", title="Room for Rent Kaduwela",
                      url="u", price=11000, price_text="", bedrooms=2, bathrooms=1, location="Kaduwela")
    assert not ikman.basic_filters_ok(l)
    l.title = "Annex for rent in Kaduwela with parking"
    assert ikman.basic_filters_ok(l)


def test_detail_enrich_and_format():
    l = ikman.parse_serp(SERP, "House")[0]
    l = ikman.enrich_from_detail(l, DETAIL)
    assert l.parking is True
    assert l.phones == ["0770000000"] and l.contact_name == "mr.ernest"
    msg = format_telegram(l)
    assert "Malabe" in msg and "0770000000" in msg and "✅" in msg
    row = listing_row(l, "2026-11-28 10:00")
    assert row[1] == "2026-11-27 15:16" and row[9] == "Mentioned"


def test_search_url():
    u = ikman.search_url("malabe", "room-annex-rentals", ["annex", "portion"], 2)
    assert u.startswith("https://ikman.lk/en/ads/malabe/room-annex-rentals?money.price.maximum=70000")
    assert "enum.item_type=annex,portion" in u and "page=2" in u and "sort=" not in u


import pytest

@pytest.mark.parametrize("text,expected", [
    ("TWOSTORY HOUSR\nUPSTAIRS =2ROOMS\n2BATHROOMS\nGROUND FLOOR =HALL/KITCHEN", 2),
    ("House for rent with 3 bedrooms, 2 bathrooms", 3),
    ("2BR upstairs house", 2),
    ("Two bed rooms with attached bathroom", 2),
    ("Bedrooms: 2\nBathrooms: 1", 2),
    ("02 bedrooms , hall, kitchen", 2),
    ("2 nos of rooms and 1 servant room", 2),
    ("1 room annex with attached bathroom", 1),
    ("kitchen, 2 bathrooms, living room", None),   # no bedroom count
    ("කාමර 2ක් සහිත නිවසක්", 2),
    ("නිදන කාමර 3", 3),
    ("No. 25/3 Kaduwela road, rent 55000", None),
])
def test_bedrooms_from_text(text, expected):
    assert ikman.bedrooms_from_text(text) == expected


@pytest.mark.parametrize("text,expected", [
    ("Vehicle parking available for 1 car", True),
    ("Parking for 2 vehicles", True),
    ("NO PARKING. Close to bus route", False),
    ("Bike parking only", False),
    ("Tiled, hot water, close to town", None),
])
def test_parking_status(text, expected):
    assert ikman.parking_status(text) == expected


def _l(title, desc, field_beds=None):
    l = ikman.Listing(id="x", site="ikman.lk", kind="House", title=title, url="u",
                      price=50000, price_text="Rs 50,000 /month", bedrooms=field_beds,
                      bathrooms=1, location="Malabe", beds_field=field_beds, description=desc)
    return ikman.analyse_text(l)


def test_description_overrides_field_and_final_filters():
    l = _l("House for rent Malabe", "Upstairs 2 bedrooms, separate entrance, parking", field_beds=1)
    assert l.bedrooms == 2 and ikman.final_filters_ok(l)
    assert "Separate entrance" in l.extras and l.parking is True

    l = _l("Annex Malabe", "1 room, attached bathroom, parking", field_beds=None)
    assert not ikman.final_filters_ok(l) and "bedroom" in l.reject_reason

    l = _l("House Kaduwela", "2 bedrooms. No parking, bike only")
    assert not ikman.final_filters_ok(l) and l.reject_reason == "no car parking"

    l = _l("House Nugegoda", "2 bedrooms, students only")
    assert not ikman.final_filters_ok(l)

    l = _l("House Malabe", "Close to SLIIT, newly built")  # beds unknown -> still alert
    assert l.bedrooms is None and ikman.final_filters_ok(l)


def test_sinhala_page_decoding():
    raw = wrap({"x": "කාමර 2ක් සහිත නිවසක්, වාහන නැවැත්වීමට ඉඩ"}).encode("utf-8")
    data = ikman.extract_initial_data(ikman.decode_page(raw))
    assert ikman.bedrooms_from_text(data["x"]) == 2
    assert ikman.parking_status(data["x"]) is True
