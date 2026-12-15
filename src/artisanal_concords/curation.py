"""A curation: one directory holding one pairwise mapping set, from predictions to release.

Layout (``concords/<domain>/<subject>-<object>/``)::

    curation.yaml           this repo's settings: scope, sources, release metadata, publish target
    sssom-curator.json      SSSOM Curator's settings, so its web app can curate the files below
    generate.py             thin CLI that writes predictions.sssom.tsv
    predictions.sssom.tsv   generated; never hand-edited
    positive.sssom.tsv      accepted rows (written by SSSOM Curator)
    negative.sssom.tsv      rejected rows, predicate_modifier: Not
    unsure.sssom.tsv        parked rows
    release/<name>.sssom.tsv  built by ``release()`` from positive.sssom.tsv

Generated and decided rows live in different files so a generator can be re-run whenever a source updates without
touching a decision: ``write_predictions()`` drops every pair already in positive, negative or unsure.

Two prefix spaces: SSSOM Curator rewrites every CURIE it saves to Bioregistry's preferred prefix (``foodon:``,
``umls:``), so the working files use those (``curie_map``), while Babel uses its own (``FOODON:``, ``UMLS:``). Sources
and prediction code work in Babel's prefixes; ``write_predictions()`` converts to working prefixes and ``release()``
converts back, both through ``babel_prefixes``. Scope (``subject_prefixes``/``object_prefixes``) is in Babel's prefixes.
"""

import dataclasses
import datetime
import shutil
import subprocess
from collections import defaultdict
from collections.abc import Iterable
from pathlib import Path

import yaml

from artisanal_concords.checks import check_mapping_set, multi_partner_groups, released
from artisanal_concords.sssom import Mapping, read_sssom, write_sssom

CONFIG_FILENAME = "curation.yaml"
PREDICTIONS = "predictions.sssom.tsv"
DECISION_FILES = ("positive.sssom.tsv", "negative.sssom.tsv", "unsure.sssom.tsv")

# Keys every curation.yaml must set. Scope prefixes are required, not optional, because they are how a set promises
# Babel it won't reach into vocabularies another pipeline owns.
REQUIRED_CONFIG = (
    "name",
    "title",
    "mapping_set_id",
    "license",
    "curie_map",
    "babel_prefixes",
    "release_curie_map",
    "subject_prefixes",
    "object_prefixes",
)


def load_curation(directory: str | Path) -> dict:
    """Read and validate ``curation.yaml`` in ``directory``. Raises ValueError naming any missing key."""
    directory = Path(directory)
    config = yaml.safe_load((directory / CONFIG_FILENAME).read_text(encoding="utf-8")) or {}
    missing = [k for k in REQUIRED_CONFIG if not config.get(k)]
    if missing:
        raise ValueError(f"{directory / CONFIG_FILENAME}: missing {', '.join(missing)}")
    if config["name"] != directory.name:
        raise ValueError(
            f"{directory / CONFIG_FILENAME}: name {config['name']!r} must match directory {directory.name!r}"
        )
    suffix = f"/release/{config['name']}.sssom.tsv"
    if not config["mapping_set_id"].endswith(suffix):
        raise ValueError(f"{directory / CONFIG_FILENAME}: mapping_set_id must end with {suffix!r}")
    return config


def _file_metadata(config: dict, kind: str) -> dict:
    """SSSOM metadata for one of a curation's working files (predictions, positive, ...)."""
    base = config["mapping_set_id"].removesuffix(f"/release/{config['name']}.sssom.tsv")
    return {
        "mapping_set_id": f"{base}/{kind}.sssom.tsv",
        "mapping_set_title": f"{config['title']} ({kind})",
        "license": config["license"],
        "curie_map": config["curie_map"],
    }


def initialize(directory: str | Path) -> None:
    """Create any missing working file (predictions and the three decision files) with a header and no rows."""
    directory = Path(directory)
    config = load_curation(directory)
    for filename in (PREDICTIONS, *DECISION_FILES):
        path = directory / filename
        if not path.exists():
            write_sssom(path, _file_metadata(config, filename.split(".")[0]), [])


def read_decisions(directory: str | Path) -> dict[str, list[Mapping]]:
    """Return the rows of each decision file, keyed by file name. A missing file reads as empty."""
    directory = Path(directory)
    return {f: read_sssom(directory / f)[1] if (directory / f).exists() else [] for f in DECISION_FILES}


def decided_pairs(directory: str | Path) -> set[tuple[str, str]]:
    """Every (subject, object) pair that already has a decision, accepted, rejected or unsure (working prefixes)."""
    return {(m.subject_id, m.object_id) for rows in read_decisions(directory).values() for m in rows}


