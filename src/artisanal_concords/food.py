"""Prediction logic for the food curations (``concords/food/*``).

Each ``predict_*`` function takes loaded sources and returns candidate rows; the curation's ``generate.py`` loads the
sources and writes the result with ``curation.write_predictions()``.

Only FoodOn classes under "food product" or "food material" are ever candidates (``FOOD_BRANCHES``). FoodOn's other
classes that share a food's name are organisms ("watermelon plant", a subclass of NCBITaxon:3654, with exact synonym
"watermelon"), plant or animal parts, processes and the like, which FoodOn itself doesn't classify as food.

``confidence`` on a prediction is a ranking score for the curator, not a probability. It puts the rows the guideline
(``concords/food/README.md``) most likely accepts first: FoodOn food-product classes, matched unambiguously, by
several tools. Accepted rows get their own confidence from the curator.
"""

import dataclasses
import re
from collections import defaultdict

from artisanal_concords.candidates import LOOSE_TOOL, lexical_candidates, loose_candidates
from artisanal_concords.curation import merge_candidates
from artisanal_concords.sources.foodb import FoodbFood
from artisanal_concords.sources.foodon import FoodOn
from artisanal_concords.sources.umls import UmlsConcepts
from artisanal_concords.sssom import Mapping

# FoodOn branches whose classes may be candidates (see the module docstring).
FOOD_BRANCHES = frozenset({"food_product", "food_material"})
# How much a candidate's FoodOn branch counts toward rank: a food product is the more specific food classification.
BRANCH_WEIGHT = {"food_product": 1.0, "food_material": 0.7}

# Rank factor for a candidate only the loose name key found: such matches are more often wrong ("milk chocolate" /
# "chocolate milk" share a key), so they come after exact matches of the same standing.
LOOSE_ONLY_WEIGHT = 0.6

FOODMAPR_TOOL = "FoodMapr"
TAXON_TOOL = "artisanal-taxon"
# FoodMapr doesn't document one method, so its rows say so.
UNSPECIFIED_MATCHING = "semapv:UnspecifiedMatching"
# FooDB food -> NCBITaxon (FooDB's own column) -> FoodOn class (FoodOn's in-taxon/derives-from axiom).
MAPPING_CHAINING = "semapv:MappingChaining"
# A taxon with more FoodOn food products than this ("apricot" -> raw, dried, jam, nectar, ...) says nothing about which
# one a FooDB food means, so its taxon-only candidates are dropped; it still boosts candidates other tools found.
MAX_TAXON_ONLY_CANDIDATES = 3


# Words that make a different product, dropped from foodon-umls predictions when only one side says them. FDA product
# labels (UMLS source MTHSPL) file a bare fruit name inside flavor concepts ("Grape" in "Grape Flavor"), so an
# exact-name match proposes the flavor for the fruit; extracts arrive the same way ("raspberry extract" for
# "raspberry (raw)"). A row where both sides say the word ("rum flavor" -> "Rum Flavor") is kept.
ONE_SIDED_WORDS = {
    "flavor": re.compile(r"\bflavou?r", re.IGNORECASE),
    "extract": re.compile(r"\bextract", re.IGNORECASE),
}


def one_sided_word(foodon_names: list[str], umls_label: str) -> str | None:
    """The first ``ONE_SIDED_WORDS`` word that the UMLS label or the FoodOn names say and the other side doesn't.

    The FoodOn side counts as saying a word if its label or any exact synonym does; the UMLS side is its preferred
    name.
    """
    for word, pattern in ONE_SIDED_WORDS.items():
        in_foodon = any(pattern.search(n) for n in foodon_names)
        if in_foodon != bool(pattern.search(umls_label)):
            return word
    return None


def food_names(foodon: FoodOn) -> list[tuple[str, str]]:
    """FoodOn's (curie, name) pairs restricted to classes in ``FOOD_BRANCHES``."""
    return [(c, name) for c, name in foodon.names if foodon.branch[c] in FOOD_BRANCHES]


def _rank(branch: str, n_partners: int, tools: str) -> float:
    """Ranking score in (0, 1]: branch weight, discounted for ambiguity and for a loose-only match, raised for
    agreement between tools (``tools`` is a row's ``mapping_tool``, tools joined by ``+``)."""
    n_tools = len(tools.split("+"))
    ambiguity = 1.0 / n_partners
    agreement = min(1.0, 0.6 + 0.2 * n_tools)
    loose_only = LOOSE_ONLY_WEIGHT if tools == LOOSE_TOOL else 1.0
    return round(BRANCH_WEIGHT[branch] * ambiguity * agreement * loose_only, 3)


def _partner_counts(rows: list[Mapping]) -> tuple[dict[str, int], dict[str, int]]:
    by_subject, by_object = defaultdict(int), defaultdict(int)
    for m in rows:
        by_subject[m.subject_id] += 1
        by_object[m.object_id] += 1
    return by_subject, by_object


