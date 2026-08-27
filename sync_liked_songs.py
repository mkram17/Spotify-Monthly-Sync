"""Daily sync: file recently liked songs into the playlist for the month they were liked."""

from collections import defaultdict
from datetime import datetime, timezone, timedelta

from spotify_common import (
    LOCAL_TZ,
    add_tracks,
    create_spotify_client,
    get_playlist_track_uris,
    get_user_playlists,
    iter_all_items,
    playlist_name_for_month,
)


def get_recent_liked_songs(sp, since_days=3):
    """Return liked songs added within the last `since_days` days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=since_days)
    songs = []
    for item in iter_all_items(sp, sp.current_user_saved_tracks(limit=50)):
        added_at = datetime.fromisoformat(item["added_at"].replace("Z", "+00:00"))
        if added_at < cutoff:
            break  # items are newest-first; stop early
        songs.append({
            "uri":      item["track"]["uri"],
            "name":     item["track"]["name"],
            "added_at": added_at,
        })
    return songs


def create_playlist(sp, name):
    # Spotify now returns 403 for the user-scoped create endpoint that
    # spotipy's user_playlist_create() calls, so post to me/playlists instead.
    playlist = sp._post(
        "me/playlists",
        payload={
            "name": name,
            "public": False,
            "description": "Auto-generated monthly liked-songs playlist",
        },
    )
    return playlist["id"]


def group_by_month(songs):
    """Group songs into {(year, month): [song, ...]} using local `added_at`.

    The lookback window is wider than the run interval, so it regularly spans a
    month boundary: a song liked at 11pm on the 31st is picked up by a run that
    happens the next month, and belongs in the earlier month's playlist.
    """
    by_month = defaultdict(list)
    for song in songs:
        local = song["added_at"].astimezone(LOCAL_TZ)
        by_month[(local.year, local.month)].append(song)
    return by_month


def sync_month(sp, playlists, playlist_name, songs):
    """Add `songs` to `playlist_name`, creating the playlist if needed."""
    playlist_id = playlists.get(playlist_name)
    if playlist_id is None:
        print(f"Creating playlist: {playlist_name}")
        playlist_id = create_playlist(sp, playlist_name)
        playlists[playlist_name] = playlist_id
        existing_uris = set()
    else:
        existing_uris = set(get_playlist_track_uris(sp, playlist_id))

    new_uris = []
    for song in songs:
        if song["uri"] not in existing_uris:
            existing_uris.add(song["uri"])
            new_uris.append(song["uri"])

    if new_uris:
        add_tracks(sp, playlist_id, new_uris)
        print(f"Added {len(new_uris)} track(s) to '{playlist_name}'")
    else:
        print(f"'{playlist_name}' is already up to date")


def sync_liked_songs(sp, playlists):
    """File recently liked songs into the playlist for the month they were liked."""
    recently_liked = get_recent_liked_songs(sp, since_days=3)
    print(f"Found {len(recently_liked)} recently liked song(s)")

    by_month = group_by_month(recently_liked)
    if not by_month:
        print("No recently liked songs to sync.")
        return

    for year, month in sorted(by_month):
        playlist_name = playlist_name_for_month(datetime(year, month, 1))
        sync_month(sp, playlists, playlist_name, by_month[(year, month)])


def main():
    sp = create_spotify_client()
    user = sp.current_user()
    print(f"Logged in as: {user.get('display_name', user['id'])}")

    playlists = get_user_playlists(sp, user["id"])
    sync_liked_songs(sp, playlists)


if __name__ == "__main__":
    main()
