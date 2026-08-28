import os
import unittest
from datetime import datetime
from unittest import mock

import spotify_common
from spotify_common import (
    LOCAL_TZ,
    add_tracks,
    get_playlist_track_uris,
    get_playlist_tracks,
    get_user_playlists,
    iter_all_items,
    playlist_name_for_month,
)
from tests.fake_spotify import FakeSpotify


class PlaylistNameTests(unittest.TestCase):
    def test_formats_month_and_two_digit_year(self):
        self.assertEqual(playlist_name_for_month(datetime(2026, 8, 27)), "August '26")
        self.assertEqual(playlist_name_for_month(datetime(2026, 1, 1)), "January '26")

    def test_uses_the_local_month_not_utc(self):
        # 2026-09-01 01:00Z is still August 31st in New York.
        moment = datetime.fromisoformat("2026-09-01T01:00:00+00:00").astimezone(LOCAL_TZ)
        self.assertEqual(playlist_name_for_month(moment), "August '26")


class PagingTests(unittest.TestCase):
    def test_iter_all_items_walks_every_page(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("Big", [f"spotify:track:{i}" for i in range(125)])
        items = list(iter_all_items(sp, sp.playlist_items(pid, limit=50)))
        self.assertEqual(len(items), 125)

    def test_get_user_playlists_paginates_and_filters_by_owner(self):
        sp = FakeSpotify(user_id="maxk")
        for i in range(60):
            sp.add_playlist(f"Mine {i}")
        sp.add_playlist("Someone else's", owner="stranger")

        playlists = get_user_playlists(sp, "maxk")
        self.assertEqual(len(playlists), 60)
        self.assertNotIn("Someone else's", playlists)


class PlaylistTrackTests(unittest.TestCase):
    def test_reads_the_items_shape(self):
        sp = FakeSpotify(item_key="item")
        pid = sp.add_playlist("P", ["spotify:track:a", "spotify:track:b"])
        self.assertEqual(
            get_playlist_track_uris(sp, pid), ["spotify:track:a", "spotify:track:b"]
        )

    def test_reads_the_legacy_track_shape(self):
        # The older /playlists/{id}/tracks endpoint wraps the track under "track".
        sp = FakeSpotify(item_key="track")
        pid = sp.add_playlist("P", ["spotify:track:a", "spotify:track:b"])
        self.assertEqual(
            get_playlist_track_uris(sp, pid), ["spotify:track:a", "spotify:track:b"]
        )

    def test_positions_count_empty_slots(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", ["spotify:track:a", None, "spotify:track:b"])
        self.assertEqual(
            get_playlist_tracks(sp, pid),
            [
                {"uri": "spotify:track:a", "position": 0},
                {"uri": "spotify:track:b", "position": 2},
            ],
        )

    def test_empty_playlist_is_empty(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", [])
        self.assertEqual(get_playlist_track_uris(sp, pid), [])

    def test_unknown_item_shape_raises_instead_of_looking_empty(self):
        """A silently empty read is what creates duplicates, so it must fail loudly."""
        sp = FakeSpotify(item_key="something_new")
        pid = sp.add_playlist("P", ["spotify:track:a"])
        with self.assertRaises(RuntimeError):
            get_playlist_track_uris(sp, pid)


class RequireEnvTests(unittest.TestCase):
    def test_returns_the_value(self):
        with mock.patch.dict(os.environ, {"SOME_KEY": "v"}):
            self.assertEqual(spotify_common.require_env("SOME_KEY"), "v")

    def test_missing_credential_explains_where_to_set_it(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as caught:
                spotify_common.require_env("SPOTIFY_CLIENT_ID")
        message = str(caught.exception)
        self.assertIn("SPOTIFY_CLIENT_ID", message)
        self.assertIn(".env", message)
        self.assertIn("secret", message)

    def test_empty_credential_is_treated_as_missing(self):
        with mock.patch.dict(os.environ, {"SPOTIFY_CLIENT_ID": ""}):
            with self.assertRaises(SystemExit):
                spotify_common.require_env("SPOTIFY_CLIENT_ID")


class AddTracksTests(unittest.TestCase):
    def test_batches_within_the_hundred_item_limit(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", [])
        uris = [f"spotify:track:{i}" for i in range(250)]

        add_tracks(sp, pid, uris)

        self.assertEqual([len(batch) for _, batch in sp.added], [100, 100, 50])
        self.assertEqual(sp.uris_in("P"), uris)

    def test_no_call_when_there_is_nothing_to_add(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", [])
        add_tracks(sp, pid, [])
        self.assertEqual(sp.added, [])


if __name__ == "__main__":
    unittest.main()
