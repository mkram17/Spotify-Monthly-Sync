"""An in-memory stand-in for the slice of spotipy.Spotify these scripts use.

Playlists, saved tracks and paging behave like the real API (including the
100-item add limit and position-based removal) so the sync logic can be
exercised end to end without touching Spotify.
"""

import itertools
from datetime import datetime, timezone


def make_track(uri, name=None):
    return {"uri": uri, "name": name or uri.rsplit(":", 1)[-1]}


class FakeSpotify:
    # Which key wraps the track inside a playlist item. Spotify's newer
    # /playlists/{id}/items endpoint uses "item"; the older /tracks used
    # "track". Tests flip this to prove we handle both.
    def __init__(self, user_id="maxk", display_name="Max K", item_key="item"):
        self.user = {"id": user_id, "display_name": display_name}
        self.item_key = item_key
        self.playlists = {}
        self.saved_tracks = []
        self._ids = itertools.count(1)
        self.added = []       # (playlist_id, [uris]) per playlist_add_items call
        self.removed = []     # (playlist_id, [{uri, positions}]) per remove call
        self.created = []     # payloads passed to POST me/playlists

    # ---------- test setup helpers (not part of the spotipy surface) ----------

    def add_playlist(self, name, uris=(), owner=None, public=False):
        pid = f"pl{next(self._ids)}"
        self.playlists[pid] = {
            "id": pid,
            "name": name,
            "public": public,
            "owner": {"id": owner or self.user["id"]},
            "snapshot_id": "snap0",
            # None models an empty/unavailable slot, which still occupies a position.
            "items": list(uris),
        }
        return pid

    def like(self, uri, added_at, name=None):
        """Record a saved track. `added_at` is a datetime or ISO string."""
        if isinstance(added_at, datetime):
            added_at = added_at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.saved_tracks.append({"added_at": added_at, "track": make_track(uri, name)})
        # The real API returns saved tracks newest-first.
        self.saved_tracks.sort(key=lambda s: s["added_at"], reverse=True)

    def playlist_id(self, name):
        for pl in self.playlists.values():
            if pl["name"] == name:
                return pl["id"]
        raise KeyError(name)

    def uris_in(self, name):
        for pl in self.playlists.values():
            if pl["name"] == name:
                return [u for u in pl["items"] if u is not None]
        raise KeyError(name)

    # ---------------------- the spotipy client surface ----------------------

    def current_user(self):
        return dict(self.user)

    def _page(self, source, limit, offset, wrap):
        window = source[offset : offset + limit]
        return {
            "items": [wrap(x) for x in window],
            "next": "more" if offset + limit < len(source) else None,
            "_source": source,
            "_limit": limit,
            "_offset": offset,
            "_wrap": wrap,
        }

    def next(self, page):
        if not page.get("next"):
            return None
        return self._page(
            page["_source"], page["_limit"], page["_offset"] + page["_limit"], page["_wrap"]
        )

    def current_user_playlists(self, limit=50, offset=0):
        source = list(self.playlists.values())
        return self._page(source, limit, offset, lambda pl: {
            "id": pl["id"], "name": pl["name"], "owner": pl["owner"],
        })

    def current_user_saved_tracks(self, limit=20, offset=0):
        return self._page(self.saved_tracks, limit, offset, dict)

    def playlist_items(self, playlist_id, fields=None, limit=50, offset=0, **kw):
        source = self.playlists[playlist_id]["items"]
        return self._page(
            source, limit, offset,
            lambda uri: {self.item_key: make_track(uri) if uri is not None else None},
        )

    def playlist(self, playlist_id, **kw):
        return dict(self.playlists[playlist_id])

    def playlist_add_items(self, playlist_id, items, position=None):
        if len(items) > 100:
            raise AssertionError(f"Spotify rejects more than 100 items per add (got {len(items)})")
        self.added.append((playlist_id, list(items)))
        self.playlists[playlist_id]["items"].extend(items)

    def playlist_remove_specific_occurrences_of_items(self, playlist_id, items, snapshot_id=None):
        if len(items) > 100:
            raise AssertionError(f"Spotify rejects more than 100 items per remove (got {len(items)})")
        pl = self.playlists[playlist_id]
        if snapshot_id is not None and snapshot_id != pl["snapshot_id"]:
            raise AssertionError("stale snapshot_id")
        self.removed.append((playlist_id, list(items)))
        for entry in items:
            for pos in entry["positions"]:
                if pl["items"][pos] != entry["uri"]:
                    raise AssertionError(
                        f"position {pos} holds {pl['items'][pos]!r}, not {entry['uri']!r}"
                    )
                pl["items"][pos] = None
        # Spotify compacts the playlist and issues a new snapshot after a removal.
        pl["items"] = [u for u in pl["items"] if u is not None]
        pl["snapshot_id"] = f"snap{len(self.removed)}"

    def _post(self, url, payload=None, **kw):
        if url != "me/playlists":
            raise AssertionError(f"unexpected POST to {url}")
        self.created.append(payload)
        pid = self.add_playlist(payload["name"], public=payload.get("public", False))
        return dict(self.playlists[pid])
