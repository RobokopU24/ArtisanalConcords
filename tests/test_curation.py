import json
import subprocess
from pathlib import Path

import pytest
import yaml

from artisanal_concords.checks import released
from artisanal_concords.curation import (
    decided_pairs,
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
        "curie_map": {"A": "https://example.org/a/", "B": "https://example.org/b/"},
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
    write_sssom(d / "positive.sssom.tsv", {}, [row("A:1", "B:1")])
    write_sssom(d / "negative.sssom.tsv", {}, [row("A:2", "B:2", predicate_modifier="Not")])
    write_sssom(d / "unsure.sssom.tsv", {}, [row("A:3", "B:3")])
    assert decided_pairs(d) == {("A:1", "B:1"), ("A:2", "B:2"), ("A:3", "B:3")}

    candidates = [row(f"A:{i}", f"B:{i}", justification="semapv:LexicalMatching", author="") for i in range(1, 6)]
    assert write_predictions(d, candidates) == {"candidates": 5, "already_decided": 3, "written": 2}
    assert [m.subject_id for m in read_sssom(d / "predictions.sssom.tsv")[1]] == ["A:4", "A:5"]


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
        d / "positive.sssom.tsv", {}, [row("A:1", "B:1"), row("A:2", "B:2", justification="semapv:LexicalMatching")]
    )
    write_sssom(d / "predictions.sssom.tsv", {}, [row("A:9", "B:9")])
    assert status(d) == {"predictions": 1, "positive": 2, "negative": 0, "unsure": 0, "releasable": 1}

    out = release(d, version="2026-12-01")
    assert out == d / "release" / "a-b.sssom.tsv"
    metadata, rows = read_sssom(out)
    assert [m.subject_id for m in rows] == ["A:1"]
    assert metadata["mapping_set_id"] == "https://example.org/a-b/release/a-b.sssom.tsv"
    assert metadata["mapping_set_version"] == "2026-12-01"


def test_release_blocked_by_problems(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("A:1", "B:1"), row("A:1", "B:2"), row("C:1", "B:3", author="")])
    with pytest.raises(ValueError, match="release blocked") as err:
        release(d)
    message = str(err.value)
    assert "subject A:1 maps to 2 objects" in message
    assert "names no author_id" in message
    assert "subject prefix 'C' is outside the set's scope" in message
    assert not (d / "release").exists()


def test_publish_commits_on_a_branch(tmp_path):
    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("A:1", "B:1")])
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


def test_cli_status_release_publish(tmp_path, capsys):
    from artisanal_concords.cli import publish_main, release_main, status_main

    d = make_curation(tmp_path)
    write_sssom(d / "positive.sssom.tsv", {}, [row("A:1", "B:1")])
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
