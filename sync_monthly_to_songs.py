"""Monthly sync: copy a month's playlist into the main 'Songs' playlist.

Runs twice per month:

  * on the last day, to copy the month that is ending, and
  * on the 1st, to sweep up anything liked in that month's final hours.

The sweep matters because the daily sync only files a song after it runs, so
songs liked between the last daily run and midnight land in the month playlist
*after* the last-day copy has already happened. Both runs skip tracks that are
already in 'Songs', so the overlap costs nothing.
"""

import calendar
from datetime import datetime, timedelta

from spotify_common import (
    LOCAL_TZ,
    add_tracks,
    create_spotify_client,
    get_playlist_track_uris,
    get_user_playlists,
    playlist_name_for_month,
)

SONGS_PLAYLIST = "Songs"


def is_last_day_of_month(day):
    return day.day == calendar.monthrange(day.year, day.month)[1]


def month_to_copy(now):
    """Return the datetime whose month should be copied today, or None."""
    if now.day == 1:
        # The 1st sweeps up the month that just ended.
        return now.replace(day=1) - timedelta(days=1)
    if is_last_day_of_month(now):
        return now
    return None


def copy_month_into_songs(sp, playlists, month_name):
    """Copy `month_name`'s playlist into the main 'Songs' playlist."""
    if month_name not in playlists:
        print(f"Monthly playlist '{month_name}' not found; nothing to copy.")
        return
    if SONGS_PLAYLIST not in playlists:
        print(f"Couldn't find '{SONGS_PLAYLIST}' playlist; nothing to copy into.")
        return

    print(f"Copying '{month_name}' into '{SONGS_PLAYLIST}'")
    monthly_uris = get_playlist_track_uris(sp, playlists[month_name])
    already_in_songs = set(get_playlist_track_uris(sp, playlists[SONGS_PLAYLIST]))
    new_uris = [u for u in monthly_uris if u not in already_in_songs]

    if new_uris:
        add_tracks(sp, playlists[SONGS_PLAYLIST], new_uris)
        print(f"Added {len(new_uris)} track(s) from '{month_name}' to '{SONGS_PLAYLIST}'")
    else:
        print(f"All tracks from '{month_name}' are already in '{SONGS_PLAYLIST}'")


def main():
    target = month_to_copy(datetime.now(LOCAL_TZ))
    if target is None:
        print("Not the last day of the month or the 1st — nothing to do.")
        return

    sp = create_spotify_client()
    user = sp.current_user()
    print(f"Logged in as: {user.get('display_name', user['id'])}")

    playlists = get_user_playlists(sp, user["id"])
    copy_month_into_songs(sp, playlists, playlist_name_for_month(target))


if __name__ == "__main__":
    main()