def convert_prefixes(m: Mapping, prefix_map: dict[str, str]) -> Mapping:
    """Return ``m`` with its subject and object prefixes renamed through ``prefix_map``.

    Raises ValueError for a prefix the map doesn't name, rather than passing an unconverted CURIE through.
    """

    def convert(curie: str) -> str:
        prefix, _, local = curie.partition(":")
        if prefix not in prefix_map:
            raise ValueError(f"{curie}: prefix {prefix!r} not in {sorted(prefix_map)}")
        return f"{prefix_map[prefix]}:{local}"

    return dataclasses.replace(m, subject_id=convert(m.subject_id), object_id=convert(m.object_id))


def _to_working(config: dict) -> dict[str, str]:
    return {babel: working for working, babel in config["babel_prefixes"].items()}


def fill_labels(directory: str | Path, subject_labels: dict[str, str], object_labels: dict[str, str]) -> int:
    """Fill empty subject/object labels in the decision files from the given labels (keyed by Babel CURIE).

    Only empty labels are filled; nothing else in a decision row changes, and rows keep their order. Returns how many
    labels were filled.
    """
    directory = Path(directory)
    config = load_curation(directory)
    to_babel = config["babel_prefixes"]
    filled = 0
    for filename in DECISION_FILES:
        path = directory / filename
        if not path.exists():
            continue
        metadata, rows = read_sssom(path)
        updated = []
        for m in rows:
            babel = convert_prefixes(m, to_babel)
            changes = {}
            if not m.subject_label and subject_labels.get(babel.subject_id):
                changes["subject_label"] = subject_labels[babel.subject_id]
            if not m.object_label and object_labels.get(babel.object_id):
                changes["object_label"] = object_labels[babel.object_id]
            filled += len(changes)
            updated.append(dataclasses.replace(m, **changes))
        if updated != rows:
            # Keep the row order: SSSOM Curator keeps decision files in its own canonical order and tests for it.
            write_sssom(path, metadata, updated, sort=False)
    return filled


def merge_candidates(*candidate_lists: Iterable[Mapping]) -> list[Mapping]:
    """Merge candidates from several tools into one row per (subject, object).

    The merged row keeps the first non-empty label and match string, the highest confidence, the tools joined with
    ``+`` in sorted order (so agreement between tools is visible on the row), and each distinct comment. Its
    justification is the first tool's when all agree, else ``semapv:CompositeMatching``.
    """
    grouped: dict[tuple[str, str], list[Mapping]] = defaultdict(list)
    for candidates in candidate_lists:
        for m in candidates:
            grouped[(m.subject_id, m.object_id)].append(m)

    merged = []
    for (subject, obj), rows in sorted(grouped.items()):
        justifications = {m.mapping_justification for m in rows}
        confidences = [m.confidence for m in rows if m.confidence is not None]
        comments = list(dict.fromkeys(m.comment for m in rows if m.comment))
        merged.append(
            Mapping(
                subject_id=subject,
                predicate_id=rows[0].predicate_id,
                object_id=obj,
                mapping_justification=justifications.pop() if len(justifications) == 1 else "semapv:CompositeMatching",
                subject_label=next((m.subject_label for m in rows if m.subject_label), ""),
                object_label=next((m.object_label for m in rows if m.object_label), ""),
                confidence=max(confidences) if confidences else None,
                match_string=next((m.match_string for m in rows if m.match_string), ""),
                mapping_tool="+".join(sorted({m.mapping_tool for m in rows if m.mapping_tool})),
                comment="; ".join(comments),
            )
        )
    return merged


def write_predictions(directory: str | Path, candidates: Iterable[Mapping]) -> dict[str, int]:
    """Write ``predictions.sssom.tsv`` from candidates in Babel's prefixes, leaving out pairs already decided.

    Returns counts: ``candidates`` offered, ``already_decided`` dropped, ``written``.
    """
    directory = Path(directory)
    config = load_curation(directory)
    decided = decided_pairs(directory)
    to_working = _to_working(config)
    candidates = [convert_prefixes(m, to_working) for m in candidates]
    keep = [m for m in candidates if (m.subject_id, m.object_id) not in decided]
    write_sssom(directory / PREDICTIONS, _file_metadata(config, "predictions"), keep)
    return {"candidates": len(candidates), "already_decided": len(candidates) - len(keep), "written": len(keep)}


def status(directory: str | Path) -> dict[str, int]:
    """Row counts for predictions and each decision file, plus how many positive rows would be released."""
    directory = Path(directory)
    decisions = read_decisions(directory)
    predictions = read_sssom(directory / PREDICTIONS)[1] if (directory / PREDICTIONS).exists() else []
    counts = {"predictions": len(predictions)}
    counts.update({f.split(".")[0]: len(rows) for f, rows in decisions.items()})
    counts["releasable"] = len(released(decisions["positive.sssom.tsv"]))
    counts["multi_partner"] = len(multi_partner_groups(decisions["positive.sssom.tsv"]))
    return counts


