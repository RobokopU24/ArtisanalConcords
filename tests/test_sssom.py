import pytest

from artisanal_concords.sssom import BUILTIN_PREFIXES, Mapping, read_sssom, write_sssom

METADATA = {
    "mapping_set_id": "https://w3id.org/artisanal-concords/test.sssom.tsv",
    "license": "https://creativecommons.org/publicdomain/zero/1.0/",
    "curie_map": {"FOODON": "http://purl.obolibrary.org/obo/FOODON_", "UMLS": "https://uts.nlm.nih.gov/cui/"},
    # A non-standard column must be declared. (Don't borrow a standard slot's name: "curation_rule" is one, holds
    # CURIEs, and sssom-py drops a row whose curation_rule is free text, with only a log warning.)
    "extension_definitions": [
        {"slot_name": "review_note", "property": "https://w3id.org/artisanal-concords/review_note"},
    ],
}

ROWS = [
    Mapping(
        subject_id="UMLS:C0003638",
        predicate_id="skos:exactMatch",
        object_id="FOODON:00003476",
        mapping_justification="semapv:ManualMappingCuration",
        subject_label="Apricot",
        object_label="apricot",
        author_id="orcid:0000-0000-0000-0000",
        confidence=0.95,
        extra=(("review_note", "the fruit, not the tree"),),
    ),
    Mapping(
        subject_id="UMLS:C0003638",
        predicate_id="skos:exactMatch",
        object_id="FOODON:03411529",
        mapping_justification="semapv:LexicalMatching",
        match_string="apricot",
    ),
]


def test_round_trip(tmp_path):
    path = tmp_path / "set.sssom.tsv"
    write_sssom(path, METADATA, ROWS)
    metadata, mappings = read_sssom(path)
    assert sorted(mappings, key=lambda m: m.object_id) == sorted(ROWS, key=lambda m: m.object_id)
    assert metadata["mapping_set_id"] == METADATA["mapping_set_id"]
    assert metadata["curie_map"]["FOODON"] == METADATA["curie_map"]["FOODON"]
    assert metadata["curie_map"]["skos"] == BUILTIN_PREFIXES["skos"]


def test_write_is_deterministic(tmp_path):
    a, b = tmp_path / "a.tsv", tmp_path / "b.tsv"
    write_sssom(a, METADATA, ROWS)
    write_sssom(b, METADATA, list(reversed(ROWS)))
    assert a.read_text() == b.read_text()


def test_write_omits_unused_optional_columns(tmp_path):
    path = tmp_path / "set.sssom.tsv"
    write_sssom(path, METADATA, [ROWS[1]])
    header = next(line for line in path.read_text().splitlines() if not line.startswith("#"))
    assert header.split("\t") == [
        "subject_id",
        "predicate_id",
        "object_id",
        "mapping_justification",
        "match_string",
    ]


def test_set_curie_map_overrides_builtin(tmp_path):
    path = tmp_path / "set.sssom.tsv"
    write_sssom(path, {**METADATA, "curie_map": {"skos": "http://example.org/skos#"}}, ROWS)
    metadata, _ = read_sssom(path)
    assert metadata["curie_map"]["skos"] == "http://example.org/skos#"


def test_missing_required_column(tmp_path):
    path = tmp_path / "bad.tsv"
    path.write_text("subject_id\tpredicate_id\tobject_id\nA:1\tskos:exactMatch\tB:1\n")
    with pytest.raises(ValueError, match="mapping_justification"):
        read_sssom(path)


def test_empty_required_cell_names_line(tmp_path):
    path = tmp_path / "bad.tsv"
    path.write_text(
        "#mapping_set_id: x\n"
        "subject_id\tpredicate_id\tobject_id\tmapping_justification\n"
        "A:1\tskos:exactMatch\t\tsemapv:ManualMappingCuration\n"
    )
    with pytest.raises(ValueError, match=r"bad\.tsv:3: .*object_id"):
        read_sssom(path)


def test_metadata_must_be_mapping(tmp_path):
    path = tmp_path / "bad.tsv"
    path.write_text("#- a list\nsubject_id\tpredicate_id\tobject_id\tmapping_justification\n")
    with pytest.raises(ValueError, match="not a YAML mapping"):
        read_sssom(path)


def test_no_metadata_block(tmp_path):
    path = tmp_path / "plain.tsv"
    path.write_text("subject_id\tpredicate_id\tobject_id\tmapping_justification\nA:1\tskos:exactMatch\tB:1\tx:y\n")
    metadata, mappings = read_sssom(path)
    assert metadata == {}
    assert mappings[0].object_id == "B:1"


def test_sssom_py_reads_our_output(tmp_path):
    """The reference implementation must accept what we write, so other SSSOM tools can use our sets."""
    from sssom.parsers import parse_sssom_table

    path = tmp_path / "set.sssom.tsv"
    write_sssom(path, METADATA, ROWS)
    msdf = parse_sssom_table(path)
    df = msdf.df
    assert set(df["object_id"]) == {"FOODON:00003476", "FOODON:03411529"}
    assert set(df["mapping_justification"]) == {"semapv:ManualMappingCuration", "semapv:LexicalMatching"}


def test_metadata_only_file_is_empty_set(tmp_path):
    # SSSOM Curator's lint writes an empty decision file as metadata with no header row.
    path = tmp_path / "unsure.sssom.tsv"
    path.write_text("#mapping_set_id: x\r\n#license: y\r\n")
    assert read_sssom(path) == ({"mapping_set_id": "x", "license": "y"}, [])


def test_propagated_slot_from_metadata(tmp_path):
    # SSSOM Curator's lint moves a constant mapping_tool column into the metadata block.
    path = tmp_path / "predictions.sssom.tsv"
    path.write_text(
        "#mapping_tool: artisanal-lexical\n"
        "subject_id\tpredicate_id\tobject_id\tmapping_justification\tmapping_tool\n"
        "A:1\tskos:exactMatch\tB:1\tsemapv:LexicalMatching\t\n"
        "A:2\tskos:exactMatch\tB:2\tsemapv:LexicalMatching\tFoodMapr\n"
    )
    _, rows = read_sssom(path)
    assert [m.mapping_tool for m in rows] == ["artisanal-lexical", "FoodMapr"]
