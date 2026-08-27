"""Test package setup.

spotify_common reads its credentials from the environment at import time, so
they have to exist before any test module imports the project code.
"""

import os

os.environ.setdefault("SPOTIFY_CLIENT_ID", "test-client-id")
os.environ.setdefault("SPOTIFY_CLIENT_SECRET", "test-client-secret")
os.environ.setdefault("SPOTIFY_REFRESH_TOKEN", "test-refresh-token")
