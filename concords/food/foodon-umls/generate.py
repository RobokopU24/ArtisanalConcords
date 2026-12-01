"""Write predictions.sssom.tsv for foodon-umls: FoodOn classes to UMLS food concepts (T168).

    uv run python concords/food/foodon-umls/generate.py --umls-meta /path/to/2026AA/META

UMLS is licensed, so it is read from a local Metathesaurus. Rows carry each concept's UMLS preferred name. Empty labels
in the decision files (rows curated before names were committed) are filled in too.
"""

import argparse
import logging
from pathlib import Path

import yaml

from artisanal_concords.curation import fill_labels, write_predictions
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

    rows, dropped = predict_foodon_umls(foodon, umls)
    counts = write_predictions(HERE, rows)
    logger.info("predictions: %s", counts)
    logger.info("dropped %d candidates with a flavor or extract word on one side only:", len(dropped))
    for m in dropped:
        logger.info("  %s %s -> %s %s (%s)", m.subject_id, m.subject_label, m.object_id, m.object_label, m.comment)

    logger.info("labels filled in decision files: %d", fill_labels(HERE, foodon.labels, umls.labels))


if __name__ == "__main__":
    main()
