"""Read and write SSSOM/TSV mapping sets.

An SSSOM/TSV file is a YAML metadata block, each line prefixed with ``#``, followed by a tab-separated table with a
header row (https://mapping-commons.github.io/sssom/spec-formats-tsv/). This module handles that format directly
rather than through sssom-py, which pulls in pandas and LinkML for what is, here, a small table; the tests check that
sssom-py reads what this module writes.

Rows are ``Mapping`` records. The columns Babel and the checks rely on are fields; any other SSSOM column is kept,
in order, in ``extra`` so a file round-trips without loss. Multi-valued columns (``author_id``, ``reviewer_id``) are
kept as SSSOM writes them, ``|``-separated.
"""

import csv
import io
from dataclasses import dataclass, field, fields
from pathlib import Path

import yaml

# The columns every row must have (SSSOM's required slots).
REQUIRED_COLUMNS = ("subject_id", "predicate_id", "object_id", "mapping_justification")

# Metadata keys a mapping set released from this repo must carry: an id to cite it by, a license for reuse, and a
# curie_map so every prefix in the table can be expanded.
REQUIRED_METADATA = ("mapping_set_id", "license", "curie_map")

# Row slots that SSSOM lets a file state once in its metadata instead of on every row ("propagatable" slots), which
# a reader must copy back onto rows that leave them empty. SSSOM Curator's lint moves a column that is the same on
# every row into the metadata this way (mapping_tool on predictions). Only the ones Mapping has a field for are listed.
PROPAGATED_SLOTS = ("mapping_tool",)

# Prefixes SSSOM itself uses in predicate and justification columns. Added to every written curie_map so a set's
# author does not have to declare them.
BUILTIN_PREFIXES = {
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "semapv": "https://w3id.org/semapv/vocab/",
    "owl": "http://www.w3.org/2002/07/owl#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "orcid": "https://orcid.org/",
}


@dataclass(frozen=True)
class Mapping:
    """One SSSOM row."""

    subject_id: str
    predicate_id: str
    object_id: str
    mapping_justification: str
    subject_label: str = ""
    object_label: str = ""
    author_id: str = ""
    reviewer_id: str = ""
    confidence: float | None = None
    match_string: str = ""
    mapping_tool: str = ""
    predicate_modifier: str = ""
    comment: str = ""
    extra: tuple[tuple[str, str], ...] = field(default=())


# Column order for writing: required first, then the optional fields above, then any extras in first-seen order.
_FIELD_COLUMNS = tuple(f.name for f in fields(Mapping) if f.name != "extra")
_COLUMN_ORDER = (
    "subject_id",
    "subject_label",
    "predicate_id",
    "predicate_modifier",
    "object_id",
    "object_label",
    "mapping_justification",
    "author_id",
    "reviewer_id",
    "confidence",
    "match_string",
    "mapping_tool",
    "comment",
)
assert set(_COLUMN_ORDER) == set(_FIELD_COLUMNS)


def read_sssom(path: str | Path) -> tuple[dict, list[Mapping]]:
    """Read an SSSOM/TSV file into ``(metadata, mappings)``.

    Raises ValueError when the metadata block is not a YAML mapping, a required column is missing, or a required
    cell is empty, naming the file and row.
    """
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    meta_lines, table_lines = [], []
    for line in text.splitlines(keepends=True):
        if not table_lines and line.startswith("#"):
            meta_lines.append(line[1:])
        else:
            table_lines.append(line)

    metadata = yaml.safe_load("".join(meta_lines)) if meta_lines else {}
    if metadata is None:
        metadata = {}
    if not isinstance(metadata, dict):
        raise ValueError(f"{path}: SSSOM metadata block is not a YAML mapping")

    if not "".join(table_lines).strip():
        # A metadata block with no table is an empty mapping set; SSSOM Curator's lint writes one for an empty file.
        return metadata, []
    reader = csv.DictReader(io.StringIO("".join(table_lines)), delimiter="\t")
    columns = reader.fieldnames or []
    missing = [c for c in REQUIRED_COLUMNS if c not in columns]
    if missing:
        raise ValueError(f"{path}: missing required column(s) {', '.join(missing)}")
    extra_columns = [c for c in columns if c not in _FIELD_COLUMNS]

    mappings = []
    for line_no, row in enumerate(reader, start=2 + len(meta_lines)):
        empty = [c for c in REQUIRED_COLUMNS if not (row.get(c) or "").strip()]
        if empty:
            raise ValueError(f"{path}:{line_no}: empty required cell(s) {', '.join(empty)}")
        known = {c: row.get(c) or "" for c in _FIELD_COLUMNS if c in row}
        for slot in PROPAGATED_SLOTS:
            if not known.get(slot) and metadata.get(slot):
                known[slot] = str(metadata[slot])
        confidence = known.pop("confidence", "")
        mappings.append(
            Mapping(
                **known,
                confidence=float(confidence) if confidence else None,
                extra=tuple((c, value) for c in extra_columns if (value := row.get(c) or "")),
            )
        )
    return metadata, mappings


def write_sssom(path: str | Path, metadata: dict, mappings: list[Mapping], sort: bool = True) -> None:
    """Write ``mappings`` as SSSOM/TSV with ``metadata`` as its header.

    Rows are sorted by (subject, object, predicate) so a re-run produces the same file and a diff shows only real
    changes; ``sort=False`` keeps the given order (for files another tool keeps in its own order). Only columns that
    some row fills are written, plus the required ones. The curie_map is extended with SSSOM's own prefixes
    (``BUILTIN_PREFIXES``) where the set does not already define them.
    """
    metadata = dict(metadata)
    metadata["curie_map"] = {**BUILTIN_PREFIXES, **(metadata.get("curie_map") or {})}

    extra_columns: list[str] = []
    for m in mappings:
        for name, _ in m.extra:
            if name not in extra_columns:
                extra_columns.append(name)
    used = {c for m in mappings for c in _COLUMN_ORDER if c in REQUIRED_COLUMNS or getattr(m, c) not in ("", None)}
    columns = [c for c in _COLUMN_ORDER if c in used or c in REQUIRED_COLUMNS] + extra_columns

    out = io.StringIO()
    for line in yaml.safe_dump(metadata, sort_keys=False, allow_unicode=True).splitlines():
        out.write(f"#{line}\n")
    writer = csv.writer(out, delimiter="\t", lineterminator="\n")
    writer.writerow(columns)
    ordered = sorted(mappings, key=lambda m: (m.subject_id, m.object_id, m.predicate_id)) if sort else mappings
    for m in ordered:
        extras = dict(m.extra)
        row = []
        for c in columns:
            value = extras.get(c, "") if c in extra_columns else getattr(m, c)
            row.append("" if value is None else str(value))
        writer.writerow(row)
    Path(path).write_text(out.getvalue(), encoding="utf-8")
