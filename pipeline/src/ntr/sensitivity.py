"""Every headline result under every choice of the protocol's section 8.6: one table and one figure (section 8.9).

Reads study_variants.json (python -m ntr.study RUN --variants). A result differs under a choice when its interval lies on
another side of its null value (or margin); a number without a null value differs when it lies outside the main interval.

Run:  python -m ntr.sensitivity RUN [--held-out]      writes sensitivity.json beside study.json and the figure
"""

from __future__ import annotations

import json
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .influence import side
from .paths import DATA_DIR, ROOT
from .power_figure import AXIS, GRID, INK, INK2, STYLE
from .study import H4_MARGIN

SLOPE = "RQ3 trend of the share left stale, points per quarter (not corrected {})"
BRK = "in the breaking commit"
# (title, name in the table, null value, scale, log axis, kinds)
PANELS = (
    ("RQ1  False at the latest commit,\ncorrected with the labels, %", "RQ1 share of claims that are false, corrected with the labels", None, 100, False, "all"),
    ("RQ2  Gone stale per 100\nclaim-months, 2026", "RQ2 gone stale per 100 claim-months, 2026", None, 1, True, "all"),
    ("RQ2, H2b  Hazard ratio\nagainst path claims", "RQ2 hazard ratio against path claims", 1.0, 1, True, "all"),
    ("RQ2  Hazard ratio, days 0\nto 30 against 31 to 180", "RQ2 hazard ratio, first 30 days against days 31 to 180", 1.0, 1, True, "all"),
    ("H2d  Hazard ratio, README etc.\nagainst notes, path claims", "RQ2 hazard ratio, README and CONTRIBUTING against instruction files", 1.0, 1, True, "path"),
    ("RQ3  Corrected in the\nbreaking commit, %", "RQ3 share corrected in the breaking commit", None, 100, False, "all"),
    ("RQ3  Slope of share left\nstale, points per quarter", SLOPE.format(BRK), 0.0, 1, False, "all"),
    ("RQ3  Stale claims\nrepaired, %", "RQ3 share of stale claims repaired", None, 100, False, "all"),
    ("H3a, H3b  Hazard ratio of\nrepair against path claims", "RQ3 hazard ratio of repair against path claims", 1.0, 1, True, "all"),
    ("RQ4  Recall, 30-day\ntime-to-live, %", "RQ4 recall, 30-day time-to-live", None, 100, False, "all"),
    ("RQ4  Recall, structural\ntouch flag, %", "RQ4 recall, structural touch", None, 100, False, "all"),
    ("H4  Checks per use, trigger\nminus 7-day time-to-live", "RQ4 checks per use, structural trigger minus 7-day time-to-live", H4_MARGIN, 1, False, "all"),
)
# choices that are read from the main run instead of a run of their own: row -> how the name of a result changes
INSIDE = {
    "inside repositories": lambda n: n + ", inside repositories" if "hazard ratio against" in n or "README" in n else n[:-1] + ", inside repositories)" if "trend" in n else None,
    "by repository": lambda n: n + ", by repository" if n.startswith(("RQ2 gone", "RQ3 share corrected", "RQ4")) else None,
    "S4a uses: commits with a trace of a coding agent": lambda n: n + " [uses: agent]" if n.startswith("RQ4") else None,
    "S4b uses: those and automation accounts": lambda n: n + " [uses: agent_or_bot]" if n.startswith("RQ4") else None,
    "S4c uses: 20 moments spread evenly in time": lambda n: n + " [uses: uniform]" if n.startswith("RQ4") else None,
    "S13 replay on README and CONTRIBUTING": lambda n: n + " [README and CONTRIBUTING]" if n.startswith("RQ4") else None,
    "S17a one day allowed for the correction": lambda n: SLOPE.format("within 1 day") if "trend" in n else None,
    "S17b 7 days allowed": lambda n: SLOPE.format("within 7 days") if "trend" in n else None,
    "S17c 30 days allowed": lambda n: SLOPE.format("within 30 days") if "trend" in n else None,
    "S17d 60 days allowed": lambda n: SLOPE.format("within 60 days") if "trend" in n else None,
    "S18 repair model without the age of the file": lambda n: n + ", without the age of the file" if "of repair" in n else None,
}


SHORT = {"S1": "at most 50 claims of a kind per repository", "S2c": "slice and pilot sample added", "S3a": "copies: threshold 60%", "S3b": "copies: threshold 95%", "S3c": "copies kept",
         "S5a": "became not checkable = event", "S5b": "became not checkable = competing event", "S6": "only exact matches", "S8": "older README claims included", "S9": "followed for 90 days or more",
         "S10": "without generated notes", "S12a": "labels of pass A alone", "S12b": "labels of pass B alone", "S12c": "labels both passes agree on", "S12d": "resolved labels, events not audited", "S14": "only files that still exist", "S15": "end of a note is no repair", "S16": "found only elsewhere = stale"}


def table(V: dict) -> dict:
    """row -> result -> kind -> {est, ci}"""
    out = {"main analysis": {n: V["main"].get(n) or {} for _, n, *_ in PANELS}}
    for row, rename in INSIDE.items():
        out[row] = {n: V["main"].get(m) or {} for _, n, *_ in PANELS if (m := rename(n)) and m != n}
    out["S11 BCa intervals"] = V.get("bca") or {}
    for name, h in sorted(((k, v) for k, v in V.items() if k not in ("main", "bca")), key=lambda t: (int("".join(c for c in t[0].split(":")[0] if c.isdigit())), t[0])):
        code, _, words = name.partition(": ")
        out[f"{code} {SHORT.get(code, words)}"] = {n: h.get(n) or {} for _, n, *_ in PANELS}
    out = {r: x for r, x in out.items() if any(x.values())}  # a choice that does not exist in this run (one sample only) has no row
    order = lambda r: (0, 0, r) if r == "main analysis" else (1, 0, r) if r[0] != "S" else (2, int("".join(c for c in r.split(" ")[0] if c.isdigit())), r)
    return {r: out[r] for r in sorted(out, key=order)}


