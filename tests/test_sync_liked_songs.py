import unittest
from datetime import datetime
from unittest import mock

import sync_liked_songs
from spotify_common import LOCAL_TZ, get_user_playlists
from tests.fake_spotify import FakeSpotify
from tests.helpers import frozen_datetime


def run_sync(sp, now):
    """Run the daily sync with the clock pinned to `now` (a LOCAL_TZ datetime)."""
    with mock.patch.object(sync_liked_songs, "datetime", frozen_datetime(now)):
        sync_liked_songs.sync_liked_songs(sp, get_user_playlists(sp, sp.user["id"]))


def at(text):
    return datetime.fromisoformat(text).astimezone(LOCAL_TZ)


class RecentLikedSongTests(unittest.TestCase):
    def test_stops_at_the_cutoff(self):
        sp = FakeSpotify()
        sp.like("spotify:track:new", at("2026-08-27T12:00:00-04:00"))
        sp.like("spotify:track:old", at("2026-08-01T12:00:00-04:00"))

        with mock.patch.object(
            sync_liked_songs, "datetime", frozen_datetime(at("2026-08-27T18:00:00-04:00"))
        ):
            songs = sync_liked_songs.get_recent_liked_songs(sp, since_days=3)

        self.assertEqual([s["uri"] for s in songs], ["spotify:track:new"])


class SyncTests(unittest.TestCase):
    def test_creates_the_month_playlist_when_missing(self):
        sp = FakeSpotify()
        sp.like("spotify:track:a", at("2026-08-27T10:00:00-04:00"))

        run_sync(sp, at("2026-08-27T18:00:00-04:00"))

        self.assertEqual([p["name"] for p in sp.created], ["August '26"])
        self.assertFalse(sp.created[0]["public"], "monthly playlists must stay private")
        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:a"])

    def test_skips_tracks_already_in_the_playlist(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:a"])
        sp.like("spotify:track:a", at("2026-08-27T10:00:00-04:00"))
        sp.like("spotify:track:b", at("2026-08-27T11:00:00-04:00"))

        run_sync(sp, at("2026-08-27T18:00:00-04:00"))

        self.assertEqual(sp.added, [(mock.ANY, ["spotify:track:b"])])
        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:a", "spotify:track:b"])

    def test_rerunning_adds_nothing(self):
        sp = FakeSpotify()
        sp.like("spotify:track:a", at("2026-08-27T10:00:00-04:00"))

        run_sync(sp, at("2026-08-27T18:00:00-04:00"))
        sp.added.clear()
        run_sync(sp, at("2026-08-27T19:00:00-04:00"))

        self.assertEqual(sp.added, [], "a second run must not duplicate anything")
        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:a"])

    def test_does_not_create_a_playlist_when_nothing_was_liked(self):
        sp = FakeSpotify()
        run_sync(sp, at("2026-08-27T18:00:00-04:00"))
        self.assertEqual(sp.created, [])

    def test_batches_large_adds(self):
        sp = FakeSpotify()
        for i in range(150):
            sp.like(f"spotify:track:{i:03d}", at("2026-08-27T10:00:00-04:00"))

        run_sync(sp, at("2026-08-27T18:00:00-04:00"))

        self.assertEqual([len(batch) for _, batch in sp.added], [100, 50])


class MonthBoundaryTests(unittest.TestCase):
    """The README promises grouping by `added_at`, and the 3-day lookback
    routinely spans a month boundary."""

    def test_a_song_liked_last_month_lands_in_last_months_playlist(self):
        sp = FakeSpotify()
        sp.like("spotify:track:july", at("2026-07-31T22:00:00-04:00"))
        sp.like("spotify:track:august", at("2026-08-01T09:00:00-04:00"))

        # First run of August, still inside the 3-day lookback window.
        run_sync(sp, at("2026-08-01T14:00:00-04:00"))

        self.assertEqual(sp.uris_in("July '26"), ["spotify:track:july"])
        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:august"])

    def test_month_is_decided_in_local_time_not_utc(self):
        sp = FakeSpotify()
        # 2026-09-01T01:00Z is 2026-08-31 21:00 in New York -> August.
        sp.like("spotify:track:x", at("2026-09-01T01:00:00+00:00"))

        run_sync(sp, at("2026-09-01T10:00:00-04:00"))

        self.assertEqual(sp.uris_in("August '26"), ["spotify:track:x"])

    def test_reuses_an_existing_playlist_for_the_older_month(self):
        sp = FakeSpotify()
        sp.add_playlist("July '26", ["spotify:track:already"])
        sp.like("spotify:track:already", at("2026-07-31T20:00:00-04:00"))
        sp.like("spotify:track:late", at("2026-07-31T22:00:00-04:00"))

        run_sync(sp, at("2026-08-01T14:00:00-04:00"))

        self.assertEqual(sp.created, [], "July '26 already exists")
        self.assertEqual(
            sp.uris_in("July '26"), ["spotify:track:already", "spotify:track:late"]
        )


if __name__ == "__main__":
    unittest.main()
