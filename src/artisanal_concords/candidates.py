"""Generate lexical candidate mappings for a person to review.

Candidates come out as ``skos:exactMatch`` rows justified ``semapv:LexicalMatching``, so ``checks.released()`` never
passes them to Babel until a reviewer changes the justification to ``semapv:ManualMappingCuration``.

Name matching is often ambiguous: FoodOn, for example, gives "apricot" to the tree, the fruit and the raw fruit. Rather
than pick one, every match is emitted and each row's ``comment`` says how many partners the subject and the object
each have, so the reviewer sees the ambiguity on the row they are deciding.
"""

import re
from collections import defaultdict
from collections.abc import Iterable
from collections.abc import Mapping as MappingType

from artisanal_concords.sssom import Mapping

LEXICAL_MATCHING = "semapv:LexicalMatching"
LEXICAL_TOOL = "artisanal-lexical"

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_name(name: str) -> str:
    """Case-fold and collapse whitespace: the comparison key for an exact name match."""
    return _WHITESPACE_RE.sub(" ", name).strip().casefold()


def lexical_candidates(
    subject_names: Iterable[tuple[str, str]],
    object_names: Iterable[tuple[str, str]],
    subject_labels: MappingType[str, str] | None = None,
    object_labels: MappingType[str, str] | None = None,
    mapping_tool: str = LEXICAL_TOOL,
) -> list[Mapping]:
    """Return one candidate per (subject, object) pair that share a normalized name.

    ``subject_names`` and ``object_names`` are ``(curie, name)`` pairs and may hold several names per CURIE (a label
    and its synonyms). ``*_labels`` give the label written on each row. A pair that matches on several names is
    emitted once, with the first matching name (in sorted order) as ``match_string``.
    """
    subject_labels = subject_labels or {}
    object_labels = object_labels or {}

    objects_by_name = defaultdict(set)
    for curie, name in object_names:
        if key := normalize_name(name):
            objects_by_name[key].add(curie)

    pairs: dict[tuple[str, str], str] = {}
    for curie, name in subject_names:
        key = normalize_name(name)
        for obj in objects_by_name.get(key, ()):
            pair = (curie, obj)
            if pair not in pairs or key < pairs[pair]:
                pairs[pair] = key

    n_objects, n_subjects = defaultdict(int), defaultdict(int)
    for subj, obj in pairs:
        n_objects[subj] += 1
        n_subjects[obj] += 1

    return [
        Mapping(
            subject_id=subj,
            predicate_id="skos:exactMatch",
            object_id=obj,
            mapping_justification=LEXICAL_MATCHING,
            subject_label=subject_labels.get(subj, ""),
            object_label=object_labels.get(obj, ""),
            match_string=key,
            mapping_tool=mapping_tool,
            comment=f"subject matches {n_objects[subj]} object(s); object matches {n_subjects[obj]} subject(s)",
        )
        for (subj, obj), key in sorted(pairs.items())
    ]
