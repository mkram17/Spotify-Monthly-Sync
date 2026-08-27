# Spotify Monthly Playlist Sync

GitHub Actions that file every song you like on Spotify into a private monthly
playlist — e.g. **"August '26"** — and roll each finished month into a single
**"Songs"** playlist.

Safe to re-run: every step skips tracks that are already there, so nothing is
ever added twice.

---

## Setup (~10 minutes)

### 1. Create a Spotify app

1. Go to https://developer.spotify.com/dashboard and click **Create app**.
2. Give it any name and description.
3. Set the **Redirect URI** to `http://127.0.0.1:8888/callback` and save.
   It must be `127.0.0.1`, not `localhost` — Spotify rejects `localhost`, and
   this is the exact value the scripts send.
4. Copy your **Client ID** and **Client Secret** from the app dashboard.

### 2. Push this repo to GitHub

### 3. Get your refresh token (one-time, runs on your computer)

```bash
pip install requests
python get_refresh_token.py
```

A browser window opens asking you to log into Spotify and approve the app.
After you click **Accept**, the script prints your three secrets in the terminal.

### 4. Add secrets to GitHub

Go to your repo: **Settings → Secrets and variables → Actions → New repository secret**

| Secret name             | Value          |
|-------------------------|----------------|
| `SPOTIFY_CLIENT_ID`     | From step 1    |
| `SPOTIFY_CLIENT_SECRET` | From step 1    |
| `SPOTIFY_REFRESH_TOKEN` | From step 3    |

### 5. Create the "Songs" playlist

The monthly roll-up copies into a playlist literally named `Songs`. Create it
in Spotify yourself — the scripts never create it, so that a typo can't scatter
your library into a new playlist. (Monthly playlists *are* created automatically.)

### 6. Enable and test

Go to the **Actions** tab, enable workflows if prompted, then use
**Run workflow** on *Sync Liked Songs to Monthly Playlist* to confirm it works.

---

## How it works

### Daily: liked songs → monthly playlist

| Step    | What happens |
|---------|-------------|
| Trigger | Every 6 hours (or manually via the Actions tab) |
| Fetch   | Gets songs you liked in the last 3 days |
| Group   | Groups them by the month of their `added_at` timestamp |
| Create  | Creates a private playlist like `August '26` if it does not exist |
| Add     | Adds only songs not already in that playlist |

The lookback window is wider than the run interval, so it routinely spans a
month boundary. A song liked at 11pm on the 31st is picked up by a run that
happens the next month and still lands in the *earlier* month's playlist.

### Monthly: monthly playlist → "Songs"

| Step    | What happens |
|---------|-------------|
| Trigger | The last day of the month, and again on the 1st |
| Copy    | Copies that month's playlist into `Songs`, skipping tracks already there |

Two runs, because the last-day run happens in the evening: anything you like
after it is only filed by a later run of the daily sync. The run on the 1st
sweeps those up. Both runs de-duplicate, so the overlap costs nothing.

### Time zone

Month boundaries use `America/New_York` (`LOCAL_TZ` in `spotify_common.py`), so
playlist names match your calendar rather than UTC. Change that constant if you
are elsewhere.

---

## Files

| File | Purpose |
|------|---------|
| `sync_liked_songs.py` | Daily sync — liked songs into the monthly playlist |
| `sync_monthly_to_songs.py` | Monthly roll-up — a month's playlist into `Songs` |
| `spotify_common.py` | Shared auth, paging and playlist helpers |
| `dedupe_playlist.py` | One-off cleanup — removes duplicates from a playlist |
| `get_refresh_token.py` | One-time local helper to authorize and get your refresh token |
| `.github/workflows/` | The two sync schedules, plus the test run |
| `tests/` | Test suite, run against an in-memory fake Spotify |

---

## Running locally

Put the three secrets in a `.env` file (git-ignored) or export them, then:

```bash
pip install -r requirements.txt
python sync_liked_songs.py
```

### Removing duplicates

If a playlist ever picked up duplicates, `dedupe_playlist.py` removes the later
copies and keeps the first of each track:

```bash
python dedupe_playlist.py              # this month's playlist
python dedupe_playlist.py "May '26"    # a specific playlist
```

### Tests

No credentials needed — the suite runs against an in-memory fake:

```bash
python -m unittest discover -v
```
