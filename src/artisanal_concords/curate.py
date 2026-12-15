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


# SSSOM Curator's broad and narrow buttons are labelled "<source> is broader / narrower than <object>", but a click
# stores skos:broadMatch / skos:narrowMatch, which in SSSOM say the reverse ("A skos:broadMatch B": B is broader). The
# labels are what the curator decides by, so build_app swaps the two marks before the app stores them.
SWAPPED_MARKS = {"BROAD": "NARROW", "NARROW": "BROAD"}


def build_app(directory: str | Path, orcid: str, resolver_base: str):
    """The curation app (a Flask app) for ``directory``, saving each decision as it's made, and storing its broad and
    narrow buttons with the meaning their labels give (``SWAPPED_MARKS``)."""
    from curies import NamableReference
    from sssom_curator.repository import Repository
    from sssom_curator.web import get_app

    repository = Repository.from_path(Path(directory) / "sssom-curator.json")
    app = get_app(
        repository=repository,
        converter=curation_converter(directory),
        user=NamableReference(prefix="orcid", identifier=orcid),
        resolver_base=resolver_base,
        title=repository.web_title,
        footer=repository.web_footer,
        eager_persist=True,
    )
    controller = app.config["controller"]
    store = controller.mark

    def mark(reference, mark, authors):
        return store(reference, SWAPPED_MARKS.get(mark, mark), authors=authors)

    controller.mark = mark
    return app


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


# Decisions set_decision() can record, as (file, predicate, predicate_modifier). "broad" means the subject is broader
# than the object ("cassava is broader than tapioca"), which SSSOM writes subject skos:narrowMatch object: in SSSOM, as
# in SKOS, "A skos:broadMatch B" says B is the broader one. "narrow" is the reverse.
DECISIONS = {
    "exact": ("positive.sssom.tsv", "skos:exactMatch", ""),
    "broad": ("positive.sssom.tsv", "skos:narrowMatch", ""),
    "narrow": ("positive.sssom.tsv", "skos:broadMatch", ""),
    "close": ("positive.sssom.tsv", "skos:closeMatch", ""),
    "related": ("positive.sssom.tsv", "skos:relatedMatch", ""),
    "reject": ("negative.sssom.tsv", "skos:exactMatch", "Not"),
}


def resort(directory: str | Path, filename: str) -> None:
    """Rewrite one decision file in SSSOM Curator's canonical order, with the app's own writer."""
    from sssom_curator.constants import insert

    insert(
        path=Path(directory) / filename,
        converter=curation_converter(directory),
        include_mappings=[],
        exclude_columns=["record_id", "predicate_label"],
    )


def set_decision(directory: str | Path, subject_id: str, object_id: str, decision: str, comment: str) -> str:
    """Change the decision on one already-decided pair (working prefixes, e.g. ``foodon:03301441``).

    The app has no undo, so this is how a saved decision is corrected. The row keeps its labels and author; its
    predicate, modifier and file follow ``DECISIONS``, its date becomes today's, and ``comment`` records why, after the
    old decision. Raises ValueError for an unknown decision or a pair with no decision. Returns the old predicate.
    """
    import dataclasses
    import datetime

    from artisanal_concords.curation import DECISION_FILES
    from artisanal_concords.sssom import read_sssom, write_sssom

    if decision not in DECISIONS:
        raise ValueError(f"decision must be one of {sorted(DECISIONS)}, not {decision!r}")
    directory = Path(directory)
    files = {f: read_sssom(directory / f) for f in DECISION_FILES}
    found = [
        (f, m) for f, (_, rows) in files.items() for m in rows if (m.subject_id, m.object_id) == (subject_id, object_id)
    ]
    if len(found) != 1:
        raise ValueError(f"{subject_id} -> {object_id}: expected one decision, found {len(found)}")
    old_file, old = found[0]
    old_call = f"{old.predicate_id}{' Not' if old.predicate_modifier == 'Not' else ''}"
    target, predicate, modifier = DECISIONS[decision]
    extra = tuple((k, v) for k, v in old.extra if k != "mapping_date") + (
        ("mapping_date", datetime.date.today().isoformat()),
    )
    new = dataclasses.replace(
        old,
        predicate_id=predicate,
        predicate_modifier=modifier,
        mapping_justification="semapv:ManualMappingCuration",
        comment=f"changed from {old_call}: {comment}",
        extra=extra,
    )
    for f in {old_file, target}:
        metadata, rows = files[f]
        rows = [m for m in rows if m is not old]
        if f == target:
            rows.append(new)
        write_sssom(directory / f, metadata, rows, sort=False)
        resort(directory, f)
    return old_call
