import json
import subprocess
from pathlib import Path

import pytest
import yaml

from artisanal_concords.checks import released
from artisanal_concords.curation import (
    decided_pairs,
    fill_labels,
    initialize,
    load_curation,
    merge_candidates,
    publish,
    release,
    status,
    write_predictions,
)
from artisanal_concords.sssom import Mapping, read_sssom, write_sssom

REPO = Path(__file__).resolve().parents[1]
MANUAL = "semapv:ManualMappingCuration"
ORCID = "orcid:0000-0000-0000-0000"


def make_curation(tmp_path, name="a-b", **overrides):
    directory = tmp_path / name
    directory.mkdir()
    config = {
        "name": name,
        "title": "A to B",
        "mapping_set_id": f"https://example.org/{name}/release/{name}.sssom.tsv",
        "license": "https://creativecommons.org/licenses/by/4.0/",
        "curie_map": {"a": "https://example.org/a/", "b": "https://example.org/b/"},
        "babel_prefixes": {"a": "A", "b": "B"},
        "release_curie_map": {"A": "https://example.org/a/", "B": "https://example.org/b/"},
        "subject_prefixes": ["A"],
        "object_prefixes": ["B"],
        "publish": {"repo": "example/mappings", "path": f"mappings/{name}.sssom.tsv"},
        **overrides,
    }
    (directory / "curation.yaml").write_text(yaml.safe_dump(config))
    initialize(directory)
    return directory


def row(s, o, justification=MANUAL, author=ORCID, **kw):
    return Mapping(s, "skos:exactMatch", o, justification, author_id=author, **kw)


def test_load_curation_requires_keys(tmp_path):
    d = tmp_path / "a-b"
    d.mkdir()
    (d / "curation.yaml").write_text("name: a-b\n")
    with pytest.raises(ValueError, match="missing title"):
        load_curation(d)


def test_load_curation_name_must_match_directory(tmp_path):
    d = make_curation(tmp_path)
    (d / "curation.yaml").write_text((d / "curation.yaml").read_text().replace("name: a-b", "name: other"))
    with pytest.raises(ValueError, match="must match directory"):
        load_curation(d)


def test_load_curation_mapping_set_id_shape(tmp_path):
    with pytest.raises(ValueError, match="mapping_set_id must end with"):
        make_curation(tmp_path, mapping_set_id="https://example.org/a-b.sssom.tsv")


def test_initialize_creates_empty_files(tmp_path):
    d = make_curation(tmp_path)
    for f in ("predictions", "positive", "negative", "unsure"):
        metadata, rows = read_sssom(d / f"{f}.sssom.tsv")
        assert rows == []
        assert metadata["mapping_set_id"] == f"https://example.org/a-b/{f}.sssom.tsv"


def test_write_predictions_skips_decided_pairs(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("a:1", "b:1")])
    write_sssom(d / "negative.sssom.tsv", {}, [row("a:2", "b:2", predicate_modifier="Not")])
    write_sssom(d / "unsure.sssom.tsv", {}, [row("a:3", "b:3")])
    assert decided_pairs(d) == {("a:1", "b:1"), ("a:2", "b:2"), ("a:3", "b:3")}

    # Candidates come in Babel's prefixes and are written in the working ones.
    candidates = [row(f"A:{i}", f"B:{i}", justification="semapv:LexicalMatching", author="") for i in range(1, 6)]
    assert write_predictions(d, candidates) == {"candidates": 5, "already_decided": 3, "written": 2}
    assert [m.subject_id for m in read_sssom(d / "predictions.sssom.tsv")[1]] == ["a:4", "a:5"]


def test_write_predictions_rejects_unknown_prefix(tmp_path):
    d = make_curation(tmp_path)
    with pytest.raises(ValueError, match="prefix 'C' not in"):
        write_predictions(d, [row("C:1", "B:1")])


