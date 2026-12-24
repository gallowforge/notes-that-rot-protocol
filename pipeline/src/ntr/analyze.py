"""Pilot analysis: headline numbers (JSON) and quick figures (PNG + SVG).

Run:  python -m ntr.analyze
Everything here is a PILOT ESTIMATE on a small stratified sample.
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from lifelines import AalenJohansenFitter, KaplanMeierFitter

from .paths import FIG_DIR, OUT_DIR, ROOT, SAMPLE_DIR
from .stats import cluster_bootstrap_share, quantiles, wilson

# colour-blind-safe categorical slots (validated order), plus line styles so the figures read in greyscale
C = {"blue": "#257de0", "orange": "#f47230", "aqua": "#00b894", "ink": "#191919", "ink2": "#666666", "grid": "#e7e7e7", "axis": "#c2c2c2"}
STYLES = [("#257de0", "-"), ("#f47230", "--"), ("#00b894", "-.")]

GROUPS = {
    "path": "File and directory paths",
    "command": "Commands (make targets, package scripts, task recipes, script files)",
    "version": "Stated tool and dependency versions",
}
SUBGROUPS = {
    "cmd_named": "Named targets and scripts (make, npm/pnpm run, just, task, composer, deno, cargo)",
    "cmd_file": "Script files, Go package paths and Python modules in commands",
}


def group_of(row: dict) -> str:
    t = row["ctype"]
    if t == "path":
        return "path"
    return "version" if t == "version" else "command"


def subgroup_of(row: dict) -> str | None:
    t = row["ctype"]
    if t in ("cmd_script", "cmd_go", "cmd_pymodule"):
        return "cmd_file"
    return "cmd_named" if t.startswith("cmd_") else None


def falsifiable(row: dict) -> bool:
    """Claim forms that the HEAD check is able to call false (see GRAMMAR.md)."""
    if row["ctype"] == "path" and row["subtype"] == "bare":
        return False
    if row["ctype"] in ("cmd_pkg_script", "cmd_composer_script") and row["subtype"] == "lenient":
        return False
    if row["ctype"] == "cmd_cargo_alias" and row["target"] != "xtask":
        return False
    if row["ctype"] == "cmd_script" and row["attrs"].get("bare"):
        return False
    return True


def load(name: str) -> list[dict]:
    p = OUT_DIR / name
    return [json.loads(l) for l in p.read_text().splitlines() if l.strip()] if p.exists() else []


def share(rows: list[dict], pred) -> dict:
    k, n = sum(1 for r in rows if pred(r)), len(rows)
    p, lo, hi = wilson(k, n)
    bp, blo, bhi = cluster_bootstrap_share([(r["repo"], int(pred(r)), 1) for r in rows])
    return {"k": k, "n": n, "share": p, "wilson95": [lo, hi], "repo_bootstrap95": [blo, bhi], "n_repos": len({r["repo"] for r in rows})}


def rq1(claims: list[dict], files: list[dict]) -> dict:
    keep_files = {(f["repo"], f["path"]) for f in files if not f["near_duplicate"]}
    claims = [c for c in claims if (c["repo"], c["file"]) in keep_files]
    out: dict = {"n_claims_extracted": len(claims), "n_files": len(keep_files), "n_repos_with_file": len({r for r, _ in keep_files})}
    out["verdicts"] = dict(Counter(c["verdict"] for c in claims))
    out["nc_reasons"] = dict(Counter(c["reason"] for c in claims if c["verdict"] == "nc").most_common())
    out["false_reasons"] = dict(Counter(c["reason"] for c in claims if c["verdict"] == "false").most_common())
    out["true_reasons"] = dict(Counter(c["reason"] for c in claims if c["verdict"] == "true").most_common())
    out["by_ctype_verdict"] = {t: dict(Counter(c["verdict"] for c in claims if c["ctype"] == t)) for t in sorted({c["ctype"] for c in claims})}
    checkable = [c for c in claims if c["verdict"] in ("true", "false")]
    fals = [c for c in checkable if falsifiable(c)]
    isfalse = lambda c: c["verdict"] == "false"
    out["false_share_all_checkable"] = share(checkable, isfalse)
    out["false_share_falsifiable"] = share(fals, isfalse)
    out["false_share_strict_exact_only"] = share([c for c in fals if c["verdict"] == "false" or c["reason"] in ("exact", "filter", "hint")], isfalse)
    out["by_group"] = {g: share([c for c in fals if group_of(c) == g], isfalse) for g in GROUPS}
    out["by_subgroup"] = {g: share([c for c in fals if subgroup_of(c) == g], isfalse) for g in SUBGROUPS}
    out["extracted_by_group"] = {g: dict(Counter(c["verdict"] for c in claims if group_of(c) == g)) for g in GROUPS}
    out["path_false_share_all_extracted_paths"] = share([c for c in claims if c["ctype"] == "path"], isfalse)
    out["path_missing_before_filters"] = share(
        [c for c in claims if c["ctype"] == "path" and c["subtype"] != "bare" and not c["attrs"].get("pre_nc")],
        lambda c: c["verdict"] == "false" or (c["verdict"] == "nc" and c["reason"] in ("placeholder", "hedged", "unanchored", "ignored", "generated", "cwd_unknown", "bare_missing")),
    )
    per_file_n = defaultdict(lambda: Counter())
    for c in claims:
        per_file_n[(c["repo"], c["file"])][group_of(c)] += 1
    out["files_with_at_least_one"] = {g: sum(1 for v in per_file_n.values() if v[g]) for g in GROUPS}
    out["claims_per_file_median_among_files_with_any"] = {g: quantiles([v[g] for v in per_file_n.values() if v[g]])[1] for g in GROUPS}
    for g in GROUPS:
        pf = defaultdict(list)
        for c in fals:
            if group_of(c) == g:
                pf[(c["repo"], c["file"])].append(c)
        k = sum(1 for cl in pf.values() if any(isfalse(c) for c in cl))
        pp, lo, hi = wilson(k, len(pf))
        out[f"files_with_false_claim_{g}"] = {"k": k, "n": len(pf), "share": pp, "wilson95": [lo, hi]}
        pr = defaultdict(list)
        for c in fals:
            if group_of(c) == g:
                pr[c["repo"]].append(c)
        k = sum(1 for cl in pr.values() if any(isfalse(c) for c in cl))
        pp, lo, hi = wilson(k, len(pr))
        out[f"repos_with_false_claim_{g}"] = {"k": k, "n": len(pr), "share": pp, "wilson95": [lo, hi]}
    out["by_ctype"] = {t: share([c for c in fals if c["ctype"] == t], isfalse) for t in sorted({c["ctype"] for c in fals})}
    out["by_path_subtype"] = {s: share([c for c in fals if c["ctype"] == "path" and c["subtype"] == s], isfalse) for s in ("inline", "link", "import", "cmdarg")}
    out["by_band"] = {b: share([c for c in fals if c["band"] == b], isfalse) for b in ("small", "mid", "popular")}
    out["by_file_type"] = {t: share([c for c in fals if c["file_type"] == t], isfalse) for t in sorted({c["file_type"] for c in fals})}
    # per file and per repository
    per_file: dict[tuple, list[dict]] = defaultdict(list)
    for c in fals:
        per_file[(c["repo"], c["file"])].append(c)
    k = sum(1 for cl in per_file.values() if any(isfalse(c) for c in cl))
    p, lo, hi = wilson(k, len(per_file))
    out["files_with_checkable_claim"] = len(per_file)
    out["files_with_false_claim"] = {"k": k, "n": len(per_file), "share": p, "wilson95": [lo, hi]}
    per_repo: dict[str, list[dict]] = defaultdict(list)
    for c in fals:
        per_repo[c["repo"]].append(c)
    k = sum(1 for cl in per_repo.values() if any(isfalse(c) for c in cl))
    p, lo, hi = wilson(k, len(per_repo))
    out["repos_with_false_claim"] = {"k": k, "n": len(per_repo), "share": p, "wilson95": [lo, hi]}
    for band in ("small", "mid", "popular"):
        sub = {r: cl for r, cl in per_repo.items() if cl[0]["band"] == band}
        k = sum(1 for cl in sub.values() if any(isfalse(c) for c in cl))
        p, lo, hi = wilson(k, len(sub))
        out[f"repos_with_false_claim_{band}"] = {"k": k, "n": len(sub), "share": p, "wilson95": [lo, hi]}
    out["claims_per_file_quartiles"] = quantiles([len(v) for v in per_file.values()])
    return out


def km_summary(durations: list[float], events: list[int], label: str) -> dict:
    kmf = KaplanMeierFitter()
    kmf.fit(durations, events, label=label)
    med = kmf.median_survival_time_
    out = {"n": len(durations), "events": int(sum(events)), "median_days": None if med == float("inf") else float(med)}
    for t in (30, 90, 180, 365):
        if durations and max(durations) >= t:
            s = float(kmf.predict(t))
            ci = kmf.confidence_interval_survival_function_
            row = ci[ci.index <= t].iloc[-1]
            out[f"S({t}d)"] = [s, float(row.iloc[0]), float(row.iloc[1])]
            out[f"at_risk({t}d)"] = int(sum(1 for d in durations if d >= t))
    return out


def history(rows: list[dict], repos: list[dict], keep_files: set) -> tuple[dict, dict]:
    bad = {r["full_name"] for r in repos if r.get("error") or (r.get("stats") or {}).get("timeout")}
    rows = [r for r in rows if r["repo"] not in bad and (r["repo"], r["file"]) in keep_files]
    out: dict = {"n_repos": len({r["repo"] for r in rows}), "n_claims": len(rows), "repos_failed_or_timeout": len(bad)}
    out["born_verdict"] = dict(Counter(r["born_verdict"] for r in rows))
    born_tf = [r for r in rows if r["born_verdict"] in ("true", "false") and falsifiable(r)]
    out["born_false_share_falsifiable"] = share(born_tf, lambda r: r["born_verdict"] == "false")
    out["born_false_reasons"] = dict(Counter(r["born_reason"] for r in rows if r["born_verdict"] == "false"))
    surv = [r for r in rows if r["born_verdict"] == "true" and not r["truncated"]]
    out["born_true_n"] = len(surv)
    out["born_true_truncated_excluded"] = sum(1 for r in rows if r["born_verdict"] == "true" and r["truncated"])
    out["events"] = dict(Counter(r["event"] for r in surv))
    out["removed_true_cochange"] = sum(1 for r in surv if r["event"] == "removed_true" and r["cochange"])
    out["removed_true_moved_to_other_file"] = sum(1 for r in surv if r["event"] == "removed_true" and r["moved"])
    out["observed_days_quartiles"] = quantiles([r["observed_days"] for r in surv])
    out["km"] = {}
    out["by_group"] = {}
    series = {}
    for g in list(GROUPS) + list(SUBGROUPS) + ["all"]:
        sub = [r for r in surv if g == "all" or group_of(r) == g or subgroup_of(r) == g]
        if not sub:
            continue
        d = [r["event_days"] for r in sub]
        e = [1 if r["event"] == "became_false" else 0 for r in sub]
        out["km"][g] = km_summary(d, e, g) | {"n_repos": len({r["repo"] for r in sub})}
        series[g] = (d, e)
        months = sum(d) / 30.4375
        ev = sum(e)
        gr = [r for r in rows if g == "all" or group_of(r) == g or subgroup_of(r) == g]
        became = [r for r in sub if r["event"] == "became_false"]
        fixed = [r for r in became if r["repair"] != "still_false"]
        rate = cluster_bootstrap_share([(r["repo"], 1 if r["event"] == "became_false" else 0, 1) for r in sub])
        # rate per 100 claim-months with a repository bootstrap (ratio of sums)
        import random as _r

        by_repo = defaultdict(lambda: [0, 0.0])
        for r in sub:
            by_repo[r["repo"]][0] += r["event"] == "became_false"
            by_repo[r["repo"]][1] += r["event_days"] / 30.4375
        units, rg, bs = list(by_repo.values()), _r.Random(5), []
        for _ in range(2000):
            k = m = 0.0
            for _ in range(len(units)):
                u = units[rg.randrange(len(units))]
                k += u[0]
                m += u[1]
            if m:
                bs.append(100 * k / m)
        bs.sort()
        fx = wilson(len(fixed), len(became))
        out["by_group"][g] = {
            "claims_with_history": len(gr), "born_verdict": dict(Counter(r["born_verdict"] for r in gr)),
            "born_true_followed": len(sub), "n_repos": len({r["repo"] for r in sub}),
            "events": dict(Counter(r["event"] for r in sub)),
            "became_false_share": {"k": ev, "n": len(sub), "share": rate[0], "repo_bootstrap95": [rate[1], rate[2]]},
            "claim_months_at_risk": round(months, 1),
            "stale_per_100_claim_months": 100 * ev / months if months else None,
            "stale_per_100_claim_months_repo_bootstrap95": [bs[int(0.025 * len(bs))], bs[int(0.975 * len(bs))]] if bs else None,
            "follow_up_days_quartiles": quantiles(d),
            "days_to_false_quartiles_events_only": quantiles([r["event_days"] for r in became]),
            "repaired": {"k": len(fixed), "n": len(became), "share": fx[0], "wilson95": [fx[1], fx[2]]},
            "repair_kind": dict(Counter(r["repair"] for r in became)),
            "repair_same_commit_or_day": sum(1 for r in fixed if r["repair_days"] < 1),
            "repair_days_quartiles_repaired_only": quantiles([r["repair_days"] for r in fixed]),
            "unrepaired_age_days_quartiles": quantiles([r["repair_days"] for r in became if r["repair"] == "still_false"]),
            "repos_with_unrepaired": len({r["repo"] for r in became if r["repair"] == "still_false"}),
            "born_false": sum(1 for r in gr if r["born_verdict"] == "false"),
            "born_false_fate": dict(Counter(r["repair"] for r in gr if r["born_verdict"] == "false")),
        }
        if became:
            dd = [r["repair_days"] for r in became]
            ee = [0 if r["repair"] == "still_false" else 1 for r in became]
            out["by_group"][g]["repair_km"] = km_summary(dd, ee, "repair")
            series[f"repair_{g}"] = (dd, ee)
    # competing risks: became false vs removed from the note while still true
    d = [r["event_days"] for r in surv]
    code = [1 if r["event"] == "became_false" else 2 if r["event"] == "removed_true" else 0 for r in surv]
    cif = {}
    if d and any(code):
        import warnings

        for ev, name in ((1, "became_false"), (2, "removed_true")):
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                aj = AalenJohansenFitter(calculate_variance=False, seed=1)
                aj.fit(d, code, event_of_interest=ev)
            cdf = aj.cumulative_density_
            cif[name] = {f"{t}d": float(cdf[cdf.index <= t].iloc[-1, 0]) for t in (30, 90, 180, 365) if max(d) >= t}
            series[f"cif_{name}"] = (list(cdf.index), list(cdf.iloc[:, 0]))
    out["cumulative_incidence"] = cif

    # repair
    became = [r for r in rows if r["event"] == "became_false"]
    out["repair_after_becoming_false"] = dict(Counter(r["repair"] for r in became))
    if became:
        d = [r["repair_days"] for r in became]
        e = [0 if r["repair"] == "still_false" else 1 for r in became]
        out["repair_km"] = km_summary(d, e, "repair") | {"n_repos": len({r["repo"] for r in became})}
        out["repair_days_of_repaired_quartiles"] = quantiles([r["repair_days"] for r in became if r["repair"] != "still_false"])
        out["still_false_age_days_quartiles"] = quantiles([r["repair_days"] for r in became if r["repair"] == "still_false"])
        series["repair"] = (d, e)
    bornf = [r for r in rows if r["born_verdict"] == "false"]
    out["born_false_fate"] = dict(Counter(r["repair"] for r in bornf))
    if bornf:
        d = [r["repair_days"] for r in bornf]
        e = [0 if r["repair"] == "still_false" else 1 for r in bornf]
        out["born_false_repair_km"] = km_summary(d, e, "born false")
        series["repair_born_false"] = (d, e)
    return out, series


# --------------------------------------------------------------------------- figures


def _style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(C["axis"])
    ax.tick_params(colors=C["ink2"], labelsize=9)
    ax.grid(axis="y", color=C["grid"], linewidth=0.8)
    ax.set_axisbelow(True)


def _save(fig, name):
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    fig.savefig(FIG_DIR / f"{name}.png", dpi=180, bbox_inches="tight", facecolor="white")
    fig.savefig(FIG_DIR / f"{name}.svg", bbox_inches="tight", facecolor="white")
    plt.close(fig)


def census_of_false(r1: dict) -> dict:
    """Reading check (by a language model) of the checker's "false" verdicts (validation/pilot_census_labels.jsonl), per group.

    Commands and versions: every false verdict was read. Paths: a random sample was read, so the
    number of real errors is scaled up from the sample share.
    """
    path = ROOT / "validation" / "pilot_census_labels.jsonl"
    if not path.exists():
        return {}
    labels = [json.loads(line) for line in path.read_text().splitlines() if line.strip()]
    out = {}
    for g, src in [(g, r1["by_group"]) for g in GROUPS] + [(g, r1["by_subgroup"]) for g in SUBGROUPS]:
        rows = [x for x in labels if (group_of(x) if g in GROUPS else subgroup_of(x)) == g]
        if not rows or not src[g]["n"]:
            continue
        real, checked, k, n = sum(1 for x in rows if x["real_error"]), len(rows), src[g]["k"], src[g]["n"]
        _, lo, hi = wilson(real, checked)
        out[g] = {"false_verdicts": k, "checked_by_hand": checked, "real": real, "share_real": real / checked, "share_real_wilson95": [lo, hi],
                  "complete": checked >= k, "estimated_real_errors": real / checked * k, "falsifiable_claims": n,
                  "real_error_share_of_falsifiable": real / checked * k / n,
                  "real_error_share_range_from_wilson": [lo * k / n, hi * k / n] if checked < k else None}
    return out


def fig_survival(h: dict, series: dict):
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    for (g, (color, ls)) in zip(GROUPS, STYLES):
        if g not in series:
            continue
        d, e = series[g]
        kmf = KaplanMeierFitter().fit(d, e)
        sf = kmf.survival_function_
        ci = kmf.confidence_interval_survival_function_
        ax.step(sf.index, sf.iloc[:, 0] * 100, where="post", color=color, linestyle=ls, linewidth=2)
        ax.fill_between(ci.index, ci.iloc[:, 0] * 100, ci.iloc[:, 1] * 100, step="post", color=color, alpha=0.10, linewidth=0)
        k = h["km"][g]
        short = {"path": "Paths", "command": "Commands", "version": "Stated versions"}[g]
        ax.plot([], [], color=color, linestyle=ls, linewidth=2, label=f"{short}  (n={k['n']} claims, {k['events']} became false, {k['n_repos']} repos)")
    ax.set_xlim(0, 365)
    ax.set_ylim(50, 100.5)
    ax.set_xlabel("Days since the claim was first written", fontsize=9, color=C["ink2"])
    ax.set_ylabel("Claims still true (%)", fontsize=9, color=C["ink2"])
    ax.set_title("Pilot estimate: how long a true claim stays true (Kaplan-Meier, 95% band)", fontsize=11, color=C["ink"], loc="left", pad=58)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left", bbox_to_anchor=(-0.01, 1.0), borderaxespad=0.2)
    _style(ax)
    fig.text(0.125, -0.03, "Claims removed from the note while still true, and claims still true at the end, are censored. Bands ignore clustering\n"
             "by repository. \"Became false\" is the checker's verdict; these events were not checked by reading.", fontsize=7.5, color=C["ink2"], va="top")
    _save(fig, "survival_by_type")


def fig_repair(h: dict, series: dict):
    items = [(f"repair_{g}", lab, st) for (g, lab), st in zip((("path", "Paths"), ("command", "Commands"), ("version", "Stated versions")), STYLES) if f"repair_{g}" in series]
    if not items:
        return
    fig, ax = plt.subplots(figsize=(7.6, 4.6))
    for key, lab, (color, ls) in items:
        d, e = series[key]
        kmf = KaplanMeierFitter().fit(d, e)
        cd = 1 - kmf.survival_function_
        ci = 1 - kmf.confidence_interval_survival_function_
        ax.step(cd.index, cd.iloc[:, 0] * 100, where="post", color=color, linestyle=ls, linewidth=2, label=f"{lab}  (n={len(d)} claims that became false, {sum(e)} repaired or removed)")
        ax.fill_between(ci.index, ci.iloc[:, 0] * 100, ci.iloc[:, 1] * 100, step="post", color=color, alpha=0.10, linewidth=0)
    ax.set_xlim(0, 180)
    ax.set_ylim(0, 100)
    ax.set_xlabel("Days since the claim became false", fontsize=9, color=C["ink2"])
    ax.set_ylabel("False claims repaired or removed (%)", fontsize=9, color=C["ink2"])
    ax.set_title("Pilot estimate: how long a false claim stays in the note (1 - Kaplan-Meier, 95% band)", fontsize=11, color=C["ink"], loc="left", pad=58)
    ax.legend(frameon=False, fontsize=8.5, loc="lower left", bbox_to_anchor=(-0.01, 1.0), borderaxespad=0.2)
    _style(ax)
    _save(fig, "time_to_repair")


POLICY_ROWS = [("never", "Never check"), ("age>180d", "Line older than 180 days"), ("age>90d", "Line older than 90 days"), ("age>30d", "Line older than 30 days"),
               ("target-touched", "Mentioned file changed since"), ("every-200-commits", "Scheduled, every 200 commits"),
               ("every-50-commits", "Scheduled, every 50 commits"), ("every-10-commits", "Scheduled, every 10 commits"), ("check-at-use", "Check at every use")]


def fig_policy(pol: dict):
    src = pol["by_kind_born_true_only"]  # claims that were true when written: "false" means it rotted
    kinds = [k for k in ("path", "command", "version") if k in src]
    if not kinds:
        return
    names = {"path": "Paths", "command": "Commands", "version": "Stated versions"}
    fig, axes = plt.subplots(1, len(kinds), figsize=(4.3 * len(kinds) + 1.6, 4.9), sharey=True, squeeze=False)
    for ax, k in zip(axes[0], kinds):
        res, tot = src[k], src[k]["_totals"]
        for y, (key, _) in enumerate(POLICY_ROWS):
            r = res[key]
            lo, hi = r["recall_ci95"]
            ax.plot([lo * 100, hi * 100], [y, y], color=C["blue"], linewidth=2, solid_capstyle="round")
            ax.plot([r["recall"] * 100], [y], "o", color=C["blue"], markersize=8, markeredgecolor="white", markeredgewidth=1.5, zorder=3)
            if key.startswith("every"):
                cost = "runs on a schedule"
            else:
                cost = f"{100 * r['checks_run_at_uses'] / tot['use_claim_pairs']:.0f} checks per 100 uses"
            ax.text(112, y, cost, va="center", fontsize=8, color=C["ink2"])
        ax.set_xlim(-4, 190)
        ax.set_xticks([0, 25, 50, 75, 100])
        ax.set_ylim(-0.6, len(POLICY_ROWS) - 0.4)
        ax.set_xlabel("Stale claims flagged before use (recall, %)", fontsize=9, color=C["ink2"], loc="left")
        ax.set_title(f"{names[k]}\n{tot['false_pairs']:,} stale of {tot['use_claim_pairs']:,} claim uses, {tot['repos_with_false_pair']} repos with a stale one",
                     fontsize=9, color=C["ink"], loc="left")
        _style(ax)
        ax.grid(axis="y", visible=False)
        ax.grid(axis="x", color=C["grid"], linewidth=0.8)
        ax.axvline(100, color=C["axis"], linewidth=0.8)
    axes[0][0].set_yticks(range(len(POLICY_ROWS)))
    axes[0][0].set_yticklabels([lab for _, lab in POLICY_ROWS], fontsize=9, color=C["ink"])
    fig.suptitle("Pilot feasibility test: what each invalidation policy catches, and what it costs (claims that were true when written)",
                 fontsize=11, color=C["ink"], x=0.01, ha="left")
    fig.text(0.01, -0.02, "Line: 95% interval, bootstrap over repositories. \"Stale\" is the checker's verdict and was not checked by reading. "
             "20 random use points per instruction file.", fontsize=7.5, color=C["ink2"], va="top")
    fig.tight_layout()
    _save(fig, "policy_replay")


def main(argv: list[str]) -> None:
    from .policy import replay

    files = load("files.jsonl")
    keep = {(f["repo"], f["path"]) for f in files if not f["near_duplicate"]}
    r1 = rq1(load("claims_head.jsonl"), files)
    r1["files_total"] = len(files)
    r1["files_mirror_within_repo"] = sum(1 for f in files if f.get("mirror_of"))
    r1["files_cross_repo_duplicate"] = sum(1 for f in files if f.get("cross_repo_duplicate"))
    r1["files_with_generated_marker"] = sum(1 for f in files if f.get("generated_marker") and not f["near_duplicate"])
    hist_rows, hist_repos, hist_files = load("claims_history.jsonl"), load("repos_history.jsonl"), load("files_history.jsonl")
    h, series = history(hist_rows, hist_repos, keep)
    bad = {r["full_name"] for r in hist_repos if r.get("error") or (r.get("stats") or {}).get("timeout")}
    pol = replay([r for r in hist_rows if r["repo"] not in bad and (r["repo"], r["file"]) in keep],
                 [f for f in hist_files if f["repo"] not in bad and (f["repo"], f["file"]) in keep]) if hist_rows else {}
    cen = census_of_false(r1)
    (OUT_DIR / "pilot_numbers.json").write_text(json.dumps({"rq1": r1, "census_of_false_verdicts": cen, "history": h, "policy": pol}, indent=1))
    if series:
        fig_survival(h, series)
        fig_repair(h, series)
    if pol:
        fig_policy(pol)
    print(json.dumps({"rq1": r1, "census_of_false_verdicts": cen, "history": h, "policy": pol}, indent=1))


if __name__ == "__main__":
    main(sys.argv[1:])
