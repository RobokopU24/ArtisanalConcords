"""Load FoodOn: names, the branch each class sits in, and its links to NCBITaxon.

FoodOn imports thousands of classes from other ontologies (NCBITaxon, CHEBI, UBERON, PO, ...); only classes with a
``FOODON_`` IRI are FoodOn's own, and only those are loaded as candidates. Two groups of FoodOn classes are left out:

- deprecated classes;
- mirrors of other agencies' product lists, recognizable by a label suffix ("(efsa foodex2)", "(gs1 gpc)"). They
  restate another vocabulary's codes rather than name foods FoodOn defines, and matching them only adds near-
  duplicate candidates (~5,400 classes in release 2026-09-20).

Each class's branch is a ranking signal for curators, not a filter: Babel maps a food concept to FoodOn's food
product class ("apricot"), not to the organism ("apricot tree") or a part.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path

import pyoxigraph as ox

OBO = "http://purl.obolibrary.org/obo/"
FOOD_PRODUCT = "FOODON:00001002"
FOOD_MATERIAL = "FOODON:00002403"
ANATOMY_ROOTS = ("UBERON:0001062", "PO:0025131")
# RO "in taxon" and "derives from": how FoodOn ties a class to the organism it is, or comes from.
TAXON_PROPERTIES = (OBO + "RO_0002162", OBO + "RO_0001000")
MIRROR_LABEL_SUFFIXES = ("(efsa foodex2)", "(gs1 gpc)")

BRANCHES = ("food_product", "food_material", "organism", "anatomy", "other")


@dataclass
class FoodOn:
    """FoodOn's live, non-mirror classes. ``names`` holds (curie, name) for each label and exact synonym."""

    labels: dict[str, str] = field(default_factory=dict)
    names: list[tuple[str, str]] = field(default_factory=list)
    branch: dict[str, str] = field(default_factory=dict)
    taxa: dict[str, set[str]] = field(default_factory=lambda: defaultdict(set))


def curie(iri: str) -> str:
    """``http://purl.obolibrary.org/obo/FOODON_03301701`` -> ``FOODON:03301701``; other IRIs unchanged."""
    if iri.startswith(OBO):
        return iri[len(OBO) :].replace("_", ":", 1)
    return iri


def _query(store: ox.Store, sparql: str):
    prefixes = (
        "PREFIX owl: <http://www.w3.org/2002/07/owl#>\n"
        "PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>\n"
        "PREFIX rdfs: <http://www.w3.org/2000/01/rdf-schema#>\n"
        "PREFIX oio: <http://www.geneontology.org/formats/oboInOwl#>\n"
    )
    return store.query(prefixes + sparql)


def load_foodon(owl_path: str | Path) -> FoodOn:
    """Load a FoodOn OWL (RDF/XML) release."""
    store = ox.Store()
    with open(owl_path, "rb") as f:
        store.bulk_load(f, ox.RdfFormat.RDF_XML, base_iri="http://purl.obolibrary.org/obo/foodon.owl")

    live = """?c a owl:Class . FILTER STRSTARTS(STR(?c), "http://purl.obolibrary.org/obo/FOODON_")
              FILTER NOT EXISTS { ?c owl:deprecated true }"""
    data = FoodOn()
    for row in _query(store, f"SELECT ?c ?l WHERE {{ {live} ?c rdfs:label ?l }}"):
        c, label = curie(row["c"].value), row["l"].value
        if label.strip().lower().endswith(MIRROR_LABEL_SUFFIXES):
            continue
        data.labels.setdefault(c, label)
    for c, label in data.labels.items():
        data.names.append((c, label))
    for row in _query(store, f"SELECT ?c ?s WHERE {{ {live} ?c oio:hasExactSynonym ?s }}"):
        c = curie(row["c"].value)
        if c in data.labels:
            data.names.append((c, row["s"].value))
    data.names.sort()

    parents: dict[str, set[str]] = defaultdict(set)
    for row in _query(store, "SELECT ?c ?p WHERE { ?c rdfs:subClassOf ?p FILTER(isIRI(?c) && isIRI(?p)) }"):
        parents[curie(row["c"].value)].add(curie(row["p"].value))

    for prop in TAXON_PROPERTIES:
        sparql = f"""SELECT ?c ?t WHERE {{ {live}
            {{ ?c rdfs:subClassOf ?r }} UNION {{ ?c owl:equivalentClass/owl:intersectionOf/rdf:rest*/rdf:first ?r }}
            ?r owl:onProperty <{prop}> ; owl:someValuesFrom ?t .
            FILTER STRSTARTS(STR(?t), "http://purl.obolibrary.org/obo/NCBITaxon_") }}"""
        for row in _query(store, sparql):
            c = curie(row["c"].value)
            if c in data.labels:
                data.taxa[c].add(curie(row["t"].value))

    for c in data.labels:
        data.branch[c] = classify(c, ancestors(c, parents), c in data.taxa)
    return data


def ancestors(node: str, parents: dict[str, set[str]]) -> set[str]:
    """All named superclasses of ``node`` (transitive), not including ``node``."""
    seen: set[str] = set()
    stack = [node]
    while stack:
        for p in parents.get(stack.pop(), ()):
            if p not in seen:
                seen.add(p)
                stack.append(p)
    return seen


def classify(node: str, node_ancestors: set[str], has_taxon_link: bool) -> str:
    """The branch a class sits in, checked in order: food product, food material, organism, anatomy, other.

    Only the two food branches are ever prediction candidates (``artisanal_concords.food.FOOD_BRANCHES``); the others
    describe where the rest of FoodOn sits. A class is an organism only if it sits under NCBITaxon ("watermelon
    plant" is a subclass of NCBITaxon:3654). A taxon link alone ("in taxon", "derives from") doesn't make one:
    "beef liver" and "coconut" carry one but are parts and materials. ``has_taxon_link`` is kept for callers but no
    longer decides the branch.
    """
    if FOOD_PRODUCT in node_ancestors or node == FOOD_PRODUCT:
        return "food_product"
    if FOOD_MATERIAL in node_ancestors or node == FOOD_MATERIAL:
        return "food_material"
    if any(a.startswith("NCBITaxon:") for a in node_ancestors):
        return "organism"
    if any(root in node_ancestors for root in ANATOMY_ROOTS):
        return "anatomy"
    return "other"
