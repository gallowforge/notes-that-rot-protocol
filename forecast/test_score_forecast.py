"""Run from pipeline/:  .venv/bin/python -m pytest -q ../forecast/test_score_forecast.py"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import score_forecast as F

SLICE = F.HERE.parent / "data" / "stream" / "calib"
item = lambda est, lo, hi, con="holds", without=None: {"estimate": est, "ci": [lo, hi], "conclusion": con, "strongest": {"without_it": est, "ci_without_it": without or [lo, hi]}}


def test_options_are_complete_scales():
    assert list(F.OPTIONS) == [f"Q{i:02}" for i in range(1, 18)]
    for q, o in F.OPTIONS.items():
        assert len(o) == len(set(o)) in (3, 4, 5)
        if o[0].startswith("under"):
            assert all(F.limits(a)[1] == F.limits(b)[0] for a, b in zip(o, o[1:])) and o[-1].startswith("over")


def test_bins():
    assert F.in_bins("Q06", 40.0, [38, 45])["right"] == "40 to 60%" and F.in_bins("Q06", 40.0, [38, 45])["near"] == ["20 to 40%"]
    assert F.in_bins("Q01", 5, [4, 6]) | {} == {"right": "over 2", "near": [], "est": 5, "ci": [4, 6]}


def test_direction_needs_the_interval_and_more_than_one_repository():
    s = lambda i: F.side(i, 1, 1, "lower", "higher", "none")["right"]
    assert s(item(2, 1.1, 3)) == "higher" and s(item(0.5, 0.2, 0.9)) == "lower" and s(item(2, 0.9, 3)) == "none"
    assert s(item(2, 1.1, 3, "turns on one repository (above; without a/b 0.99)")) == "none"


def test_order_of_kinds():
    k = {"path": item(1, 0.5, 1.5), "command": item(2, 1.6, 2.5), "version": item(9, 7, 11)}
    assert F.first(k)["right"] == "version"
    assert F.first(k | {"version": item(9, 7, 11, without=[2, 5])})["right"] == "no clear order"
    assert F.first(k | {"version": item(9, 2, 11)})["right"] == "no clear order"


@pytest.mark.skipif(not (SLICE / "influence.json").exists(), reason="the slice is not here")
def test_a_perfect_and_an_empty_sheet_on_the_slice():
    real = F.truth(json.loads((SLICE / "study.json").read_text()), json.loads((SLICE / "influence.json").read_text()))
    assert all(real[q]["right"] in F.OPTIONS[q] for q in F.OPTIONS)
    sheet = lambda f: [{"question": q, "answer": f(q), "why": "x"} for q in F.OPTIONS]
    r = F.score(real, {"p": sheet(lambda q: real[q]["right"]), "e": sheet(lambda q: "cannot say")})
    assert r["readers"]["p"]["right"] == 17 and r["readers"]["e"]["cannot say"] == 17 and r["case"][0] == "B"
    assert F.score(real, {"p": sheet(lambda q: real[q]["right"])})["case"][0] == "A"
    assert F.score(real, {"m": sheet(F.middle)})["case"][0] == "C"
    late = F.score(real, {"p": sheet(lambda q: real[q]["right"]), "m": sheet(F.middle)})["the change over the five quarters"]
    assert late["foreseen by"] == ["p"] and not late["may be called unexpected"]


def test_seal(tmp_path):
    a = tmp_path / "forecast_a.csv"
    a.write_text("question,answer,why\n" + "".join(f"{q},{o[0]},x\n" for q, o in F.OPTIONS.items()))
    seal = tmp_path / "seal"
    assert F.refuse([a], seal)
    seal.write_text(hashlib.sha256(a.read_bytes()).hexdigest() + "  forecast_a.csv\n")
    assert F.refuse([a], seal) == []
    a.write_text(a.read_text().replace(",x\n", ",y\n", 1))
    assert F.refuse([a], seal)
