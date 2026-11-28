# Colombo Rent Watcher 🏠

Checks **ikman.lk** every 15 minutes for new rentals that match your search. Each new match is sent to **Telegram** and added as a row in a **Google Sheet**.

Current filters (change them in `rent_watcher/config.py`):

| Setting | Value |
|---|---|
| Areas | Malabe, Piliyandala, Kaduwela, Athurugiriya, Rajagiriya, Koswatte, Angoda, Aggona, Mulleriyawa, Nugegoda |
| Type | House, Annex (plus "portion" ads; drop them in the config if you only want strict annexes) |
| Rent | ≤ Rs 70,000 / month |
| Bedrooms | 2 or more. Read from the **description** first ("2 bedrooms", "2BR", "UPSTAIRS =2ROOMS", "කාමර 2"...), then from ikman's Beds field. If neither says, you still get the alert marked `🛏 ?` (`ALLOW_UNKNOWN_BEDROOMS`) |
| Parking | Read from the description. Ads that say "no parking" or "bike only" are skipped. Every other alert shows ✅ mentioned or ❓ ask the owner. Set `PARKING_MODE = "require"` to get only ads that mention parking |
| Deal-breakers | Skips ads whose description says "students only", "ladies only", "short term only" etc. (`EXCLUDE_DESCRIPTION_WORDS`, edit to suit you) |
| Extras | Tags like *Separate entrance*, *Separate meters*, *Furnished*, *A/C*, *Hot water*, *Gated*, *Newly built*, in the alert and the Sheet |

## How it works

1. The script opens ikman's search pages for each area. It uses ikman's price and type filters, but **not** the bedroom filter, because many owners leave that field empty or wrong.
2. It skips ads it has already seen (their IDs are kept in `state/seen.json`), ads over budget, and ads with room, hostel or boarding in the title.
3. For each new ad that's left, it opens the ad page and reads the description. That gives it the bedroom count, parking, deal-breakers, extras and area, plus the phone number and posting time. In the GitHub Actions log, each `[skip] ...` line says why an ad was dropped.
4. Each match goes to Telegram and gets a new row in the Sheet. The Sheet has a **Status** column for you to fill in as you go: called, viewing, rejected.

The first run doesn't send you dozens of messages. There are a lot of existing ads, so it works through them over the first few runs (about 100 per run). It sends one "started" message, logs those listings to the Sheet, then sends one summary when it's done. After that you get one message per new listing. Each run stops itself after about 6 minutes so it never hits GitHub's time limit; any ads it didn't get to are picked up next run.

---

## Setup (about 20 minutes)

### 1. Create the Telegram bot
1. In Telegram, message **@BotFather** → `/newbot` → choose a name. Copy the **bot token**.
2. Send any message (e.g. "hi") to your new bot.
3. Open `https://api.telegram.org/bot<TOKEN>/getUpdates` in a browser and copy `"chat":{"id": ...}`. That number is your **chat ID**.

### 2. Create the Google Sheet and service account
1. Go to <https://console.cloud.google.com/>. Use your **personal** Google account, not your work one. Create a project, e.g. `rent-watcher`.
2. **APIs & Services → Library**: enable **Google Sheets API**.
3. **APIs & Services → Credentials → Create credentials → Service account**. Once it's created, open it → **Keys → Add key → JSON**. A `.json` file downloads.
4. Create a new Google Sheet. Click **Share** and add the service account email (`...@...iam.gserviceaccount.com`) as **Editor**.
5. Copy the Sheet ID from its URL: `docs.google.com/spreadsheets/d/`**`THIS_PART`**`/edit`

### 3. Put it on GitHub
1. Create a new repository on your **personal** GitHub account and push this folder to it.
   - Make it **public** if you can. Public repos get unlimited free Actions minutes. A 15-minute schedule uses roughly 3,000 minutes a month, which is more than the 2,000 free minutes a private repo gets. Your secrets stay hidden either way; the only thing visible is the list of seen listing IDs.
   - If you want it private, change the cron in `.github/workflows/watch.yml` to `"*/45 * * * *"` to stay inside the free minutes.
2. **Settings → Secrets and variables → Actions → New repository secret**. Add these four:

| Name | Value |
|---|---|
| `TELEGRAM_BOT_TOKEN` | the token from BotFather |
| `TELEGRAM_CHAT_ID` | your chat ID |
| `GOOGLE_SHEET_ID` | the Sheet ID |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | the **whole contents** of the downloaded JSON key file |

3. **Settings → Actions → General → Workflow permissions** → choose **Read and write permissions**, then save.
4. **Actions** tab → **Rent watcher** → **Run workflow**. Within about a minute you should get the "Rent watcher is running" message on Telegram, and rows should appear in the Sheet.

That's it. It now runs every 15 minutes on its own. (GitHub can delay scheduled runs by a few minutes when it's busy.)

---

## Run it locally (optional)

First time only, create a virtual environment and install the packages
(newer Debian/Ubuntu block system-wide `pip install`):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt pytest
```

Every time, in a new terminal (the prompt shows `(.venv)` when it's active):

```bash
source .venv/bin/activate
export TELEGRAM_BOT_TOKEN=... TELEGRAM_CHAT_ID=... GOOGLE_SHEET_ID=...
export GOOGLE_SERVICE_ACCOUNT_JSON="$(cat key.json)"
python -m rent_watcher.main
python -m pytest -q   # tests
```

Without the environment variables it still runs. It prints what it would send and doesn't send anything.

## If it stops working
- **"no listings fetched"** in the Actions log: ikman may be blocking GitHub's servers, or the site layout changed. If it's blocking, run it on your own machine with cron, e.g. `*/15 * * * * cd ~/colombo-rent-watcher && python3 -m rent_watcher.main`. You'd also need to save `state/seen.json` somewhere that persists, which it does by default.
- **Too many room/hostel ads**: add words to `EXCLUDE_TITLE_WORDS` in the config.
- **Missing an area**: add its ikman slug to `IKMAN_LOCATIONS` (the part after `/ads/` in an ikman URL) and its name to `ACCEPTED_LOCATION_NAMES` or `AREA_KEYWORDS`.

Keep the interval at 15 minutes or longer and the delay between requests as it is, so the script doesn't put load on the site.
