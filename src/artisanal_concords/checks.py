"""Checks every mapping set must pass, and the rule for which rows are released to Babel.

Each ``check_*`` function returns a list of human-readable problems (empty when the set passes), so a caller can
report them all at once rather than stopping at the first. ``check_mapping_set()`` runs every blocking check;
``multi_partner_groups()`` reports, without blocking, identifiers accepted with more than one partner.

Babel merges released rows transitively with ``glom()``, so the rules here are stricter than SSSOM's:

- Only reviewed ``skos:exactMatch`` rows are released (``released()``). Lexical or predicted candidates may sit in the
  same file for review, but never reach a build. Babel's earlier MP work loaded ``closeMatch``/``relatedMatch`` rows
  with a confidence cut-off and merged "accessory spleen" with "Polysplenia" (Babel ``docs/sources/MP/mappings.md``).
- Released rows need not be 1:1, but every identifier with more than one partner is reported. Sources have genuine
  duplicates (UMLS has two "papaya" concepts), so 1:1 can't be enforced; but Babel merges transitively, so each group
  is a merge Babel should see, and Babel's own unique-prefix rules decide what to do with it.
- Released rows must name who curated them, so a wrong mapping can be traced and fixed here rather than in Babel.
"""

from collections import Counter, defaultdict
from collections.abc import Iterable

from artisanal_concords.curies import curie_format_problem, prefix_of
from artisanal_concords.sssom import REQUIRED_METADATA, Mapping

# The only predicate Babel treats as an equivalence.
EXACT_MATCH = "skos:exactMatch"

# SEMAPV justifications that mean a person reviewed the row. Lexical and predicted matches are candidates only.
REVIEWED_JUSTIFICATIONS = frozenset({"semapv:ManualMappingCuration"})


def released(mappings: Iterable[Mapping]) -> list[Mapping]:
    """Return the rows Babel may use: ``skos:exactMatch`` with a manual-curation justification, and not negated.

    A row with ``predicate_modifier: Not`` is a recorded rejection ("these are *not* the same"), which SSSOM Curator
    writes to ``negative.sssom.tsv`` with the same predicate and justification as an acceptance.
    """
    return [
        m
        for m in mappings
        if m.predicate_id == EXACT_MATCH
        and m.mapping_justification in REVIEWED_JUSTIFICATIONS
        and m.predicate_modifier != "Not"
    ]


def check_metadata(metadata: dict) -> list[str]:
    """Problems with the metadata block: a required key missing or empty."""
    return [f"metadata: missing {key}" for key in REQUIRED_METADATA if not metadata.get(key)]


def check_curies(mappings: Iterable[Mapping]) -> list[str]:
    """Problems with malformed subject or object CURIEs (Babel's ``curie_format_problem()`` rule)."""
    problems = []
    for m in mappings:
        for role, curie in (("subject", m.subject_id), ("object", m.object_id)):
            if problem := curie_format_problem(curie):
                problems.append(f"{role} {curie!r}: {problem}")
    return problems


def check_curie_map(metadata: dict, mappings: Iterable[Mapping]) -> list[str]:
    """Problems with prefixes used in the table but not declared in the metadata's ``curie_map``.

    SSSOM's own prefixes (skos, semapv, ...) are added on write, so only subject and object prefixes are checked.
    """
    declared = set((metadata.get("curie_map") or {}).keys())
    used = {prefix_of(c) for m in mappings for c in (m.subject_id, m.object_id)}
    return [f"curie_map: prefix {p!r} is used but not declared" for p in sorted(used - declared)]


def check_duplicates(mappings: Iterable[Mapping]) -> list[str]:
    """Problems with the same (subject, predicate, object) appearing more than once."""
    counts = Counter((m.subject_id, m.predicate_id, m.object_id) for m in mappings)
    return [f"duplicate row {s} {p} {o} ({n} times)" for (s, p, o), n in sorted(counts.items()) if n > 1]


def multi_partner_groups(mappings: Iterable[Mapping]) -> list[tuple[str, str, list[str]]]:
    """Identifiers that released rows give more than one partner, as ``(side, curie, sorted partners)``.

    ``side`` is ``"subject"`` or ``"object"``. Sorted by side then CURIE. Not a blocking check: see the module
    docstring.
    """
    by_subject, by_object = defaultdict(set), defaultdict(set)
    for m in released(mappings):
        by_subject[m.subject_id].add(m.object_id)
        by_object[m.object_id].add(m.subject_id)
    groups = [("subject", s, sorted(o)) for s, o in by_subject.items() if len(o) > 1]
    groups += [("object", o, sorted(s)) for o, s in by_object.items() if len(s) > 1]
    return sorted(groups)


def check_reviewers(mappings: Iterable[Mapping]) -> list[str]:
    """Problems with released rows that name no author or reviewer."""
    return [
        f"released row {m.subject_id} {m.object_id} names no author_id or reviewer_id"
        for m in released(mappings)
        if not (m.author_id or m.reviewer_id)
    ]


def check_scope(
    mappings: Iterable[Mapping], subject_prefixes: Iterable[str] | None, object_prefixes: Iterable[str] | None
) -> list[str]:
    """Problems with subjects or objects whose prefix is outside the set's declared scope.

    A set states which prefixes it covers so that it cannot quietly reach into vocabularies another Babel pipeline
    owns. ``None`` means that side is not restricted.
    """
    problems = []
    for role, allowed, attr in (
        ("subject", subject_prefixes, "subject_id"),
        ("object", object_prefixes, "object_id"),
    ):
        if allowed is None:
            continue
        allowed = set(allowed)
        outside = Counter(prefix_of(getattr(m, attr)) for m in mappings if prefix_of(getattr(m, attr)) not in allowed)
        problems += [f"{role} prefix {p!r} is outside the set's scope ({n} rows)" for p, n in sorted(outside.items())]
    return problems


def check_mapping_set(
    metadata: dict,
    mappings: list[Mapping],
    subject_prefixes: Iterable[str] | None = None,
    object_prefixes: Iterable[str] | None = None,
) -> list[str]:
    """Run every blocking check and return all problems found."""
    return (
        check_metadata(metadata)
        + check_curies(mappings)
        + check_curie_map(metadata, mappings)
        + check_duplicates(mappings)
        + check_reviewers(mappings)
        + check_scope(mappings, subject_prefixes, object_prefixes)
    )
