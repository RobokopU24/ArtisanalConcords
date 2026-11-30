from collections import defaultdict

from artisanal_concords.food import MAX_TAXON_ONLY_CANDIDATES, predict_foodb_foodon, predict_foodon_umls
from artisanal_concords.sources.foodb import FoodbFood
from artisanal_concords.sources.foodon import FoodOn
from artisanal_concords.sources.umls import UmlsConcepts


def foodon_fixture():
    f = FoodOn(
        labels={
            "FOODON:00003476": "apricot",
            "FOODON:03411529": "apricot tree",
            "FOODON:03301701": "apricot (raw)",
            "FOODON:03414363": "kiwi",
        },
        branch={
            "FOODON:00003476": "food_product",
            "FOODON:03411529": "organism",
            "FOODON:03301701": "food_product",
            "FOODON:03414363": "food_product",
        },
        taxa=defaultdict(set),
    )
    f.names = sorted(list(f.labels.items()) + [("FOODON:03411529", "apricot"), ("FOODON:03301701", "apricot")])
    f.taxa["FOODON:00003476"] = {"NCBITaxon:36596"}
    f.taxa["FOODON:03301701"] = {"NCBITaxon:36596"}
    f.taxa["FOODON:03414363"] = {"NCBITaxon:3625"}
    return f


def test_predict_foodon_umls_ranks_food_products_first():
    umls = UmlsConcepts(
        cuis={"UMLS:C0003638"},
        names=[("UMLS:C0003638", "Apricot")],
        open_labels={"UMLS:C0003638": "Apricots"},
    )
    rows = predict_foodon_umls(foodon_fixture(), umls)
    by_subject = {m.subject_id: m for m in rows}
    assert set(by_subject) == {"FOODON:00003476", "FOODON:03411529", "FOODON:03301701"}
    assert all(m.object_label == "Apricots" for m in rows)
    assert by_subject["FOODON:00003476"].confidence > by_subject["FOODON:03411529"].confidence
    assert "FoodOn branch: organism" in by_subject["FOODON:03411529"].comment
    assert "object matches 3 subject(s)" in by_subject["FOODON:00003476"].comment


def test_predict_foodb_foodon_merges_tools():
    foods = [
        FoodbFood("foodb.food:FOOD00004", "Kiwi", "Actinidia chinensis", "NCBITaxon:3625"),
        FoodbFood("foodb.food:FOOD00099", "Apricot", "Prunus armeniaca", "NCBITaxon:36596"),
        FoodbFood("foodb.food:FOOD00098", "Mystery", "", ""),
    ]
    foodmapr = [
        ("foodb.food:FOOD00004", "FOODON:03414363"),
        ("foodb.food:FOOD00098", "FOODON:00000000"),  # not a loaded FoodOn class: dropped
    ]
    rows = predict_foodb_foodon(foods, foodmapr, foodon_fixture())
    by_pair = {(m.subject_id, m.object_id): m for m in rows}

    kiwi = by_pair[("foodb.food:FOOD00004", "FOODON:03414363")]
    assert kiwi.mapping_tool == "FoodMapr+artisanal-lexical+artisanal-taxon"
    assert kiwi.mapping_justification == "semapv:CompositeMatching"
    assert kiwi.subject_label == "Kiwi" and kiwi.object_label == "kiwi"

    apricot = {o: m for (s, o), m in by_pair.items() if s == "foodb.food:FOOD00099"}
    assert set(apricot) == {"FOODON:00003476", "FOODON:03411529", "FOODON:03301701"}
    assert apricot["FOODON:00003476"].mapping_tool == "artisanal-lexical+artisanal-taxon"
    assert apricot["FOODON:03411529"].mapping_tool == "artisanal-lexical"  # organism: no taxon product link
    assert apricot["FOODON:00003476"].confidence > apricot["FOODON:03411529"].confidence
    assert not any(s == "foodb.food:FOOD00098" for s, _ in by_pair)


def test_taxon_only_candidates_are_capped():
    f = foodon_fixture()
    products = [f"FOODON:9{i:07d}" for i in range(MAX_TAXON_ONLY_CANDIDATES + 1)]
    for c in products:
        f.labels[c] = f"product {c}"
        f.branch[c] = "food_product"
        f.taxa[c] = {"NCBITaxon:1"}
    foods = [FoodbFood("foodb.food:FOOD00001", "Unnamed", "", "NCBITaxon:1")]
    assert predict_foodb_foodon(foods, [], f) == []
