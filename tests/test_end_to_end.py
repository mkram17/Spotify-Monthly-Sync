"""Replay a month of real cron firings against the fake Spotify client.

This is the check that the two workflows compose correctly: every liked song
must land in the playlist for the month it was liked, and every one of those
must reach 'Songs'.
"""

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

import sync_liked_songs
import sync_monthly_to_songs
from spotify_common import LOCAL_TZ, get_user_playlists, playlist_name_for_month
from tests.fake_spotify import FakeSpotify
from tests.helpers import frozen_datetime

# The two workflow schedules, in UTC.
LIKED_SYNC_HOURS = (0, 6, 12, 18)      # cron: 0 */6 * * *
MONTHLY_LAST_DAY_HOUR = 23             # cron: 0 23 28-31 * *
MONTHLY_SWEEP_HOUR = 12                # cron: 0 12 1 * *


def cron_firings(start, end):
    """Yield (utc_moment, which_workflow) for every scheduled run in the window."""
    day = start.date()
    while day <= end.date():
        for hour in LIKED_SYNC_HOURS:
            yield datetime(day.year, day.month, day.day, hour, tzinfo=timezone.utc), "liked"
        if 28 <= day.day <= 31:
            yield datetime(day.year, day.month, day.day, MONTHLY_LAST_DAY_HOUR,
                           tzinfo=timezone.utc), "monthly"
        if day.day == 1:
            yield datetime(day.year, day.month, day.day, MONTHLY_SWEEP_HOUR,
                           tzinfo=timezone.utc), "monthly"
        day += timedelta(days=1)


def run_workflow(sp, kind, now_utc):
    """Run one workflow's main logic with the clock pinned, minus the network auth."""
    now_local = now_utc.astimezone(LOCAL_TZ)
    playlists = get_user_playlists(sp, sp.user["id"])

    if kind == "liked":
        with mock.patch.object(sync_liked_songs, "datetime", frozen_datetime(now_local)):
            sync_liked_songs.sync_liked_songs(sp, playlists)
        return

    target = sync_monthly_to_songs.month_to_copy(now_local)
    if target is not None:
        sync_monthly_to_songs.copy_month_into_songs(
            sp, playlists, playlist_name_for_month(target)
        )


class MonthBoundaryEndToEnd(unittest.TestCase):
    def test_every_liked_song_reaches_its_month_and_songs(self):
        sp = FakeSpotify()
        sp.add_playlist("Songs", [])

        # Likes spread across the end of August and the start of September,
        # including the awkward ones: the last evening, and just before midnight.
        likes = {
            "spotify:track:mid_august":   "2026-08-15T10:00:00-04:00",
            "spotify:track:late_evening": "2026-08-31T16:30:00-04:00",
            "spotify:track:before_mid":   "2026-08-31T23:50:00-04:00",
            "spotify:track:sept_first":   "2026-09-01T00:10:00-04:00",
            "spotify:track:mid_sept":     "2026-09-14T09:00:00-04:00",
        }
        expected_month = {
            "spotify:track:mid_august":   "August '26",
            "spotify:track:late_evening": "August '26",
            "spotify:track:before_mid":   "August '26",
            "spotify:track:sept_first":   "September '26",
            "spotify:track:mid_sept":     "September '26",
        }

        start = datetime(2026, 8, 10, tzinfo=timezone.utc)
        end = datetime(2026, 10, 2, tzinfo=timezone.utc)

        with mock.patch("builtins.print"):  # keep the replay quiet
            for moment, kind in cron_firings(start, end):
                # A song becomes visible to the API the instant it is liked.
                for uri, liked_at in likes.items():
                    when = datetime.fromisoformat(liked_at)
                    if when <= moment and not any(
                        s["track"]["uri"] == uri for s in sp.saved_tracks
                    ):
                        sp.like(uri, when)
                run_workflow(sp, kind, moment)

        for uri, month in expected_month.items():
            self.assertIn(uri, sp.uris_in(month), f"{uri} should be in {month}")

        songs = sp.uris_in("Songs")
        for uri in likes:
            self.assertIn(uri, songs, f"{uri} never reached Songs")

        self.assertEqual(len(songs), len(set(songs)), "Songs must not contain duplicates")
        for month in ("August '26", "September '26"):
            in_month = sp.uris_in(month)
            self.assertEqual(
                len(in_month), len(set(in_month)), f"{month} must not contain duplicates"
            )

    def test_repeated_runs_never_duplicate(self):
        sp = FakeSpotify()
        sp.add_playlist("Songs", [])
        sp.like("spotify:track:a", datetime.fromisoformat("2026-08-31T16:30:00-04:00"))

        with mock.patch("builtins.print"):
            for _ in range(3):
                for moment, kind in cron_firings(
                    datetime(2026, 8, 31, tzinfo=timezone.utc),
                    datetime(2026, 9, 1, tzinfo=timezone.utc),
                ):
                    run_workflow(sp, kind, moment)

        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:a"])
        self.assertEqual(sp.uris_in("Songs"), ["spotify:track:a"])


if __name__ == "__main__":
    unittest.main()
