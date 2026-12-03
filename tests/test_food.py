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
            "FOODON:03301701": "food_material",  # a food product in FoodOn; set to material to test ranking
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
        labels={"UMLS:C0003638": "Apricots"},
    )
    rows, dropped = predict_foodon_umls(foodon_fixture(), umls)
    assert dropped == []
    by_subject = {m.subject_id: m for m in rows}
    # "apricot tree" has exact synonym "apricot" but is an organism, so it is never a candidate.
    assert set(by_subject) == {"FOODON:00003476", "FOODON:03301701"}
    assert all(m.object_label == "Apricots" for m in rows)
    assert by_subject["FOODON:00003476"].confidence > by_subject["FOODON:03301701"].confidence
    assert "FoodOn branch: food_material" in by_subject["FOODON:03301701"].comment
    assert "object matches 2 subject(s)" in by_subject["FOODON:00003476"].comment


def test_predict_foodb_foodon_merges_tools():
    foods = [
        FoodbFood("foodb.food:FOOD00004", "Kiwi", "Actinidia chinensis", "NCBITaxon:3625"),
        FoodbFood("foodb.food:FOOD00099", "Apricot", "Prunus armeniaca", "NCBITaxon:36596"),
        FoodbFood("foodb.food:FOOD00098", "Mystery", "", ""),
    ]
    foodmapr = [
        ("foodb.food:FOOD00004", "FOODON:03414363"),
        ("foodb.food:FOOD00098", "FOODON:00000000"),  # not a loaded FoodOn class: dropped
        ("foodb.food:FOOD00098", "FOODON:03411529"),  # an organism: dropped
    ]
    rows = predict_foodb_foodon(foods, foodmapr, foodon_fixture())
    by_pair = {(m.subject_id, m.object_id): m for m in rows}

    kiwi = by_pair[("foodb.food:FOOD00004", "FOODON:03414363")]
    assert kiwi.mapping_tool == "FoodMapr+artisanal-lexical+artisanal-taxon"
    assert kiwi.mapping_justification == "semapv:CompositeMatching"
    assert kiwi.subject_label == "Kiwi" and kiwi.object_label == "kiwi"

    apricot = {o: m for (s, o), m in by_pair.items() if s == "foodb.food:FOOD00099"}
    assert set(apricot) == {"FOODON:00003476", "FOODON:03301701"}  # not the organism "apricot tree"
    assert apricot["FOODON:00003476"].mapping_tool == "artisanal-lexical+artisanal-taxon"
    assert apricot["FOODON:03301701"].mapping_tool == "artisanal-lexical"  # taxon chaining takes food products only
    assert apricot["FOODON:00003476"].confidence > apricot["FOODON:03301701"].confidence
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


def test_predict_foodon_umls_drops_one_sided_flavor_and_extract():
    f = foodon_fixture()
    f.labels["FOODON:00009001"] = "rum flavor"
    f.branch["FOODON:00009001"] = "food_product"
    f.names = sorted(f.names + [("FOODON:00009001", "rum flavor")])
    umls = UmlsConcepts(
        cuis={"UMLS:C1365537", "UMLS:C9", "UMLS:C8"},
        # MTHSPL files a bare "Apricot" atom in the flavor concept; the extract concept likewise.
        names=[("UMLS:C1365537", "Apricot"), ("UMLS:C9", "apricot"), ("UMLS:C8", "Rum Flavor")],
        labels={"UMLS:C1365537": "Apricot Flavor", "UMLS:C9": "apricot extract", "UMLS:C8": "Rum Flavor"},
    )
    kept, dropped = predict_foodon_umls(f, umls)
    assert {(m.subject_id, m.object_id) for m in kept} == {("FOODON:00009001", "UMLS:C8")}
    assert {m.object_id for m in dropped} == {"UMLS:C1365537", "UMLS:C9"}
    assert all("on one side only" in m.comment for m in dropped)
    assert kept[0].comment == "subject matches 1 object(s); object matches 1 subject(s); FoodOn branch: food_product"


def test_predict_foodon_umls_adds_loose_matches_ranked_lower():
    f = foodon_fixture()
    f.labels["FOODON:00009003"] = "haddock food product"
    f.branch["FOODON:00009003"] = "food_product"
    f.names = sorted(f.names + [("FOODON:00009003", "haddock food product")])
    umls = UmlsConcepts(
        cuis={"UMLS:C0003638", "UMLS:C0452879"},
        names=[("UMLS:C0003638", "Apricot"), ("UMLS:C0452879", "Haddock (substance)")],
        labels={"UMLS:C0003638": "Apricots", "UMLS:C0452879": "Haddock (substance)"},
    )
    kept, _ = predict_foodon_umls(f, umls)
    by_pair = {(m.subject_id, m.object_id): m for m in kept}
    haddock = by_pair[("FOODON:00009003", "UMLS:C0452879")]
    apricot = by_pair[("FOODON:00003476", "UMLS:C0003638")]
    assert haddock.mapping_tool == "artisanal-loose"
    assert "loose name match" in haddock.comment
    assert haddock.confidence < 1.0 and apricot.mapping_tool == "artisanal-lexical"


def test_predict_foodb_foodon_adds_loose_matches():
    f = foodon_fixture()
    f.labels["FOODON:00009004"] = "crab food product"
    f.branch["FOODON:00009004"] = "food_product"
    f.names = sorted(f.names + [("FOODON:00009004", "crab food product")])
    foods = [FoodbFood("foodb.food:FOOD00500", "Crabs", "", "")]
    rows = predict_foodb_foodon(foods, [], f)
    assert [(m.subject_id, m.object_id, m.mapping_tool) for m in rows] == [
        ("foodb.food:FOOD00500", "FOODON:00009004", "artisanal-loose")
    ]
