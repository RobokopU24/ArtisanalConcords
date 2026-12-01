"""Loaders for the vocabularies curations draw on, shared by every curation that uses the same source."""

import shutil
import urllib.request
from pathlib import Path

# Downloads are cached here (gitignored) so re-running a generator doesn't re-fetch a pinned release.
CACHE_DIR = Path(__file__).resolve().parents[3] / ".cache"


def fetch_cached(url: str, filename: str) -> Path:
    """Download ``url`` to ``.cache/<filename>`` unless it is already there; return the path.

    The URL should name a pinned release, so a cached copy is always the right one. A failed download raises and
    leaves no partial file behind.
    """
    path = CACHE_DIR / filename
    if path.exists():
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_suffix(path.suffix + ".partial")
    with urllib.request.urlopen(url) as response, open(partial, "wb") as out:
        shutil.copyfileobj(response, out)
    partial.rename(path)
    return path
