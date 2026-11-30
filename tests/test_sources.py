import json

import pytest

from artisanal_concords.sources.foodb import load_foodb_foods, load_foodmapr
from artisanal_concords.sources.foodon import classify, load_foodon
from artisanal_concords.sources.umls import load_umls

# A hand-written FoodOn fragment covering each branch, a mirror class, a deprecated class, a synonym and taxon axioms.
# The class IRIs and labels are FoodOn's; the structure is cut down to what load_foodon reads.
FOODON_OWL = """<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#"
         xmlns:oboInOwl="http://www.geneontology.org/formats/oboInOwl#">
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_00002403">
    <rdfs:label>food material</rdfs:label>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_00001002">
    <rdfs:label>food product</rdfs:label>
    <rdfs:subClassOf rdf:resource="http://purl.obolibrary.org/obo/FOODON_00002403"/>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_00003476">
    <rdfs:label>apricot</rdfs:label>
    <oboInOwl:hasExactSynonym>apricot fruit</oboInOwl:hasExactSynonym>
    <rdfs:subClassOf rdf:resource="http://purl.obolibrary.org/obo/FOODON_00001002"/>
    <rdfs:subClassOf>
      <owl:Restriction>
        <owl:onProperty rdf:resource="http://purl.obolibrary.org/obo/RO_0001000"/>
        <owl:someValuesFrom rdf:resource="http://purl.obolibrary.org/obo/NCBITaxon_36596"/>
      </owl:Restriction>
    </rdfs:subClassOf>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_03411529">
    <rdfs:label>apricot tree</rdfs:label>
    <rdfs:subClassOf>
      <owl:Restriction>
        <owl:onProperty rdf:resource="http://purl.obolibrary.org/obo/RO_0002162"/>
        <owl:someValuesFrom rdf:resource="http://purl.obolibrary.org/obo/NCBITaxon_36596"/>
      </owl:Restriction>
    </rdfs:subClassOf>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_03542754">
    <rdfs:label>27540 - halloumi (efsa foodex2)</rdfs:label>
    <rdfs:subClassOf rdf:resource="http://purl.obolibrary.org/obo/FOODON_00002403"/>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/FOODON_99999999">
    <rdfs:label>obsolete thing</rdfs:label>
    <owl:deprecated rdf:datatype="http://www.w3.org/2001/XMLSchema#boolean">true</owl:deprecated>
  </owl:Class>
  <owl:Class rdf:about="http://purl.obolibrary.org/obo/NCBITaxon_36596">
    <rdfs:label>Prunus armeniaca</rdfs:label>
  </owl:Class>
</rdf:RDF>
"""


def test_load_foodon(tmp_path):
    path = tmp_path / "foodon.owl"
    path.write_text(FOODON_OWL)
    foodon = load_foodon(path)
    assert set(foodon.labels) == {"FOODON:00002403", "FOODON:00001002", "FOODON:00003476", "FOODON:03411529"}
    assert ("FOODON:00003476", "apricot fruit") in foodon.names
    assert foodon.branch["FOODON:00003476"] == "food_product"
    assert foodon.branch["FOODON:03411529"] == "organism"
    assert foodon.branch["FOODON:00002403"] == "food_material"
    assert foodon.taxa["FOODON:00003476"] == {"NCBITaxon:36596"}
    assert foodon.taxa["FOODON:03411529"] == {"NCBITaxon:36596"}


def test_classify_order():
    assert classify("X:1", {"FOODON:00001002", "NCBITaxon:1"}, True) == "food_product"
    assert classify("X:1", {"UBERON:0001062"}, False) == "anatomy"
    assert classify("X:1", {"PO:0025131"}, True) == "organism"
    assert classify("X:1", set(), False) == "other"


def rrf(*fields):
    return "|".join(fields) + "|\n"


