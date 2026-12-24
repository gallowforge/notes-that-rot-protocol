import pytest

from ntr.extract import GRAMMAR_VERSION
from ntr.validate import GrammarMix, kappa, label_of, one_grammar


def test_grammar_versions_cannot_be_mixed():
    ok = [{"gv": GRAMMAR_VERSION}, {"gv": GRAMMAR_VERSION}]
    assert one_grammar(key=ok, sheet=[{"grammar": GRAMMAR_VERSION}]) == GRAMMAR_VERSION
    with pytest.raises(GrammarMix):  # two versions inside one source
        one_grammar(key=ok + [{"gv": "0.3"}])
    with pytest.raises(GrammarMix):  # labels of an older grammar scored against the current key
        one_grammar(key=ok, sheet=[{"grammar": "0.3"}])
    with pytest.raises(GrammarMix):  # rows with no stamp at all
        one_grammar(key=[{"vid": 1}])
    with pytest.raises(GrammarMix):  # consistent, but not the grammar of the running pipeline
        one_grammar(key=[{"gv": "0.3"}], sheet=[{"grammar": "0.3"}])


def test_kappa_and_labels():
    assert label_of({"is_claim": "no", "truth": ""}) == "not_claim"
    assert label_of({"is_claim": "yes", "truth": "false"}) == "false"
    assert label_of({"is_claim": "unsure", "truth": "true"}) == "cannot_tell"
    a = ["true"] * 20 + ["false"] * 20
    assert kappa(a, a)["kappa"] == 1.0
    b = ["true"] * 10 + ["false"] * 10 + ["true"] * 10 + ["false"] * 10
    assert abs(kappa(a, b)["kappa"]) < 1e-9  # agreement exactly at chance
    c = ["true"] * 18 + ["false"] * 2 + ["false"] * 20
    k = kappa(a, c)
    assert 0.85 < k["kappa"] < 0.95 and k["ci95"][0] < k["kappa"] < k["ci95"][1] + 1e-9


def test_missed_staleness_is_weighted_back_to_the_strata(monkeypatch):
    from ntr import validate
    from ntr.validate import missed

    monkeypatch.setattr(validate, "matches", lambda: {f"S{i}": "basename" if i in (0, 19) else "exact" for i in range(30)})

    key, rows = {}, []
    for i in range(30):
        h, size = ("changed", 300) if i < 20 else ("quiet", 700)
        key[f"S{i}"] = {"ctype": "path", "pipeline_verdict": "true", "stratum": h, "stratum_size": size}
        rows.append({"item": f"S{i}", "is_claim": "yes", "truth": "false" if i < 4 else "true", "elsewhere": "yes" if i < 3 else ""})
    key["S99"] = {"ctype": "path", "pipeline_verdict": "false", "stratum": "false", "stratum_size": 5}
    rows.append({"item": "S99", "is_claim": "yes", "truth": "false", "elsewhere": ""})
    r = missed(rows, key)["path"]
    assert r["missed"]["share"] == 0.06 and r["of_which_exists_elsewhere"]["share"] == 0.045  # 300 x 4/20 of 1,000; the decoy does not count
    assert {h: (x["labelled_strict"], x["false_strict"]) for h, x in r["strata"].items()} == {"changed": (18, 3), "quiet": (10, 0)}  # two were matched only by file name when written
    assert r["missed"]["ci95"][0] < 0.06 < r["missed"]["ci95"][1]