def test_fill_labels_only_fills_empty_labels(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(
        d / "positive.sssom.tsv",
        {"mapping_date": "2026-11-30"},
        [row("a:1", "b:1", subject_label="kept"), row("a:2", "b:2")],
    )
    filled = fill_labels(d, {"A:1": "new", "A:2": "two"}, {"B:1": "one", "B:9": "unused"})
    assert filled == 2
    metadata, rows = read_sssom(d / "positive.sssom.tsv")
    assert [(m.subject_label, m.object_label) for m in rows] == [("kept", "one"), ("two", "")]
    assert metadata["mapping_date"] == "2026-11-30"
    assert rows[0].author_id == ORCID


def test_merge_candidates_shows_tool_agreement():
    a = Mapping(
        "A:1", "skos:exactMatch", "B:1", "semapv:LexicalMatching", confidence=0.5, mapping_tool="lex", comment="x"
    )
    b = Mapping(
        "A:1",
        "skos:exactMatch",
        "B:1",
        "semapv:UnspecifiedMatching",
        subject_label="one",
        confidence=0.9,
        mapping_tool="FoodMapr",
    )
    c = Mapping("A:2", "skos:exactMatch", "B:2", "semapv:LexicalMatching", mapping_tool="lex")
    merged = merge_candidates([a, c], [b])
    assert [(m.subject_id, m.mapping_tool) for m in merged] == [("A:1", "FoodMapr+lex"), ("A:2", "lex")]
    assert merged[0].mapping_justification == "semapv:CompositeMatching"
    assert merged[0].confidence == 0.9
    assert merged[0].subject_label == "one"
    assert merged[0].comment == "x"
    assert merged[1].mapping_justification == "semapv:LexicalMatching"
    assert merged[1].confidence is None


def test_released_excludes_negations():
    assert released([row("A:1", "B:1"), row("A:2", "B:2", predicate_modifier="Not")]) == [row("A:1", "B:1")]


def test_status_and_release(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(
        d / "positive.sssom.tsv", {}, [row("a:1", "b:1"), row("a:2", "b:2", justification="semapv:LexicalMatching")]
    )
    write_sssom(d / "predictions.sssom.tsv", {}, [row("a:9", "b:9")])
    assert status(d) == {
        "predictions": 1,
        "positive": 2,
        "negative": 0,
        "unsure": 0,
        "releasable": 1,
        "multi_partner": 0,
    }

    out = release(d, version="2026-12-01")
    assert out == d / "release" / "a-b.sssom.tsv"
    metadata, rows = read_sssom(out)
    assert [(m.subject_id, m.object_id) for m in rows] == [("A:1", "B:1")]  # Babel's prefixes
    assert metadata["curie_map"]["A"] == "https://example.org/a/"
    assert metadata["mapping_set_id"] == "https://example.org/a-b/release/a-b.sssom.tsv"
    assert metadata["mapping_set_version"] == "2026-12-01"


def test_release_blocked_by_problems(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("a:1", "b:1"), row("b:7", "b:3", author="")])
    with pytest.raises(ValueError, match="release blocked") as err:
        release(d)
    message = str(err.value)
    assert "names no author_id" in message
    assert "subject prefix 'B' is outside the set's scope" in message
    assert not (d / "release").exists()


def test_release_reports_multi_partner_groups_without_blocking(tmp_path):
    d = make_curation(tmp_path)
    rows = [
        row("a:1", "b:1", subject_label="mango", object_label="Mango fruit"),
        row("a:2", "b:1", subject_label="mango (raw)", object_label="Mango fruit"),
        row("a:3", "b:3"),
    ]
    write_sssom(d / "positive.sssom.tsv", {}, rows)
    assert status(d)["multi_partner"] == 1
    out = release(d, version="v1")
    assert len(read_sssom(out)[1]) == 3
    report = (d / "release" / "a-b.multi-partner.tsv").read_text().splitlines()
    assert report == [
        "side\tcurie\tlabel\tn_partners\tpartners",
        "object\tB:1\tMango fruit\t2\tA:1 mango | A:2 mango (raw)",
    ]


def test_publish_commits_on_a_branch(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("a:1", "b:1")])
    release(d, version="2026-12-01")
    clone = tmp_path / "clone"
    clone.mkdir()

    def git(*args):
        return subprocess.run(["git", "-C", str(clone), *args], check=True, capture_output=True, text=True).stdout

    git("init", "-q", "-b", "main")
    git("config", "user.email", "test@example.org")
    git("config", "user.name", "Test")
    git("commit", "-q", "--allow-empty", "-m", "init")

    branch = publish(d, clone)
    assert branch == "artisanal-concords/a-b-2026-12-01"
    assert git("branch", "--show-current").strip() == branch
    assert (clone / "mappings" / "a-b.sssom.tsv").read_text() == (d / "release" / "a-b.sssom.tsv").read_text()
    assert "Add a-b 2026-12-01" in git("log", "-1", "--format=%s")


