import json

import pytest
import yaml

from artisanal_concords.curate import build_app, curation_converter
from artisanal_concords.curation import initialize, write_predictions
from artisanal_concords.sssom import Mapping, read_sssom

ORCID = "0000-0000-0000-0000"


def make_curation(tmp_path):
    d = tmp_path / "a-b"
    d.mkdir()
    (d / "curation.yaml").write_text(
        yaml.safe_dump(
            {
                "name": "a-b",
                "title": "A to B",
                "mapping_set_id": "https://example.org/a-b/release/a-b.sssom.tsv",
                "license": "https://creativecommons.org/licenses/by/4.0/",
                "curie_map": {"foodon": "http://purl.obolibrary.org/obo/FOODON_", "umls": "https://example.org/umls/"},
                "babel_prefixes": {"foodon": "FOODON", "umls": "UMLS"},
                "release_curie_map": {"FOODON": "http://purl.obolibrary.org/obo/FOODON_", "UMLS": "https://e.org/"},
                "subject_prefixes": ["FOODON"],
                "object_prefixes": ["UMLS"],
            }
        )
    )
    (d / "sssom-curator.json").write_text(
        json.dumps(
            {
                "predictions_path": "predictions.sssom.tsv",
                "positives_path": "positive.sssom.tsv",
                "negatives_path": "negative.sssom.tsv",
                "unsure_path": "unsure.sssom.tsv",
                "purl_base": "https://example.org/a-b/",
                "mapping_set": {"id": "https://example.org/a-b/release/a-b.sssom.tsv", "title": "A to B"},
            }
        )
    )
    initialize(d)
    write_predictions(
        d,
        [
            Mapping(
                "FOODON:00003476", "skos:exactMatch", "UMLS:C0003638", "semapv:LexicalMatching", "apricot", "Apricot"
            ),
            Mapping("FOODON:00003477", "skos:exactMatch", "UMLS:C0003639", "semapv:LexicalMatching", "pear", "Pear"),
        ],
    )
    return d


def test_curation_converter_uses_the_curations_prefixes(tmp_path):
    converter = curation_converter(make_curation(tmp_path))
    assert converter.expand("foodon:00003476") == "http://purl.obolibrary.org/obo/FOODON_00003476"
    assert converter.expand("skos:exactMatch") == "http://www.w3.org/2004/02/skos/core#exactMatch"
    assert converter.expand("chebi:1") is None  # not the whole Bioregistry


def test_app_saves_each_decision_immediately(tmp_path):
    d = make_curation(tmp_path)
    app = build_app(d, ORCID, "http://127.0.0.1:1")
    client = app.test_client()
    home = client.get("/").get_data(as_text=True)
    assert "http://127.0.0.1:1/foodon:00003476" in home  # links go through the resolver

    controller = app.config["controller"]
    record = next(r for r, m in controller._predictions.items() if m.subject.identifier == "00003476")
    assert client.get(f"/mark/{record.curie}/correct").status_code == 302

    _, positive = read_sssom(d / "positive.sssom.tsv")  # no Save pressed
    assert [(m.subject_id, m.object_id, m.author_id) for m in positive] == [
        ("foodon:00003476", "umls:C0003638", f"orcid:{ORCID}")
    ]
    assert [m.subject_id for m in read_sssom(d / "predictions.sssom.tsv")[1]] == ["foodon:00003477"]


def test_set_decision_moves_rows_and_records_why(tmp_path):
    from artisanal_concords.curate import set_decision

    d = make_curation(tmp_path)
    app = build_app(d, ORCID, "http://127.0.0.1:1")
    controller = app.config["controller"]
    record = next(r for r, m in controller._predictions.items() if m.subject.identifier == "00003476")
    app.test_client().get(f"/mark/{record.curie}/correct")

    assert set_decision(d, "foodon:00003476", "umls:C0003638", "reject", "not the same") == "skos:exactMatch"
    assert read_sssom(d / "positive.sssom.tsv")[1] == []
    (row,) = read_sssom(d / "negative.sssom.tsv")[1]
    assert (row.predicate_id, row.predicate_modifier) == ("skos:exactMatch", "Not")
    assert row.comment == "changed from skos:exactMatch: not the same"
    assert row.author_id == f"orcid:{ORCID}"

    assert set_decision(d, "foodon:00003476", "umls:C0003638", "related", "x") == "skos:exactMatch Not"
    (row,) = read_sssom(d / "positive.sssom.tsv")[1]
    assert (row.predicate_id, row.predicate_modifier) == ("skos:relatedMatch", "")
    assert read_sssom(d / "negative.sssom.tsv")[1] == []

    with pytest.raises(ValueError, match="expected one decision"):
        set_decision(d, "foodon:00003477", "umls:C0003639", "exact", "not decided yet")
    with pytest.raises(ValueError, match="decision must be one of"):
        set_decision(d, "foodon:00003476", "umls:C0003638", "maybe", "x")


def test_app_broad_and_narrow_buttons_store_sssom_meaning(tmp_path):
    # The buttons are labelled "<source> is broader / narrower than <object>"; in SSSOM "A skos:broadMatch B" means B
    # is broader, so "source is broader" must be stored as skos:narrowMatch.
    d = make_curation(tmp_path)
    app = build_app(d, ORCID, "http://127.0.0.1:1")
    client = app.test_client()
    home = client.get("/").get_data(as_text=True)
    assert "(source) is broader than" in home
    records = {m.subject.identifier: r for r, m in app.config["controller"]._predictions.items()}
    client.get(f"/mark/{records['00003476'].curie}/BROAD")
    client.get(f"/mark/{records['00003477'].curie}/NARROW")
    stored = {m.subject_id: m.predicate_id for m in read_sssom(d / "positive.sssom.tsv")[1]}
    assert stored == {"foodon:00003476": "skos:narrowMatch", "foodon:00003477": "skos:broadMatch"}


def test_set_decision_broad_means_subject_is_broader(tmp_path):
    from artisanal_concords.curate import set_decision

    d = make_curation(tmp_path)
    app = build_app(d, ORCID, "http://127.0.0.1:1")
    record = next(r for r, m in app.config["controller"]._predictions.items() if m.subject.identifier == "00003476")
    app.test_client().get(f"/mark/{record.curie}/correct")
    set_decision(d, "foodon:00003476", "umls:C0003638", "broad", "subject is broader")
    (row,) = read_sssom(d / "positive.sssom.tsv")[1]
    assert row.predicate_id == "skos:narrowMatch"
