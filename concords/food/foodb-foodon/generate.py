"""Write predictions.sssom.tsv for foodb-foodon: FooDB foods to FoodOn classes.

    uv run python concords/food/foodb-foodon/generate.py --food-csv /path/to/foodb_2020_04_07_csv/Food.csv

FooDB's server refuses scripted downloads, so Food.csv comes from the CSV archive downloaded by hand from
https://foodb.ca/downloads. Despite its name, foodb_2020_04_07_csv.tar.gz is an uncompressed tar (``tar xf``); it
unpacks to ~30 CSVs, of which only Food.csv is used. FoodOn and the FoodMapr mappings are downloaded at their pinned
versions.
"""

import argparse
import logging
from pathlib import Path

import yaml

from artisanal_concords.curation import write_predictions
from artisanal_concords.food import predict_foodb_foodon
from artisanal_concords.sources import fetch_cached
from artisanal_concords.sources.foodb import FOODMAPR_URL, load_foodb_foods, load_foodmapr
from artisanal_concords.sources.foodon import load_foodon

HERE = Path(__file__).resolve().parent
logger = logging.getLogger("foodb-foodon")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--food-csv", required=True, type=Path, help="FooDB Food.csv")
    parser.add_argument("--foodon-owl", type=Path, help="local foodon.owl (default: download the pinned release)")
    args = parser.parse_args()

    sources = yaml.safe_load((HERE / "curation.yaml").read_text())["sources"]
    foodon_path = args.foodon_owl or fetch_cached(
        sources["foodon"]["url"], f"foodon-{sources['foodon']['version']}.owl"
    )
    logger.info("loading FoodOn from %s", foodon_path)
    foodon = load_foodon(foodon_path)
    foods = load_foodb_foods(args.food_csv)
    foodmapr = load_foodmapr(fetch_cached(FOODMAPR_URL, f"foodmapr-{sources['foodmapr']['version']}.json"))
    logger.info(
        "FooDB foods: %d; FoodMapr pairs: %d; FoodOn classes: %d", len(foods), len(foodmapr), len(foodon.labels)
    )

    counts = write_predictions(HERE, predict_foodb_foodon(foods, foodmapr, foodon))
    logger.info("predictions: %s", counts)


if __name__ == "__main__":
    main()