# Comments that prediction code writes for the curator (ambiguity counts, which tools found a pair). They help rank
# and review predictions but say nothing about the mapping, so a release drops them; a curator's own comment, such as
# the "changed from ..." note artisanal-decide writes, is kept.
PREDICTION_NOTE_PREFIXES = ("subject matches ", "tools: ")


def curator_comment(comment: str) -> str:
    """``comment`` if a curator wrote it, or "" for a prediction note (``PREDICTION_NOTE_PREFIXES``)."""
    return "" if comment.startswith(PREDICTION_NOTE_PREFIXES) else comment


def release(directory: str | Path, version: str | None = None) -> Path:
    """Build ``release/<name>.sssom.tsv`` from the accepted rows, after every check passes.

    Only ``checks.released()`` rows are written, with CURIEs converted to Babel's prefixes. The blocking checks run
    on those rows with the curation's declared scope; any problem raises ValueError listing all of them, and nothing
    is written. Identifiers with more than one accepted partner don't block: they are listed in
    ``release/<name>.multi-partner.tsv`` beside the release. ``version`` defaults to today's date. Prediction notes are
    dropped from comments (``curator_comment``), and ``curation.yaml``'s ``creators`` become the set's ``creator_id``.
    """
    directory = Path(directory)
    config = load_curation(directory)
    rows = [
        dataclasses.replace(convert_prefixes(m, config["babel_prefixes"]), comment=curator_comment(m.comment))
        for m in released(read_decisions(directory)["positive.sssom.tsv"])
    ]
    metadata = {
        "mapping_set_id": config["mapping_set_id"],
        "mapping_set_title": config["title"],
        "mapping_set_version": version or datetime.date.today().isoformat(),
        "license": config["license"],
        "curie_map": config["release_curie_map"],
    }
    if config.get("description"):
        metadata["mapping_set_description"] = config["description"]
    if config.get("creators"):
        metadata["creator_id"] = list(config["creators"])
    problems = check_mapping_set(metadata, rows, config["subject_prefixes"], config["object_prefixes"])
    if problems:
        raise ValueError(f"{directory}: release blocked by {len(problems)} problem(s):\n  " + "\n  ".join(problems))
    out = directory / "release" / f"{config['name']}.sssom.tsv"
    out.parent.mkdir(exist_ok=True)
    write_sssom(out, metadata, rows)
    write_multi_partner_report(out.with_name(f"{config['name']}.multi-partner.tsv"), rows)
    return out


def write_multi_partner_report(path: Path, rows: list[Mapping]) -> None:
    """Write the identifiers ``rows`` give more than one partner, one per line, with labels, for Babel to review.

    Columns: side, curie, label, n_partners, partners (``curie label`` joined by `` | ``). Written (with only a
    header) even when there are none, so a release always says so.
    """
    labels = {}
    for m in rows:
        labels.setdefault(m.subject_id, m.subject_label)
        labels.setdefault(m.object_id, m.object_label)
    with open(path, "w", encoding="utf-8") as out:
        out.write("side\tcurie\tlabel\tn_partners\tpartners\n")
        for side, curie, partners in multi_partner_groups(rows):
            joined = " | ".join(f"{p} {labels.get(p, '')}".strip() for p in partners)
            out.write(f"{side}\t{curie}\t{labels.get(curie, '')}\t{len(partners)}\t{joined}\n")


def publish(directory: str | Path, clone: str | Path) -> str:
    """Copy a curation's release into a local clone of its publish target and commit it on a new branch.

    ``curation.yaml``'s ``publish`` block names the target (``repo``, for the message) and ``path`` inside it. This
    stops at a local commit: pushing and opening the pull request on mapping-commons is left to a person, since it
    publishes outside this repo. Returns the branch name.
    """
    directory = Path(directory)
    clone = Path(clone)
    config = load_curation(directory)
    target = config.get("publish") or {}
    if not target.get("path"):
        raise ValueError(f"{directory / CONFIG_FILENAME}: no publish.path set")
    source = directory / "release" / f"{config['name']}.sssom.tsv"
    if not source.exists():
        raise FileNotFoundError(f"{source}: run the release first")
    version = read_sssom(source)[0].get("mapping_set_version", "unversioned")
    branch = f"artisanal-concords/{config['name']}-{version}"

    def git(*args: str) -> None:
        subprocess.run(["git", "-C", str(clone), *args], check=True)

    git("switch", "-c", branch)
    dest = clone / target["path"]
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    git("add", target["path"])
    git("commit", "-m", f"Add {config['name']} {version} from RobokopU24/ArtisanalConcords")
    return branch
