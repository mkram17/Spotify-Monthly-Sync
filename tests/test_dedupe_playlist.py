import unittest

from datetime import datetime

import dedupe_playlist
from spotify_common import LOCAL_TZ, get_playlist_tracks, playlist_name_for_month
from tests.fake_spotify import FakeSpotify


class FindDuplicateTests(unittest.TestCase):
    def test_keeps_the_first_occurrence(self):
        tracks = [
            {"uri": "a", "position": 0},
            {"uri": "b", "position": 1},
            {"uri": "a", "position": 2},
            {"uri": "a", "position": 3},
        ]
        self.assertEqual(
            dedupe_playlist.find_duplicate_positions(tracks),
            [{"uri": "a", "position": 2}, {"uri": "a", "position": 3}],
        )

    def test_no_duplicates(self):
        tracks = [{"uri": "a", "position": 0}, {"uri": "b", "position": 1}]
        self.assertEqual(dedupe_playlist.find_duplicate_positions(tracks), [])


class TargetPlaylistTests(unittest.TestCase):
    def test_uses_the_name_given_on_the_command_line(self):
        self.assertEqual(
            dedupe_playlist.target_playlist(["dedupe_playlist.py", "May '26"]), "May '26"
        )

    def test_defaults_to_this_month(self):
        expected = playlist_name_for_month(datetime.now(LOCAL_TZ))
        self.assertEqual(dedupe_playlist.target_playlist(["dedupe_playlist.py"]), expected)


class RemoveTests(unittest.TestCase):
    def test_removes_only_the_later_copies(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", ["a", "b", "a", "c", "b"])

        tracks = get_playlist_tracks(sp, pid)
        dedupe_playlist.remove_positions(sp, pid, dedupe_playlist.find_duplicate_positions(tracks))

        self.assertEqual(sp.uris_in("P"), ["a", "b", "c"])

    def test_positions_stay_valid_across_batches(self):
        # >100 duplicates forces multiple remove calls; the fake asserts each
        # position still holds the URI we claimed, so drift fails loudly.
        sp = FakeSpotify()
        uris = [f"t{i}" for i in range(50)] + [f"t{i}" for i in range(50)] * 3
        pid = sp.add_playlist("P", uris)

        tracks = get_playlist_tracks(sp, pid)
        duplicates = dedupe_playlist.find_duplicate_positions(tracks)
        self.assertEqual(len(duplicates), 150)

        dedupe_playlist.remove_positions(sp, pid, duplicates)

        self.assertEqual(sp.uris_in("P"), [f"t{i}" for i in range(50)])
        self.assertEqual([len(batch) for _, batch in sp.removed], [100, 50])

    def test_leaves_a_clean_playlist_alone(self):
        sp = FakeSpotify()
        pid = sp.add_playlist("P", ["a", "b", "c"])
        dedupe_playlist.remove_positions(sp, pid, [])
        self.assertEqual(sp.removed, [])
        self.assertEqual(sp.uris_in("P"), ["a", "b", "c"])


if __name__ == "__main__":
    unittest.main()
