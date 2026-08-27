import os
from zoneinfo import ZoneInfo

import spotipy
from dotenv import load_dotenv
from spotipy.cache_handler import MemoryCacheHandler
from spotipy.oauth2 import SpotifyOAuth

load_dotenv()

# All month boundaries use the user's local timezone so playlist names line up.
LOCAL_TZ = ZoneInfo("America/New_York")


def require_env(name):
    """Read a required credential, explaining where to set it if it is missing."""
    value = os.environ.get(name)
    if not value:
        raise SystemExit(
            f"{name} is not set. Put it in a .env file for local runs, or add it "
            "as a repository secret (Settings > Secrets and variables > Actions) "
            "for the GitHub Actions workflows."
        )
    return value


CLIENT_ID     = require_env("SPOTIFY_CLIENT_ID")
CLIENT_SECRET = require_env("SPOTIFY_CLIENT_SECRET")
REFRESH_TOKEN = require_env("SPOTIFY_REFRESH_TOKEN")

# A refresh token is permanently bound to the scopes granted when it was
# authorized. Both scripts share one token, so we request the union here.
SCOPES = (
    "user-library-read "
    "playlist-read-private "
    "playlist-modify-private "
    "playlist-modify-public"
)


def create_spotify_client(scope=SCOPES):
    """Create a spotipy client authorized as the user via the refresh token."""
    auth_manager = SpotifyOAuth(
        client_id=CLIENT_ID,
        client_secret=CLIENT_SECRET,
        redirect_uri="http://127.0.0.1:8888/callback",
        scope=scope,
        open_browser=False,
        # We always authenticate from the refresh token, so there is nothing
        # worth caching -- and the default handler would write the access and
        # refresh tokens to a plaintext .cache file in the working directory.
        cache_handler=MemoryCacheHandler(),
    )
    # Use the stored refresh token to obtain a valid access token.
    token_info = auth_manager.refresh_access_token(REFRESH_TOKEN)

    # A refresh token carries only the scopes granted when it was authorized,
    # so verify it actually has what the caller needs before we rely on it.
    granted = set(token_info.get("scope", "").split())
    missing = set(scope.split()) - granted
    if missing:
        raise SystemExit(
            f"Refresh token is missing scope(s): {', '.join(sorted(missing))}. "
            f"Granted: {', '.join(sorted(granted)) or '(none reported)'}. "
            "Re-run get_refresh_token.py and update the SPOTIFY_REFRESH_TOKEN secret."
        )

    return spotipy.Spotify(auth=token_info["access_token"])


def iter_all_items(sp, results):
    """Yield every item across all pages of a spotipy paging result."""
    while results:
        yield from results["items"]
        results = sp.next(results) if results["next"] else None


def get_user_playlists(sp, user_id):
    """Return {playlist_name: playlist_id} for all playlists owned by the user."""
    return {
        pl["name"]: pl["id"]
        for pl in iter_all_items(sp, sp.current_user_playlists(limit=50))
        if pl["owner"]["id"] == user_id
    }


# Spotify's current /playlists/{id}/items endpoint nests each track under
# "item"; the older /tracks endpoint used "track". spotipy has moved between
# the two, and reading the wrong key makes every playlist look empty -- which
# silently defeats the duplicate check and fills playlists with repeats.
# Accept either, and treat an unrecognized shape as an error rather than "empty".
_TRACK_KEYS = ("item", "track")
_UNKNOWN_SHAPE = object()


def _extract_track(item):
    """Return the track object inside a playlist item, or _UNKNOWN_SHAPE."""
    for key in _TRACK_KEYS:
        if key in item:
            return item[key]
    return _UNKNOWN_SHAPE


def get_playlist_tracks(sp, playlist_id):
    """Return an ordered list of {uri, position} for each real track.

    `position` counts every slot (including empty/unavailable ones) so it stays
    valid for Spotify's position-based remove endpoint.
    """
    tracks = []
    unrecognized = None
    for position, item in enumerate(iter_all_items(sp, sp.playlist_items(playlist_id))):
        track = _extract_track(item)
        if track is _UNKNOWN_SHAPE:
            unrecognized = sorted(item)
            continue
        if track and track.get("uri"):
            tracks.append({"uri": track["uri"], "position": position})

    if unrecognized is not None:
        raise RuntimeError(
            f"Playlist items no longer carry a {' or '.join(_TRACK_KEYS)} key "
            f"(saw: {', '.join(unrecognized) or 'no keys'}). Refusing to treat "
            "the playlist as empty, which would add duplicates."
        )
    return tracks


def get_playlist_track_uris(sp, playlist_id):
    """Return the ordered list of track URIs in the playlist."""
    return [t["uri"] for t in get_playlist_tracks(sp, playlist_id)]


def add_tracks(sp, playlist_id, uris):
    """Add track URIs to a playlist, batching within the API's 100-item limit."""
    for i in range(0, len(uris), 100):
        sp.playlist_add_items(playlist_id, uris[i : i + 100])


def playlist_name_for_month(dt):
    """Return a playlist name like "April '26" for the given datetime."""
    return dt.strftime("%B '%y")
