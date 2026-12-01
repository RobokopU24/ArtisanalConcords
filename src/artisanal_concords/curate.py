"""Run SSSOM Curator's web app on a curation, saving each decision as it's made.

SSSOM Curator holds decisions in memory until Save, and quitting without saving loses them. Saving after every click
(``eager_persist``) avoids that, but with the app's default settings each save took about a second: the app re-reads
the decision file through a converter built from the whole Bioregistry (~2,500 prefixes), and indexing and expanding
against it dominates. A curation's files use a handful of prefixes, so the app here gets a converter built from the
curation's own ``curie_map``, which cuts a save to about 0.1 s and writes byte-identical files (measured on
foodon-umls). The app's command line has no way to pass a converter, so this builds the app itself, the way
``sssom_curator``'s ``web`` command does.
"""

import webbrowser
from pathlib import Path
from typing import cast

import curies

from artisanal_concords.curation import load_curation
from artisanal_concords.resolver import DEFAULT_PORT, start_resolver
from artisanal_concords.sssom import BUILTIN_PREFIXES

APP_PORT = 8775  # SSSOM Curator's own default


def curation_converter(directory: str | Path) -> curies.Converter:
    """A converter for the prefixes a curation's working files use: its ``curie_map`` plus SSSOM's own."""
    config = load_curation(directory)
    return curies.Converter.from_prefix_map({**BUILTIN_PREFIXES, **config["curie_map"]})


def build_app(directory: str | Path, orcid: str, resolver_base: str):
    """The curation app (a Flask app) for ``directory``, saving each decision as it's made."""
    from curies import NamableReference
    from sssom_curator.repository import Repository
    from sssom_curator.web import get_app

    repository = Repository.from_path(Path(directory) / "sssom-curator.json")
    return get_app(
        repository=repository,
        converter=curation_converter(directory),
        user=NamableReference(prefix="orcid", identifier=orcid),
        resolver_base=resolver_base,
        title=repository.web_title,
        footer=repository.web_footer,
        eager_persist=True,
    )


def run(
    directory: str | Path,
    orcid: str,
    port: int = APP_PORT,
    resolver_port: int = DEFAULT_PORT,
    open_browser: bool = True,
    host: str = "127.0.0.1",
) -> None:
    """Start the link resolver and serve the curation app until interrupted."""
    import fastapi
    import uvicorn
    from a2wsgi import WSGIMiddleware
    from starlette.types import ASGIApp

    resolver = start_resolver(resolver_port)
    try:
        resolver_host, resolver_port = resolver.server_address[:2]
        app = build_app(directory, orcid, f"http://{resolver_host}:{resolver_port}")
        server = fastapi.FastAPI()
        server.mount("/", cast(ASGIApp, WSGIMiddleware(app)))
        if open_browser:
            webbrowser.open_new_tab(f"http://{host}:{port}")
        uvicorn.run(server, host=host, port=port)
    finally:
        resolver.shutdown()