def conso(cui, ts, ispref, sab, string, srl, suppress="N"):
    # Synthetic MRCONSO row: CUI|LAT|TS|LUI|STT|SUI|ISPREF|AUI|SAUI|SCUI|SDUI|SAB|TTY|CODE|STR|SRL|SUPPRESS|CVF
    return rrf(cui, "ENG", ts, "L1", "PF", "S1", ispref, "A1", "", "", "", sab, "PT", "X", string, srl, suppress, "")


def test_load_umls_labels_respect_restriction(tmp_path):
    (tmp_path / "MRSTY.RRF").write_text(
        rrf("C1", "T168", "A1.3", "Food", "AT1", "")
        + rrf("C2", "T168", "A1.3", "Food", "AT2", "")
        + rrf("C3", "T109", "A1.4", "Organic Chemical", "AT3", "")
    )
    (tmp_path / "MRCONSO.RRF").write_text(
        conso("C1", "P", "Y", "SNOMEDCT_US", "Apricot (substance)", "9")
        + conso("C1", "S", "N", "MSH", "Apricots", "0")
        + conso("C2", "P", "Y", "MTH", "Okra stew (substance)", "0")
        + conso("C2", "S", "N", "SNOMEDCT_US", "Okra stew", "9")
        + conso("C2", "S", "N", "MSH", "Suppressed", "0", suppress="O")
        + conso("C3", "P", "Y", "MSH", "Sucrose", "0")
    )
    umls = load_umls(tmp_path, ("T168",))
    assert umls.cuis == {"UMLS:C1", "UMLS:C2"}
    assert umls.open_labels == {"UMLS:C1": "Apricots"}
    assert umls.all_labels["UMLS:C1"] == "Apricot (substance)"
    assert umls.restricted_only == {"UMLS:C2"}  # its only level-0 string is MTH's, which is excluded
    assert ("UMLS:C2", "Okra stew") in umls.names
    assert ("UMLS:C2", "Suppressed") not in umls.names


def test_load_foodb_foods(tmp_path):
    # Header and value shapes follow FooDB 2020-04-07 Food.csv; rows are illustrative.
    path = tmp_path / "Food.csv"
    path.write_text(
        "id,name,name_scientific,description,ncbi_taxonomy_id,public_id\n"
        "4,Kiwi,Actinidia chinensis,,3625,FOOD00004\n"
        "3,Silver linden,Tilia argentea,,NULL,FOOD00003\n"
    )
    foods = load_foodb_foods(path)
    assert [(f.curie, f.ncbi_taxon) for f in foods] == [
        ("foodb.food:FOOD00003", ""),
        ("foodb.food:FOOD00004", "NCBITaxon:3625"),
    ]


def test_load_foodb_foods_missing_column(tmp_path):
    path = tmp_path / "Food.csv"
    path.write_text("id,name\n1,x\n")
    with pytest.raises(ValueError, match="public_id"):
        load_foodb_foods(path)


def test_load_foodmapr(tmp_path):
    # Verbatim entries from Babel input_data/foodb-output.json (commit 6ee05dc4), mapping_output.
    entries = {
        "Kiwi:FOOD00004": "kiwi:FOODON_03414363",
        "Silver linden:FOOD00003": "",
        "Lemon verbena:FOOD00010": "lemon (whole, raw):foodon_03301441",
        "Mandarin orange (Clementine, Tangerine):FOOD00056": [
            "mandarin orange (whole):foodon_00003555",
            "clementine (whole):foodon_00003656",
            "tangerine:foodon_03315108",
        ],
    }
    path = tmp_path / "foodmapr.json"
    path.write_text(json.dumps({"mapping_output": entries}))
    assert load_foodmapr(path) == [
        ("foodb.food:FOOD00004", "FOODON:03414363"),
        ("foodb.food:FOOD00010", "FOODON:03301441"),
        ("foodb.food:FOOD00056", "FOODON:00003555"),
        ("foodb.food:FOOD00056", "FOODON:00003656"),
        ("foodb.food:FOOD00056", "FOODON:03315108"),
    ]
