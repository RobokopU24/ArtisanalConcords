"""Load UMLS concepts of chosen semantic types from a local Metathesaurus (MRCONSO.RRF, MRSTY.RRF).

UMLS is licensed, so it is read from a local copy. Committed rows carry each concept's UMLS preferred name, whatever
source it comes from, as Babel's own published compendia and Node Normalization already do; this was a deliberate
choice, since curating without names was too slow (a label-free version left 279 of 1,124 foodon-umls rows blank).
"""

from dataclasses import dataclass, field
from pathlib import Path

# MRCONSO.RRF column positions (https://www.ncbi.nlm.nih.gov/books/NBK9685/table/ch03.T.concept_names_and_sources_file_mr/).
CUI, LAT, TS, STT, ISPREF, SAB, STR, SUPPRESS = 0, 1, 2, 4, 6, 11, 14, 16


@dataclass
class UmlsConcepts:
    """UMLS concepts of the requested semantic types."""

    cuis: set[str] = field(default_factory=set)
    names: list[tuple[str, str]] = field(default_factory=list)  # (UMLS:CUI, string), every English atom
    labels: dict[str, str] = field(default_factory=dict)  # UMLS:CUI -> the concept's English preferred name


def load_umls(meta_dir: str | Path, semantic_types: tuple[str, ...]) -> UmlsConcepts:
    """Load English, unsuppressed strings for every CUI carrying one of ``semantic_types`` (e.g. ``("T168",)``).

    A concept's label is its preferred name: the English atom that is preferred at every level (TS=P, STT=PF,
    ISPREF=Y), else the first English atom seen. Raises FileNotFoundError if either file is missing.
    """
    meta_dir = Path(meta_dir)
    wanted = set(semantic_types)
    concepts = UmlsConcepts()
    with open(meta_dir / "MRSTY.RRF", encoding="utf-8") as f:
        for line in f:
            cols = line.split("|")
            if cols[1] in wanted:
                concepts.cuis.add(f"UMLS:{cols[0]}")

    preferred: set[str] = set()
    names: set[tuple[str, str]] = set()
    with open(meta_dir / "MRCONSO.RRF", encoding="utf-8") as f:
        for line in f:
            cols = line.split("|")
            cui = f"UMLS:{cols[CUI]}"
            if cui not in concepts.cuis or cols[LAT] != "ENG" or cols[SUPPRESS] != "N":
                continue
            names.add((cui, cols[STR]))
            if cui in preferred:
                continue
            if cols[TS] == "P" and cols[STT] == "PF" and cols[ISPREF] == "Y":
                concepts.labels[cui] = cols[STR]
                preferred.add(cui)
            else:
                concepts.labels.setdefault(cui, cols[STR])

    concepts.names = sorted(names)
    return concepts
