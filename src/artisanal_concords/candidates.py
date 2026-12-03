"""Generate lexical candidate mappings for a person to review.

Candidates come out as ``skos:exactMatch`` rows justified ``semapv:LexicalMatching``, so ``checks.released()`` never
passes them to Babel until a reviewer changes the justification to ``semapv:ManualMappingCuration``.

Name matching is often ambiguous: FoodOn, for example, gives "apricot" to the tree, the fruit and the raw fruit. Rather
than pick one, every match is emitted and each row's ``comment`` says how many partners the subject and the object
each have, so the reviewer sees the ambiguity on the row they are deciding.

Two keys: ``normalize_name()`` for an exact match, and the looser ``loose_key()``, which also ignores word order,
plurals, punctuation and filler words. The loose key was taken from a blind re-curation of the food sets, which found
good matches the exact key can't reach ("haddock food product" for UMLS "Haddock (substance)", "naan" for "Naan
bread", "fruit (fresh)" for "Fresh fruit"): 230 UMLS food concepts and 64 FooDB foods that exact matching never
proposed. ``loose_candidates()`` returns only the pairs exact matching doesn't already find.
"""

import re
from collections import defaultdict
from collections.abc import Callable, Iterable
from collections.abc import Mapping as MappingType

from artisanal_concords.sssom import Mapping

LEXICAL_MATCHING = "semapv:LexicalMatching"
LEXICAL_TOOL = "artisanal-lexical"
LOOSE_TOOL = "artisanal-loose"

# Words the loose key drops: they qualify or categorize a name without changing what it names often enough to block a
# candidate ("haddock food product" / "Haddock (substance)" / "Haddock - dietary"). "raw" is here so raw-form classes
# are proposed; whether one matches is the curator's call.
LOOSE_STOP_WORDS = frozenset(
    {"raw", "food", "product", "dietary", "substance", "nos", "unspecified", "the", "of", "and"}
)
# A loose key shorter than this ("oat" survives, "x" doesn't) matches too much to be a candidate.
LOOSE_MIN_KEY_LENGTH = 3
_NON_ALNUM_RE = re.compile(r"[^a-z0-9 ]")

_WHITESPACE_RE = re.compile(r"\s+")


def normalize_name(name: str) -> str:
    """Case-fold and collapse whitespace: the comparison key for an exact name match."""
    return _WHITESPACE_RE.sub(" ", name).strip().casefold()


def _singular(word: str) -> str:
    """A crude English singular: berries -> berry, tomatoes -> tomato, oats -> oat; "grass" and short words stay."""
    if word.endswith("ies") and len(word) > 4:
        return word[:-3] + "y"
    if word.endswith("oes") and len(word) > 4:
        return word[:-2]
    if word.endswith("s") and not word.endswith("ss") and len(word) > 3:
        return word[:-1]
    return word


def loose_key(name: str) -> str:
    """The loose comparison key: case-folded, punctuation removed, ``LOOSE_STOP_WORDS`` dropped, each word made
    singular, and the words sorted, so "Fresh fruit" and "fruit (fresh)" share a key. Empty when nothing useful is left
    (fewer than ``LOOSE_MIN_KEY_LENGTH`` characters)."""
    words = _NON_ALNUM_RE.sub(" ", normalize_name(name)).split()
    key = " ".join(sorted(_singular(w) for w in words if w not in LOOSE_STOP_WORDS))
    return key if len(key) >= LOOSE_MIN_KEY_LENGTH else ""


def lexical_candidates(
    subject_names: Iterable[tuple[str, str]],
    object_names: Iterable[tuple[str, str]],
    subject_labels: MappingType[str, str] | None = None,
    object_labels: MappingType[str, str] | None = None,
    mapping_tool: str = LEXICAL_TOOL,
    key: Callable[[str], str] = normalize_name,
) -> list[Mapping]:
    """Return one candidate per (subject, object) pair whose names share a ``key`` (default: the exact key).

    ``subject_names`` and ``object_names`` are ``(curie, name)`` pairs and may hold several names per CURIE (a label
    and its synonyms). ``*_labels`` give the label written on each row. A pair that matches on several names is
    emitted once, with the first matching key (in sorted order) as ``match_string``.
    """
    subject_labels = subject_labels or {}
    object_labels = object_labels or {}

    objects_by_name = defaultdict(set)
    for curie, name in object_names:
        if k := key(name):
            objects_by_name[k].add(curie)

    pairs: dict[tuple[str, str], str] = {}
    for curie, name in subject_names:
        k = key(name)
        if not k:
            continue
        for obj in objects_by_name.get(k, ()):
            pair = (curie, obj)
            if pair not in pairs or k < pairs[pair]:
                pairs[pair] = k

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


def loose_candidates(
    subject_names: Iterable[tuple[str, str]],
    object_names: Iterable[tuple[str, str]],
    subject_labels: MappingType[str, str] | None = None,
    object_labels: MappingType[str, str] | None = None,
) -> list[Mapping]:
    """Candidates whose names share a ``loose_key()`` but no exact key, tagged ``LOOSE_TOOL``.

    The ambiguity counts in each row's comment are among the loose-only pairs.
    """
    subject_names, object_names = list(subject_names), list(object_names)
    exact = {(m.subject_id, m.object_id) for m in lexical_candidates(subject_names, object_names)}
    rows = lexical_candidates(subject_names, object_names, subject_labels, object_labels, LOOSE_TOOL, loose_key)
    rows = [m for m in rows if (m.subject_id, m.object_id) not in exact]
    n_objects, n_subjects = defaultdict(int), defaultdict(int)
    for m in rows:
        n_objects[m.subject_id] += 1
        n_subjects[m.object_id] += 1
    return [
        Mapping(
            subject_id=m.subject_id,
            predicate_id=m.predicate_id,
            object_id=m.object_id,
            mapping_justification=m.mapping_justification,
            subject_label=m.subject_label,
            object_label=m.object_label,
            match_string=m.match_string,
            mapping_tool=m.mapping_tool,
            comment=(
                f"subject matches {n_objects[m.subject_id]} object(s); object matches {n_subjects[m.object_id]} "
                "subject(s)"
            ),
        )
        for m in rows
    ]
