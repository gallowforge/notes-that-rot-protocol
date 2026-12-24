"""Rules fixed after the second computation: where copies are looked for, when there are too few events, fingerprints of documents."""

import gzip
import json

import numpy as np

from ntr import head, history, study
from ntr.extract import GRAMMAR_VERSION
from ntr.history import HISTORY_VERSION


def record(folder, run, repo, text_hash, path="AGENTS.md", documents=()):
    f = folder / "stream" / run / "repos" / (repo.replace("/", "__") + ".json.gz")
    f.parent.mkdir(parents=True, exist_ok=True)
    d = {"meta": {"full_name": repo}, "gv": GRAMMAR_VERSION, "hv": HISTORY_VERSION, "history": {"files": list(documents), "ended_files": []},
         "head": {"files": [{"repo": repo, "path": path, "norm_hash": text_hash, "sketch": [], "mirror_of": None}]}}
    f.write_bytes(gzip.compress(json.dumps(d).encode()))


def test_a_copy_is_found_in_a_sample_that_is_not_analysed(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "DATA_DIR", tmp_path)
    record(tmp_path, "cohort", "a/new", "same")
    record(tmp_path, "cohort", "b/own", "other")
    record(tmp_path, "calib", "c/seen", "same")
    monkeypatch.setattr(study, "REFERENCE_SIZE", {"calib": 1, "fresh215": 0})
    why, _ = study.excluded_files(["cohort"])
    assert why.get(("a/new", "AGENTS.md")) == "copy" and ("b/own", "AGENTS.md") not in why


def test_synthetic_runs_are_compared_only_with_themselves(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "DATA_DIR", tmp_path)
    record(tmp_path, "planted-x-1", "a/new", "same")
    record(tmp_path, "calib", "c/seen", "same")
    assert not study.excluded_files(["planted-x-1"])[0]


def test_a_document_without_a_living_note_is_judged_by_its_fingerprint(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "DATA_DIR", tmp_path)
    record(tmp_path, "cohort", "a/new", "one", documents=[{"fid": "README.md", "group": "doc", "norm_hash": "same", "sketch": []}])
    record(tmp_path, "cohort", "b/own", "two", documents=[{"fid": "README.md", "group": "doc", "norm_hash": "same", "sketch": []}])
    record(tmp_path, "cohort", "c/old", "three", documents=[{"fid": "README.md", "group": "doc"}])  # a record made before the fields existed
    monkeypatch.setattr(study, "REFERENCE_SIZE", {"calib": 0, "fresh215": 0})
    why, _ = study.excluded_files(["cohort"])
    assert {k for k, v in why.items() if v == "copy"} == {("a/new", "README.md"), ("b/own", "README.md")}


def test_one_rule_for_too_few_events():
    g = [np.array([True, False]), np.array([False, True])]
    assert study.not_enough(np.array([70, 30]), g) is None
    assert study.not_enough(np.array([71, 29]), g)["events_smallest_group"] == 29
    assert study.not_enough(np.array([60, 39]), g)["events"] == 99


def test_the_history_records_the_fingerprint_of_documents(builder, monkeypatch):
    builder.commit({"AGENTS.md": "Read `src/a.py`.\n", "src/a.py": "x = 1\n", "README.md": "See `src/a.py` for the start.\n"})
    builder.commit(delete=["AGENTS.md"], days=5)  # no living note is left
    monkeypatch.setattr(history, "clone_dir", lambda name: builder.path)
    monkeypatch.setattr(history, "MIN_BYTES", 0)
    files = {f["file"]: f for f in history.analyse_history({"full_name": "t/t"})["files"]}
    assert files["README.md"]["norm_hash"] == head.print_of("see   `SRC/a.py` for the start.")["norm_hash"] and files["README.md"]["sketch"]
    assert "norm_hash" not in files["AGENTS.md"]  # a note that ended has its fingerprint in ended_files
