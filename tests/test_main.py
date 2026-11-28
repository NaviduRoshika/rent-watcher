import json

from rent_watcher import config, ikman, main, notify


def make_serp(n):
    return {"serp": {"ads": {"data": {"ads": [
        {"id": f"a{i}", "slug": f"house-{i}-malabe", "title": f"House {i} Malabe",
         "details": "Beds: 2 | Baths: 1", "price": "Rs 50,000 /month",
         "location": "Malabe", "adType": "for_rent"} for i in range(n)]}}}}


DETAIL = {"adDetail": {"data": {"ad": {"description": "2 bedrooms, vehicle parking",
                                       "location": {"name": "Malabe"}}}}}


def test_backlog_spreads_over_runs(tmp_path, monkeypatch):
    sent, rows = [], []
    monkeypatch.setattr(main, "STATE_FILE", tmp_path / "seen.json")
    monkeypatch.setattr(config, "REQUEST_DELAY_SECONDS", 0)
    monkeypatch.setattr(config, "MAX_DETAILS_PER_RUN", 10)
    monkeypatch.setattr(config, "IKMAN_LOCATIONS", ["malabe"])
    monkeypatch.setattr(main, "send_telegram", sent.append)
    monkeypatch.setattr(main, "append_to_sheet", rows.extend)
    serp = make_serp(25)
    monkeypatch.setattr(ikman.IkmanClient, "_get_data",
                        lambda self, url: DETAIL if "/en/ad/" in url else serp)

    main.run()  # run 1: 25 found, 10 opened, 15 pending
    st = json.loads((tmp_path / "seen.json").read_text())
    assert len(st["pending"]) == 15 and st["backlog_mode"] and len(rows) == 10
    assert len(sent) == 1 and "started" in sent[0]

    main.run(); main.run()  # runs 2-3 finish the backlog
    st = json.loads((tmp_path / "seen.json").read_text())
    assert st["pending"] == [] and not st["backlog_mode"] and len(rows) == 25
    assert "Found 25" in sent[-1] and len(sent) == 2   # no per-ad flood

    serp = make_serp(27)  # 2 new ads appear
    monkeypatch.setattr(ikman.IkmanClient, "_get_data",
                        lambda self, url: DETAIL if "/en/ad/" in url else serp)
    main.run()
    assert len(sent) == 4 and "🏠" in sent[-1]   # one alert per new ad


def test_old_state_format_still_loads(tmp_path, monkeypatch):
    f = tmp_path / "seen.json"; f.write_text('["ikman:a1"]')
    monkeypatch.setattr(main, "STATE_FILE", f)
    st = main.load_state()
    assert st["seen"] == ["ikman:a1"] and st["backlog_mode"] is False
