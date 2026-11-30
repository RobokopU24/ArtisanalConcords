"""Load UMLS concepts of chosen semantic types from a local Metathesaurus (MRCONSO.RRF, MRSTY.RRF).

UMLS content is licensed, and some of its source vocabularies (SNOMED CT, the drug compendia) may not be
redistributed. This repo is public, so committed files carry CUIs freely but a UMLS *string* only when it comes from a
source with restriction level 0 (MRCONSO's SRL column), other than the excluded ones below: ``open_labels`` holds
those. Matching still uses every
English string, locally; ``restricted_only`` lists the CUIs with no level-0 string, so a generator can warn that their
rows will carry no label.
"""

from dataclasses import dataclass, field
from pathlib import Path

# MRCONSO.RRF column positions (https://www.ncbi.nlm.nih.gov/books/NBK9685/table/ch03.T.concept_names_and_sources_file_mr/).
CUI, LAT, TS, ISPREF, SAB, STR, SRL, SUPPRESS = 0, 1, 2, 6, 11, 14, 15, 16

# Level-0 sources whose strings are still not used as committed labels. MTH (NLM's own preferred names) is level 0,
# but an MTH name is often a restricted source's string copied verbatim: C0452777's MTH name is SNOMED CT's
# "Emmental cheese (substance)".
OPEN_LABEL_EXCLUDED_SABS = frozenset({"MTH"})


@dataclass
class UmlsConcepts:
    """UMLS concepts of the requested semantic types."""

    cuis: set[str] = field(default_factory=set)
    names: list[tuple[str, str]] = field(default_factory=list)  # (UMLS:CUI, string), every English atom
    open_labels: dict[str, str] = field(default_factory=dict)  # UMLS:CUI -> a level-0 string
    all_labels: dict[str, str] = field(default_factory=dict)  # UMLS:CUI -> preferred string, any source; local only
    restricted_only: set[str] = field(default_factory=set)  # UMLS:CUIs with no level-0 string


def load_umls(meta_dir: str | Path, semantic_types: tuple[str, ...]) -> UmlsConcepts:
    """Load English, unsuppressed strings for every CUI carrying one of ``semantic_types`` (e.g. ``("T168",)``).

    ``open_labels`` prefers a level-0 atom that is the concept's preferred term (TS=P, ISPREF=Y), else the first
    level-0 atom seen. Raises FileNotFoundError if either file is missing.
    """
    meta_dir = Path(meta_dir)
    wanted = set(semantic_types)
    concepts = UmlsConcepts()
    with open(meta_dir / "MRSTY.RRF", encoding="utf-8") as f:
        for line in f:
            cols = line.split("|")
            if cols[1] in wanted:
                concepts.cuis.add(f"UMLS:{cols[0]}")

    open_rank: dict[str, int] = {}
    any_rank: dict[str, int] = {}
    names: set[tuple[str, str]] = set()
    with open(meta_dir / "MRCONSO.RRF", encoding="utf-8") as f:
        for line in f:
            cols = line.split("|")
            cui = f"UMLS:{cols[CUI]}"
            if cui not in concepts.cuis or cols[LAT] != "ENG" or cols[SUPPRESS] != "N":
                continue
            names.add((cui, cols[STR]))
            rank = 0 if (cols[TS] == "P" and cols[ISPREF] == "Y") else 1
            if rank < any_rank.get(cui, 2):
                any_rank[cui] = rank
                concepts.all_labels[cui] = cols[STR]
            if cols[SRL] == "0" and cols[SAB] not in OPEN_LABEL_EXCLUDED_SABS and rank < open_rank.get(cui, 2):
                open_rank[cui] = rank
                concepts.open_labels[cui] = cols[STR]

    concepts.names = sorted(names)
    concepts.restricted_only = {c for c in concepts.cuis if c not in concepts.open_labels}
    return concepts