def differences(T: dict) -> list[dict]:
    out = []
    for _, n, null, scale, _, kinds in PANELS:
        for k, m in T["main analysis"][n].items():
            if kinds != "all" and k != kinds:
                continue
            rows = []
            for row, h in T.items():
                x = (h.get(n) or {}).get(k)
                if row == "main analysis" or not x or not x["ci"]:
                    continue
                if (side(x["ci"], null) != side(m["ci"], null)) if null is not None else not m["ci"][0] <= x["est"] <= m["ci"][1]:
                    rows.append({"choice": row, "est": x["est"], "ci": x["ci"], "other_side": bool(null is not None and side(x["ci"], null) == -side(m["ci"], null) != 0)})
            shown = sum(1 for row, h in T.items() if row != "main analysis" and (h.get(n) or {}).get(k))
            out.append({"result": n, "kind": k, "est": m["est"], "ci": m["ci"], "null": null, "choices_shown": shown, "robust": not rows, "differs_under": rows})
    return out


def figure(T: dict, D: list[dict], dest) -> None:
    rows = list(T)
    bad = {(d["result"], d["kind"], r["choice"]) for d in D for r in d["differs_under"]}
    fig, axes = plt.subplots(3, 4, figsize=(15, 20), sharey=True)
    y = {r: -i for i, r in enumerate(rows)}
    off = {"path": 0.25, "command": 0.0, "version": -0.25}
    for ax, (title, n, null, scale, log, kinds) in zip(axes.flat, PANELS):
        span = []
        for r in rows:
            for k, x in (T[r].get(n) or {}).items():
                if kinds != "all" and k != kinds or not x["ci"]:
                    continue
                c, _, m = STYLE[k]
                yy = y[r] + (off[k] if kinds == "all" else 0)
                lo, hi = (scale * v for v in x["ci"])
                mark = (n, k, r) in bad
                ax.plot([lo, hi], [yy, yy], color=c, linewidth=1.4, alpha=0.9, solid_capstyle="round")
                ax.plot([scale * x["est"]], [yy], marker=m, color=c, markersize=5 if r != rows[0] else 6.5, markerfacecolor="white" if mark else c, markeredgewidth=1.4)
                span += [lo, hi, scale * x["est"]]
        for k, x in (T[rows[0]].get(n) or {}).items():
            if kinds == "all" or k == kinds:
                ax.axvline(scale * x["est"], color=STYLE[k][0], linewidth=0.8, alpha=0.45, zorder=0)
        if null is not None:
            ax.axvline(scale * null, color=INK, linewidth=1, linestyle=":", zorder=0)
        if log:
            ax.set_xscale("log")
            ax.set_xlim(max(min(span) * 0.9, 0.05), min(max(span) * 1.1, 60))
            ticks = [t for t in (0.1, 0.2, 0.5, 1, 2, 5, 10, 20, 50) if ax.get_xlim()[0] <= t <= ax.get_xlim()[1]]
            ax.set_xticks(ticks, [f"{t:g}" for t in ticks])
            ax.minorticks_off()
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.set_yticks([y[r] for r in rows], rows)
        ax.set_ylim(-len(rows) + 0.4, 0.6)
        ax.tick_params(labelsize=8, colors=INK2, length=0)
        for r in rows[::2]:
            ax.axhspan(y[r] - 0.5, y[r] + 0.5, color="#f6f6f6", zorder=-2, linewidth=0)
        ax.grid(axis="x", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(AXIS)
    H = [plt.Line2D([], [], color=c, marker=m, markersize=5, linewidth=1.4, label=f"{k} claims") for k, (c, _, m) in STYLE.items()]
    H += [plt.Line2D([], [], color=INK2, marker="o", markerfacecolor="white", linestyle="", label="hollow: differs from the main analysis"), plt.Line2D([], [], color=INK, linestyle=":", linewidth=1, label="no effect, or the margin of H4")]
    fig.legend(handles=H, loc="upper left", ncol=5, frameon=False, fontsize=10, bbox_to_anchor=(0.01, 1.0))
    fig.tight_layout(rect=(0, 0, 1, 0.982), h_pad=2.5, w_pad=1.2)
    dest.parent.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(dest.with_suffix("." + ext), dpi=150, facecolor="white", bbox_inches="tight")
    plt.close(fig)


def main(argv: list[str]) -> None:
    run = next(a for a in argv if not a.startswith("--"))
    held = "_held_out" if "--held-out" in argv else ""
    base = DATA_DIR / "stream" / run
    T = table(json.loads((base / f"study_variants{held}.json").read_text()))
    D = differences(T)
    (base / f"sensitivity{held}.json").write_text(json.dumps({"table": T, "results": D}, indent=1))
    figure(T, D, ROOT / "figures" / ("results" if held else "protocol") / f"sensitivity_{run}")
    for d in D:
        print("ROBUST " if d["robust"] else "DIFFERS", d["kind"], "|", d["result"], d["est"], d["ci"], f"({d['choices_shown']} choices)", "" if d["robust"] else "under: " + "; ".join(r["choice"].split(" ")[0] if r["choice"][0] == "S" else r["choice"] for r in d["differs_under"]))


if __name__ == "__main__":
    main(sys.argv[1:])