def predict_foodon_umls(foodon: FoodOn, umls: UmlsConcepts) -> tuple[list[Mapping], list[Mapping]]:
    """FoodOn class (subject) -> UMLS food concept (object), by name. Returns ``(kept, dropped)``.

    Candidates come from the exact name key and, for pairs it misses, the loose key (``candidates.loose_key``); each
    row's ``mapping_tool`` says which. UMLS names include every English atom of the concept, so a match through its
    MeSH or NCIt name counts. The object label is the concept's UMLS preferred name. Rows where a flavor or extract
    word is on one side only (``one_sided_word()``) are dropped, with the word in their comment, so a generator can
    list them.
    """
    names = food_names(foodon)
    names_by_class = defaultdict(list)
    for c, name in names:
        names_by_class[c].append(name)

    kept, dropped = [], []
    candidates = lexical_candidates(names, umls.names, foodon.labels, umls.labels)
    candidates += loose_candidates(names, umls.names, foodon.labels, umls.labels)
    for m in candidates:
        word = one_sided_word(names_by_class[m.subject_id], m.object_label)
        if word:
            dropped.append(dataclasses.replace(m, comment=f"dropped: '{word}' on one side only"))
        else:
            kept.append(m)

    by_subject, by_object = _partner_counts(kept)
    ranked = []
    for m in kept:
        branch = foodon.branch[m.subject_id]
        n_objects, n_subjects = by_subject[m.subject_id], by_object[m.object_id]
        ranked.append(
            dataclasses.replace(
                m,
                confidence=_rank(branch, max(n_objects, n_subjects), m.mapping_tool),
                comment=(
                    f"subject matches {n_objects} object(s); object matches {n_subjects} subject(s); "
                    f"FoodOn branch: {branch}" + ("; loose name match" if m.mapping_tool == LOOSE_TOOL else "")
                ),
            )
        )
    return ranked, dropped


def predict_foodb_foodon(
    foods: list[FoodbFood], foodmapr_pairs: list[tuple[str, str]], foodon: FoodOn
) -> list[Mapping]:
    """FooDB food (subject) -> FoodOn class (object), from three tools merged into one row per pair.

    - FoodMapr's existing mappings;
    - exact normalized name match of the FooDB name and scientific name against FoodOn labels and exact synonyms;
    - loose name match (``candidates.loose_key``) of the same names, for pairs the exact key misses;
    - taxon chaining: the FooDB food's NCBITaxon to FoodOn food-product classes that FoodOn ties to that taxon.

    FoodMapr pairs pointing at a FoodOn class not loaded (deprecated, or a mirror class) or outside ``FOOD_BRANCHES``
    are dropped.
    """
    labels = {food.curie: food.name for food in foods}
    known = set(labels)

    foodmapr = [
        Mapping(
            subject_id=subject,
            predicate_id="skos:exactMatch",
            object_id=obj,
            mapping_justification=UNSPECIFIED_MATCHING,
            subject_label=labels.get(subject, ""),
            object_label=foodon.labels[obj],
            mapping_tool=FOODMAPR_TOOL,
        )
        for subject, obj in foodmapr_pairs
        if obj in foodon.labels and foodon.branch[obj] in FOOD_BRANCHES and subject in known
    ]

    foodb_names = [(f.curie, f.name) for f in foods if f.name]
    foodb_names += [(f.curie, f.name_scientific) for f in foods if f.name_scientific]
    lexical = [
        dataclasses.replace(m, comment="")
        for m in lexical_candidates(foodb_names, food_names(foodon), labels, foodon.labels)
    ]
    loose = [
        dataclasses.replace(m, comment="")
        for m in loose_candidates(foodb_names, food_names(foodon), labels, foodon.labels)
    ]

    products_by_taxon = defaultdict(set)
    for c, taxa in foodon.taxa.items():
        if foodon.branch[c] == "food_product":
            for taxon in taxa:
                products_by_taxon[taxon].add(c)
    taxon = [
        Mapping(
            subject_id=food.curie,
            predicate_id="skos:exactMatch",
            object_id=obj,
            mapping_justification=MAPPING_CHAINING,
            subject_label=food.name,
            object_label=foodon.labels[obj],
            mapping_tool=TAXON_TOOL,
            comment=f"via {food.ncbi_taxon}",
        )
        for food in foods
        if food.ncbi_taxon
        for obj in sorted(products_by_taxon.get(food.ncbi_taxon, ()))
    ]

    merged = merge_candidates(foodmapr, lexical, loose, taxon)
    taxon_only_count = defaultdict(int)
    for m in merged:
        if m.mapping_tool == TAXON_TOOL:
            taxon_only_count[m.subject_id] += 1
    merged = [
        m for m in merged if m.mapping_tool != TAXON_TOOL or taxon_only_count[m.subject_id] <= MAX_TAXON_ONLY_CANDIDATES
    ]

    by_subject, by_object = _partner_counts(merged)
    ranked = []
    for m in merged:
        branch = foodon.branch[m.object_id]
        n_partners = max(by_subject[m.subject_id], by_object[m.object_id])
        note = (
            f"tools: {m.mapping_tool}; subject has {by_subject[m.subject_id]} candidate(s); "
            f"object has {by_object[m.object_id]}; FoodOn branch: {branch}"
        )
        ranked.append(
            dataclasses.replace(
                m,
                confidence=_rank(branch, n_partners, m.mapping_tool),
                comment=f"{note}; {m.comment}" if m.comment else note,
            )
        )
    return ranked