def test_publish_requires_release(tmp_path):
    d = make_curation(tmp_path)
    with pytest.raises(FileNotFoundError, match="run the release first"):
        publish(d, tmp_path)


@pytest.mark.parametrize("directory", sorted(p.parent for p in (REPO / "concords").glob("*/*/curation.yaml")))
def test_committed_curations_are_consistent(directory):
    """Every committed curation loads, and SSSOM Curator's settings agree with ours."""
    config = load_curation(directory)
    curator = json.loads((directory / "sssom-curator.json").read_text())
    assert curator["mapping_set"]["id"] == config["mapping_set_id"]
    assert curator["mapping_set"]["license"] == config["license"]
    for key in ("predictions_path", "positives_path", "negatives_path", "unsure_path"):
        assert (directory / curator[key]).exists(), curator[key]
    assert (directory / "generate.py").exists()
    assert (directory / "README.md").exists(), "each curation documents its decisions in a README"


def test_cli_status_release_publish(tmp_path, capsys):
    from artisanal_concords.cli import publish_main, release_main, status_main

    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("a:1", "b:1")])
    assert status_main([str(d)]) == 0
    assert "positive=1" in capsys.readouterr().out
    assert release_main([str(d), "--version", "v1"]) == 0
    assert "a-b.sssom.tsv" in capsys.readouterr().out

    clone = tmp_path / "clone"
    clone.mkdir()
    for args in (["init", "-q", "-b", "main"], ["config", "user.email", "t@example.org"], ["config", "user.name", "T"]):
        subprocess.run(["git", "-C", str(clone), *args], check=True)
    assert publish_main([str(d), str(clone)]) == 0
    assert "artisanal-concords/a-b-v1" in capsys.readouterr().out


def test_fill_labels_keeps_row_order(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("a:2", "b:2"), row("a:1", "b:1")], sort=False)
    fill_labels(d, {}, {"B:1": "one"})
    assert [m.subject_id for m in read_sssom(d / "positive.sssom.tsv")[1]] == ["a:2", "a:1"]


def test_release_drops_prediction_notes_and_lists_creators(tmp_path):
    d = make_curation(tmp_path, creators=["orcid:0000-0000-0000-0001"])
    rows = [
        row(
            "a:1",
            "b:1",
            comment="subject matches 2 object(s); object matches 1 subject(s); FoodOn branch: food_product",
        ),
        row("a:2", "b:2", comment="tools: FoodMapr+artisanal-lexical; subject has 1 candidate(s)"),
        row("a:3", "b:3", comment="changed from skos:broadMatch: same dish"),
    ]
    write_sssom(d / "positive.sssom.tsv", {}, rows)
    metadata, out = read_sssom(release(d, version="v1"))
    assert [m.comment for m in out] == ["", "", "changed from skos:broadMatch: same dish"]
    assert metadata["creator_id"] == ["orcid:0000-0000-0000-0001"]
