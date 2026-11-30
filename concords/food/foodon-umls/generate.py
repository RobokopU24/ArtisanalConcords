"""Write predictions.sssom.tsv for foodon-umls: FoodOn classes to UMLS food concepts (T168).

    uv run python concords/food/foodon-umls/generate.py --umls-meta /path/to/2026AA/META

UMLS is licensed, so it is read from a local Metathesaurus. Committed rows carry CUIs, and a UMLS label only when a
source with restriction level 0 supplies one. CUIs without such a label are listed as a warning, and a local review
file with every row's full UMLS name is written to ``local/`` (gitignored).
"""

import argparse
import csv
import logging
from pathlib import Path

import yaml

from artisanal_concords.curation import write_predictions
from artisanal_concords.food import predict_foodon_umls
from artisanal_concords.sources import fetch_cached
from artisanal_concords.sources.foodon import load_foodon
from artisanal_concords.sources.umls import load_umls

HERE = Path(__file__).resolve().parent
logger = logging.getLogger("foodon-umls")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--umls-meta", required=True, type=Path, help="UMLS META directory (MRCONSO.RRF, MRSTY.RRF)")
    parser.add_argument("--foodon-owl", type=Path, help="local foodon.owl (default: download the pinned release)")
    args = parser.parse_args()

    sources = yaml.safe_load((HERE / "curation.yaml").read_text())["sources"]
    foodon_path = args.foodon_owl or fetch_cached(
        sources["foodon"]["url"], f"foodon-{sources['foodon']['version']}.owl"
    )
    logger.info("loading FoodOn from %s", foodon_path)
    foodon = load_foodon(foodon_path)
    logger.info("loading UMLS %s from %s", sources["umls"]["version"], args.umls_meta)
    umls = load_umls(args.umls_meta, tuple(sources["umls"]["semantic_types"]))
    logger.info("FoodOn classes: %d; UMLS concepts: %d", len(foodon.labels), len(umls.cuis))

    rows = predict_foodon_umls(foodon, umls)
    counts = write_predictions(HERE, rows)
    logger.info("predictions: %s", counts)

    unlabelled = sorted({m.object_id for m in rows} & umls.restricted_only)
    if unlabelled:
        logger.warning(
            "%d predicted UMLS concepts have no unrestricted (level-0) name, so their rows carry no object_label: %s",
            len(unlabelled),
            " ".join(unlabelled),
        )

    local = HERE.parents[2] / "local" / "foodon-umls-review.tsv"
    local.parent.mkdir(exist_ok=True)
    with open(local, "w", newline="") as out:
        writer = csv.writer(out, delimiter="\t", lineterminator="\n")
        writer.writerow(["subject_id", "subject_label", "object_id", "umls_name_any_source", "confidence", "comment"])
        for m in sorted(rows, key=lambda m: (-(m.confidence or 0), m.subject_id, m.object_id)):
            writer.writerow(
                [
                    m.subject_id,
                    m.subject_label,
                    m.object_id,
                    umls.all_labels.get(m.object_id, ""),
                    m.confidence,
                    m.comment,
                ]
            )
    logger.info("local review file (not committed): %s", local)


if __name__ == "__main__":
    main()
