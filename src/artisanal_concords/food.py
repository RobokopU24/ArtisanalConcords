"""Prediction logic for the food curations (``concords/food/*``).

Each ``predict_*`` function takes loaded sources and returns candidate rows; the curation's ``generate.py`` loads the
sources and writes the result with ``curation.write_predictions()``.

``confidence`` on a prediction is a ranking score for the curator, not a probability. It puts the rows the guideline
(``concords/food/README.md``) most likely accepts first: FoodOn food-product classes, matched unambiguously, by
several tools. Accepted rows get their own confidence from the curator.
"""

import dataclasses
from collections import defaultdict

from artisanal_concords.candidates import lexical_candidates
from artisanal_concords.curation import merge_candidates
from artisanal_concords.sources.foodb import FoodbFood
from artisanal_concords.sources.foodon import FoodOn
from artisanal_concords.sources.umls import UmlsConcepts
from artisanal_concords.sssom import Mapping

# How much a FoodOn class's branch counts toward rank. The guideline maps to food products; organisms and anatomy
# stay as predictions so a curator can still see (and reject) them.
BRANCH_WEIGHT = {"food_product": 1.0, "food_material": 0.7, "organism": 0.3, "anatomy": 0.3, "other": 0.3}

FOODMAPR_TOOL = "FoodMapr"
TAXON_TOOL = "artisanal-taxon"
# FoodMapr doesn't document one method, so its rows say so.
UNSPECIFIED_MATCHING = "semapv:UnspecifiedMatching"
# FooDB food -> NCBITaxon (FooDB's own column) -> FoodOn class (FoodOn's in-taxon/derives-from axiom).
MAPPING_CHAINING = "semapv:MappingChaining"
# A taxon with more FoodOn food products than this ("apricot" -> raw, dried, jam, nectar, ...) says nothing about which
# one a FooDB food means, so its taxon-only candidates are dropped; it still boosts candidates other tools found.
MAX_TAXON_ONLY_CANDIDATES = 3


def _rank(branch: str, n_partners: int, n_tools: int) -> float:
    """Ranking score in (0, 1]: branch weight, discounted for ambiguity, raised for agreement between tools."""
    ambiguity = 1.0 / n_partners
    agreement = min(1.0, 0.6 + 0.2 * n_tools)
    return round(BRANCH_WEIGHT[branch] * ambiguity * agreement, 3)


def _partner_counts(rows: list[Mapping]) -> tuple[dict[str, int], dict[str, int]]:
    by_subject, by_object = defaultdict(int), defaultdict(int)
    for m in rows:
        by_subject[m.subject_id] += 1
        by_object[m.object_id] += 1
    return by_subject, by_object


def predict_foodon_umls(foodon: FoodOn, umls: UmlsConcepts) -> list[Mapping]:
    """FoodOn class (subject) -> UMLS food concept (object), by exact normalized name.

    UMLS names include every English atom of the concept, so a match through its MeSH or NCIt name counts. The object
    label is a level-0 UMLS string or empty (``sources.umls``); the match string is FoodOn's own text, since an exact
    match is the same string on both sides.
    """
    rows = lexical_candidates(foodon.names, umls.names, foodon.labels, umls.open_labels)
    by_subject, by_object = _partner_counts(rows)
    ranked = []
    for m in rows:
        branch = foodon.branch[m.subject_id]
        ranked.append(
            dataclasses.replace(
                m,
                confidence=_rank(branch, max(by_subject[m.subject_id], by_object[m.object_id]), 1),
                comment=f"{m.comment}; FoodOn branch: {branch}",
            )
        )
    return ranked


def predict_foodb_foodon(
    foods: list[FoodbFood], foodmapr_pairs: list[tuple[str, str]], foodon: FoodOn
) -> list[Mapping]:
    """FooDB food (subject) -> FoodOn class (object), from three tools merged into one row per pair.

    - FoodMapr's existing mappings;
    - exact normalized name match of the FooDB name and scientific name against FoodOn labels and exact synonyms;
    - taxon chaining: the FooDB food's NCBITaxon to FoodOn food-product classes that FoodOn ties to that taxon.

    FoodMapr pairs pointing at a FoodOn class not loaded (deprecated, or a mirror class) are dropped.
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
        if obj in foodon.labels and subject in known
    ]

    foodb_names = [(f.curie, f.name) for f in foods if f.name]
    foodb_names += [(f.curie, f.name_scientific) for f in foods if f.name_scientific]
    lexical = [
        dataclasses.replace(m, comment="") for m in lexical_candidates(foodb_names, foodon.names, labels, foodon.labels)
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

    merged = merge_candidates(foodmapr, lexical, taxon)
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
                confidence=_rank(branch, n_partners, len(m.mapping_tool.split("+"))),
                comment=f"{note}; {m.comment}" if m.comment else note,
            )
        )
    return ranked
