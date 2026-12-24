"""Which labels a correction uses, and the search for results that hang on one label."""

import json

from ntr import labels


def packet(folder, name, real, audited=True):
    part = {"claims": {"path/true": {"labels": {"true": 5}, "shares": {}}}, "events": {"path": {"labels": {"real": real, "not_real": 1}, "why_not": {"still_there": 1}}},
            "missed_staleness": {"path": {"strata": {"quiet": {"size": 9, "labelled": 4, "false": 1, "labelled_strict": 3, "false_strict": 0}}}}}
    (folder / f"packet-{name}-results.json").write_text(json.dumps({"resolved": part} | ({"audited": part} if audited else {})))


def test_all_packets_are_added_up(tmp_path):
    packet(tmp_path, "one", 10)
    packet(tmp_path, "two", 7, audited=False)  # no second look at its events: the resolved labels count
    P = labels.pooled(tmp_path)
    assert P["audited"]["events"]["path"] == {"labels": {"real": 17, "not_real": 2}, "why_not": {"still_there": 2}} == P["resolved"]["events"]["path"]
    assert P["resolved"]["claims"]["path/true"]["labels"] == {"true": 10}
    assert P["audited"]["missed_staleness"]["path"]["strata"]["quiet"] == {"labelled": 8, "false": 2, "labelled_strict": 6, "false_strict": 0}  # sizes come from the data, not from the labels


def test_documents_have_labels_or_not(tmp_path):
    packet(tmp_path, "one", 10)
    assert not labels.with_documents(tmp_path)
    (tmp_path / "packet-docs-results.json").write_text(json.dumps({"resolved": {"events": {"doc/path": {"labels": {"real": 3}, "why_not": {}}}}}))
    assert labels.with_documents(tmp_path)


def test_one_label_that_carries_a_number_is_found():
    est = lambda c: 1000 * c["x"]["false"] / (c["x"]["false"] + c["x"]["true"])
    r = labels.one_out({"x": {"false": 1, "true": 15}}, est)
    assert r["est"] == 62.5 and r["lowest"] == 0 and r["hangs_on_one_label"] and r["by"] == 'x: one label "false"'
    assert not labels.one_out({"x": {"false": 100, "true": 100}}, est)["hangs_on_one_label"]


def test_a_weak_match_when_written_is_no_missed_staleness():
    assert all(labels.loose_from_the_start(x) for x in ("basename", "suffix", "other_package", "other_makefile"))
    assert not any(labels.loose_from_the_start(x) for x in ("exact", "filter", "hint", None))


def test_strata():
    r = lambda **k: {"ctype": "path", "loose_idx": None, "target_touch": None} | k
    assert labels.still_stratum(r(loose_idx=4, target_touch=1)) == "elsewhere" and labels.still_stratum(r(target_touch=1)) == "changed" and labels.still_stratum(r()) == "quiet"
    assert labels.still_stratum(r(ctype="version", loose_idx=4)) == "quiet"
