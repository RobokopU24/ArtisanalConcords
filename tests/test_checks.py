from artisanal_concords.checks import (
    check_curie_map,
    check_curies,
    check_duplicates,
    check_mapping_set,
    check_metadata,
    check_reviewers,
    check_scope,
    multi_partner_groups,
    released,
)
from artisanal_concords.curies import curie_format_problem
from artisanal_concords.sssom import Mapping

MANUAL = "semapv:ManualMappingCuration"
LEXICAL = "semapv:LexicalMatching"
ORCID = "orcid:0000-0000-0000-0000"


def row(s, o, predicate="skos:exactMatch", justification=MANUAL, author=ORCID):
    return Mapping(
        subject_id=s, predicate_id=predicate, object_id=o, mapping_justification=justification, author_id=author
    )


def test_curie_format_problem():
    assert curie_format_problem("UMLS:C0003638") is None
    assert curie_format_problem("UMLS") == "missing prefix or local ID"
    assert curie_format_problem(":C0003638") == "missing prefix or local ID"
    assert curie_format_problem("UMLS:") == "missing prefix or local ID"
    assert curie_format_problem("UniProtKB:P0DP24|P0DP23") == "contains '|'"
    assert curie_format_problem("UMLS:C000 3638") == "contains ' '"


def test_released_keeps_only_reviewed_exact_matches():
    rows = [
        row("A:1", "B:1"),
        row("A:2", "B:2", justification=LEXICAL),
        row("A:3", "B:3", predicate="skos:closeMatch"),
    ]
    assert released(rows) == [rows[0]]


def test_check_metadata():
    assert check_metadata({"mapping_set_id": "x", "license": "y", "curie_map": {"A": "z"}}) == []
    assert check_metadata({"mapping_set_id": "x"}) == ["metadata: missing license", "metadata: missing curie_map"]


def test_check_curies():
    assert check_curies([row("A:1", "B:1")]) == []
    assert check_curies([row("A 1", "B:1|2")]) == [
        "subject 'A 1': missing prefix or local ID",
        "object 'B:1|2': contains '|'",
    ]


def test_check_curie_map():
    assert check_curie_map({"curie_map": {"A": "a", "B": "b"}}, [row("A:1", "B:1")]) == []
    assert check_curie_map({"curie_map": {"A": "a"}}, [row("A:1", "B:1")]) == [
        "curie_map: prefix 'B' is used but not declared"
    ]


def test_check_duplicates():
    assert check_duplicates([row("A:1", "B:1"), row("A:1", "B:2")]) == []
    assert check_duplicates([row("A:1", "B:1"), row("A:1", "B:1")]) == [
        "duplicate row A:1 skos:exactMatch B:1 (2 times)"
    ]


def test_multi_partner_groups_reports_both_directions():
    rows = [row("A:1", "B:1"), row("A:1", "B:2"), row("A:2", "B:3"), row("A:3", "B:3")]
    assert multi_partner_groups(rows) == [
        ("object", "B:3", ["A:2", "A:3"]),
        ("subject", "A:1", ["B:1", "B:2"]),
    ]


def test_multi_partner_groups_ignores_candidates():
    # Ambiguous lexical candidates are expected; only released rows are grouped.
    rows = [row("A:1", "B:1"), row("A:1", "B:2", justification=LEXICAL)]
    assert multi_partner_groups(rows) == []


def test_multi_partner_groups_do_not_block():
    metadata = {"mapping_set_id": "x", "license": "y", "curie_map": {"A": "a", "B": "b"}}
    assert check_mapping_set(metadata, [row("A:1", "B:1"), row("A:1", "B:2")]) == []


def test_check_reviewers():
    assert check_reviewers([row("A:1", "B:1")]) == []
    assert check_reviewers([row("A:1", "B:1", justification=LEXICAL, author="")]) == []
    assert check_reviewers([row("A:1", "B:1", author="")]) == ["released row A:1 B:1 names no author_id or reviewer_id"]


def test_check_scope():
    rows = [row("UMLS:C1", "FOODON:1"), row("MESH:D1", "FOODON:2"), row("MESH:D2", "FOODON:3")]
    assert check_scope(rows, None, None) == []
    assert check_scope(rows, ["UMLS", "MESH"], ["FOODON"]) == []
    assert check_scope(rows, ["UMLS"], None) == ["subject prefix 'MESH' is outside the set's scope (2 rows)"]


def test_check_mapping_set_collects_everything():
    metadata = {"mapping_set_id": "x", "license": "y", "curie_map": {"A": "a"}}
    problems = check_mapping_set(metadata, [row("A:1", "B:1"), row("A:1", "B:2")], object_prefixes=["C"])
    assert "curie_map: prefix 'B' is used but not declared" in problems
    assert "object prefix 'B' is outside the set's scope (2 rows)" in problems
