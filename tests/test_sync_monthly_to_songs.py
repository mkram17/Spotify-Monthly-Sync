import unittest
from datetime import datetime
from unittest import mock

import sync_monthly_to_songs
from spotify_common import LOCAL_TZ, get_user_playlists, playlist_name_for_month
from tests.fake_spotify import FakeSpotify


def at(text):
    return datetime.fromisoformat(text).astimezone(LOCAL_TZ)


def run_copy(sp, month_name):
    sync_monthly_to_songs.copy_month_into_songs(
        sp, get_user_playlists(sp, sp.user["id"]), month_name
    )


class LastDayTests(unittest.TestCase):
    def test_recognises_month_ends(self):
        for moment in ("2026-08-31T19:00:00-04:00", "2026-04-30T19:00:00-04:00",
                       "2026-02-28T19:00:00-05:00", "2028-02-29T19:00:00-05:00"):
            self.assertTrue(sync_monthly_to_songs.is_last_day_of_month(at(moment)), moment)

    def test_rejects_other_days(self):
        for moment in ("2026-08-30T19:00:00-04:00", "2026-02-27T19:00:00-05:00"):
            self.assertFalse(sync_monthly_to_songs.is_last_day_of_month(at(moment)), moment)


class MonthToCopyTests(unittest.TestCase):
    def _name(self, moment):
        target = sync_monthly_to_songs.month_to_copy(at(moment))
        return playlist_name_for_month(target) if target else None

    def test_last_day_copies_the_month_that_is_ending(self):
        self.assertEqual(self._name("2026-08-31T19:00:00-04:00"), "August '26")

    def test_first_of_the_month_sweeps_the_previous_month(self):
        self.assertEqual(self._name("2026-09-01T08:00:00-04:00"), "August '26")

    def test_sweep_handles_the_year_rollover(self):
        self.assertEqual(self._name("2027-01-01T08:00:00-05:00"), "December '26")

    def test_sweep_handles_short_months(self):
        self.assertEqual(self._name("2026-03-01T08:00:00-05:00"), "February '26")

    def test_other_days_do_nothing(self):
        self.assertIsNone(self._name("2026-08-30T19:00:00-04:00"))
        self.assertIsNone(self._name("2026-08-15T19:00:00-04:00"))

    def test_uses_local_time(self):
        # 2026-09-01T01:00Z is still 2026-08-31 in New York -> the last-day run.
        self.assertEqual(self._name("2026-09-01T01:00:00+00:00"), "August '26")


class StrandedTrackTests(unittest.TestCase):
    def test_a_track_filed_after_the_last_day_copy_still_reaches_songs(self):
        """The 10-hour gap between the final daily sync and midnight."""
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:early"])
        sp.add_playlist("Songs", [])

        # Last day of August: the copy runs at 19:00 local.
        run_copy(sp, self._target("2026-08-31T19:00:00-04:00"))
        self.assertEqual(sp.uris_in("Songs"), ["spotify:track:early"])

        # A song liked at 16:30 local is only filed by the 20:00 daily sync,
        # i.e. after the copy above already ran.
        sp.playlists[sp.playlist_id("August '26")]["items"].append("spotify:track:late")

        # The 1st sweeps it up.
        run_copy(sp, self._target("2026-09-01T08:00:00-04:00"))
        self.assertEqual(
            sp.uris_in("Songs"), ["spotify:track:early", "spotify:track:late"]
        )

    @staticmethod
    def _target(moment):
        return playlist_name_for_month(sync_monthly_to_songs.month_to_copy(at(moment)))


class CopyTests(unittest.TestCase):
    def test_copies_the_month_into_songs(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:a", "spotify:track:b"])
        sp.add_playlist("Songs", [])

        run_copy(sp, "August '26")

        self.assertEqual(sp.uris_in("Songs"), ["spotify:track:a", "spotify:track:b"])

    def test_skips_tracks_already_in_songs(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:a", "spotify:track:b"])
        sp.add_playlist("Songs", ["spotify:track:a"])

        run_copy(sp, "August '26")

        self.assertEqual(sp.added, [(mock.ANY, ["spotify:track:b"])])
        self.assertEqual(sp.uris_in("Songs"), ["spotify:track:a", "spotify:track:b"])

    def test_rerunning_adds_nothing(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:a"])
        sp.add_playlist("Songs", ["spotify:track:a"])

        run_copy(sp, "August '26")

        self.assertEqual(sp.added, [])

    def test_no_month_playlist_is_a_no_op(self):
        sp = FakeSpotify()
        sp.add_playlist("Songs", [])
        run_copy(sp, "August '26")
        self.assertEqual(sp.added, [])

    def test_missing_songs_playlist_is_a_no_op(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", ["spotify:track:a"])
        run_copy(sp, "August '26")
        self.assertEqual(sp.added, [])
        self.assertEqual(sp.created, [], "must never invent the Songs playlist")

    def test_batches_large_copies(self):
        sp = FakeSpotify()
        sp.add_playlist("August '26", [f"spotify:track:{i:03d}" for i in range(230)])
        sp.add_playlist("Songs", [])

        run_copy(sp, "August '26")

        self.assertEqual([len(batch) for _, batch in sp.added], [100, 100, 30])


if __name__ == "__main__":
    unittest.main()
