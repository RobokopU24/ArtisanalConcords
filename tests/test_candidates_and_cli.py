from artisanal_concords.candidates import LEXICAL_MATCHING, lexical_candidates, normalize_name
from artisanal_concords.checks import released
from artisanal_concords.cli import main
from artisanal_concords.sssom import Mapping, write_sssom


def test_normalize_name():
    assert normalize_name("  Apricot\t Tree ") == "apricot tree"


def test_lexical_candidates_reports_ambiguity():
    umls = [("UMLS:C0003638", "Apricot"), ("UMLS:C0004722", "Banana")]
    foodon = [
        ("FOODON:00003476", "apricot"),
        ("FOODON:03411529", "apricot tree"),
        ("FOODON:03411529", "apricot"),  # exact synonym
        ("FOODON:00004183", "banana"),
        ("FOODON:00009999", ""),
    ]
    rows = lexical_candidates(umls, foodon, {"UMLS:C0003638": "Apricot"}, {"FOODON:00003476": "apricot"})
    assert [(r.subject_id, r.object_id) for r in rows] == [
        ("UMLS:C0003638", "FOODON:00003476"),
        ("UMLS:C0003638", "FOODON:03411529"),
        ("UMLS:C0004722", "FOODON:00004183"),
    ]
    assert all(r.mapping_justification == LEXICAL_MATCHING for r in rows)
    assert rows[0].subject_label == "Apricot" and rows[0].object_label == "apricot"
    assert rows[0].comment == "subject matches 2 object(s); object matches 1 subject(s)"
    assert rows[2].comment == "subject matches 1 object(s); object matches 1 subject(s)"
    assert released(rows) == []


def test_lexical_candidates_one_row_per_pair():
    rows = lexical_candidates([("A:1", "foo"), ("A:1", "bar")], [("B:1", "Foo"), ("B:1", "BAR")])
    assert len(rows) == 1
    assert rows[0].match_string == "bar"


METADATA = {"mapping_set_id": "x", "license": "y", "curie_map": {"A": "a", "B": "b"}}


def test_cli_passes_clean_set(tmp_path, capsys):
    path = tmp_path / "ok.sssom.tsv"
    write_sssom(
        path,
        METADATA,
        [
            Mapping(
                "A:1", "skos:exactMatch", "B:1", "semapv:ManualMappingCuration", author_id="orcid:0000-0000-0000-0000"
            )
        ],
    )
    assert main([str(path)]) == 0
    assert "1 rows, 1 released, 0 problem(s)" in capsys.readouterr().out


def test_cli_fails_and_lists_problems(tmp_path, capsys):
    path = tmp_path / "bad.sssom.tsv"
    write_sssom(path, METADATA, [Mapping("A:1", "skos:exactMatch", "B:1", "semapv:ManualMappingCuration")])
    assert main([str(path), "--object-prefix", "C"]) == 1
    out = capsys.readouterr().out
    assert "names no author_id or reviewer_id" in out
    assert "object prefix 'B' is outside the set's scope" in out


def test_loose_key():
    from artisanal_concords.candidates import loose_key

    assert loose_key("Fresh fruit") == loose_key("fruit (fresh)") == "fresh fruit"
    assert loose_key("haddock food product") == loose_key("Haddock (substance)") == loose_key("Haddock - dietary")
    assert loose_key("Blueberries") == loose_key("blueberry")
    assert loose_key("tomatoes") == "tomato"
    assert loose_key("grass") == "grass"
    assert loose_key("raw food") == ""  # nothing left to match on


def test_loose_candidates_skip_exact_pairs():
    from artisanal_concords.candidates import LOOSE_TOOL, loose_candidates

    subjects = [("FOODON:1", "haddock food product"), ("FOODON:2", "naan")]
    objects = [("UMLS:C1", "Haddock (substance)"), ("UMLS:C2", "naan"), ("UMLS:C3", "Haddock - dietary")]
    rows = loose_candidates(subjects, objects)
    assert [(m.subject_id, m.object_id) for m in rows] == [("FOODON:1", "UMLS:C1"), ("FOODON:1", "UMLS:C3")]
    assert all(m.mapping_tool == LOOSE_TOOL for m in rows)  # "naan" matches exactly, so isn't repeated here
    assert rows[0].comment == "subject matches 2 object(s); object matches 1 subject(s)"
