"""Load FooDB foods from FooDB's CSV download (``Food.csv``), and the FoodMapr FooDB->FoodOn mappings.

FooDB's download server refuses scripted requests, so ``Food.csv`` is downloaded by hand from https://foodb.ca/downloads
(the CSV archive) and its path passed to the generator. Despite its name, foodb_2020_04_07_csv.tar.gz is an
uncompressed tar; it unpacks to ~30 CSVs, of which only Food.csv is used.

FooDB foods are identified in Babel as ``foodb.food:FOODnnnnn`` (the public_id column), the prefix the Biolink Model
registers for ``biolink:Food``.

FoodMapr is the Protégé group's FooDB->FoodOn mapper; its output was given to Babel by the SPOKE project and committed
as ``input_data/foodb-output.json`` (NCATSTranslator/Babel#533). It is automated and has known errors, so it is one
prediction tool here, never a source of accepted rows.
"""

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

FOODB_PREFIX = "foodb.food"
REQUIRED_COLUMNS = ("public_id", "name", "name_scientific", "ncbi_taxonomy_id")

# The Babel commit that added foodb-output.json; pinned so predictions don't change under us.
FOODMAPR_URL = (
    "https://raw.githubusercontent.com/NCATSTranslator/Babel/"
    "6ee05dc4baa1f3e50da47b64ebe96d61aba3a392/input_data/foodb-output.json"
)

_FOODON_RE = re.compile(r"foodon_(\d+)$", re.IGNORECASE)


@dataclass(frozen=True)
class FoodbFood:
    """One FooDB food."""

    curie: str
    name: str
    name_scientific: str
    ncbi_taxon: str  # "NCBITaxon:nnnn", or "" when FooDB gives none


def load_foodb_foods(food_csv: str | Path) -> list[FoodbFood]:
    """Read FooDB's Food.csv. Raises ValueError if a required column is missing."""
    with open(food_csv, encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{food_csv}: missing column(s) {', '.join(missing)}")
        foods = []
        for row in reader:
            taxon = (row["ncbi_taxonomy_id"] or "").strip()
            foods.append(
                FoodbFood(
                    curie=f"{FOODB_PREFIX}:{row['public_id'].strip()}",
                    name=(row["name"] or "").strip(),
                    name_scientific=(row["name_scientific"] or "").strip(),
                    ncbi_taxon=f"NCBITaxon:{taxon}" if taxon and taxon != "NULL" else "",
                )
            )
    return sorted(foods, key=lambda food: food.curie)


def load_foodmapr(json_path: str | Path) -> list[tuple[str, str]]:
    """Return FoodMapr's (foodb.food CURIE, FOODON CURIE) pairs.

    Its ``mapping_output`` maps ``"<FooDB name>:<FOOD id>"`` to ``"<FoodOn label>:<FOODON_id>"``, to a list of those,
    or to ``""`` (no mapping). The FoodOn id's case varies (``foodon_03301441``); it is normalized to ``FOODON:``.
    """
    data = json.loads(Path(json_path).read_text(encoding="utf-8"))
    pairs = set()
    for key, value in data["mapping_output"].items():
        foodb_id = key.rsplit(":", 1)[1]
        for target in value if isinstance(value, list) else [value]:
            match = _FOODON_RE.search(target or "")
            if match:
                pairs.add((f"{FOODB_PREFIX}:{foodb_id}", f"FOODON:{match.group(1)}"))
    return sorted(pairs)
