"""Figure: precision against sample size (PROTOCOL.md, section 4.6), from the files power.py and power_h4.py wrote.

    python -m ntr.power_figure
"""
from __future__ import annotations

import json

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from .paths import DATA_DIR, ROOT

INK, INK2, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
STYLE = {"path": ("#257de0", "-", "o"), "command": ("#f47230", "--", "s"), "version": ("#00b894", "-.", "^")}
CHOSEN = 4000


def main() -> None:
    E = json.loads((DATA_DIR / "stream" / "power.json").read_text())["estimates"]
    H = json.loads((DATA_DIR / "stream" / "power_h4.json").read_text())["by use"]
    fig, axes = plt.subplots(1, 3, figsize=(11, 3.7))
    panels = (("Rate of going stale, all follow-up", "half-width of the interval, % of the rate", "rate over all follow-up, {}", 25),
              ("Recall of a 30-day time-to-live,\nby repository", "half-width of the interval, points", "recall of ttl-30d by repository, {}", 3))
    for ax, (title, label, key, limit) in zip(axes, panels):
        for k, (c, ls, m) in STYLE.items():
            by = {int(n): 100 * v["half_width"] for n, v in E[key.format(k)]["by_size"].items() if int(n) >= 1000}
            ax.plot(list(by), list(by.values()), color=c, linestyle=ls, marker=m, markersize=5, linewidth=2, label=k)
        ax.set_title(title, loc="left", fontsize=10, color=INK)
        ax.set_ylabel(label, fontsize=9, color=INK2)
        ax.axhline(limit, color=INK2, linewidth=1, linestyle=":")
        if limit == 25:
            ax.text(9000, limit, "required for all kinds", ha="right", va="bottom", fontsize=8, color=INK2)
        else:
            ax.text(1000, limit - 0.1, "required\n(path)", ha="left", va="top", fontsize=8, color=INK2)
        ax.set_ylim(0)
    ax = axes[2]
    ax.plot([int(n) for n in H], [100 * v for v in H.values()], color=STYLE["path"][0], marker="o", markersize=5, linewidth=2)
    ax.axhline(80, color=INK2, linewidth=1, linestyle=":")
    ax.text(9000, 79, "required", ha="right", va="top", fontsize=8, color=INK2)
    ax.set_title("Power of the main test of RQ4 (H4),\npath claims, by use", loc="left", fontsize=10, color=INK)
    ax.set_ylabel("power, %", fontsize=9, color=INK2)
    ax.set_ylim(0, 104)
    for ax in axes:
        ax.axvline(CHOSEN, color=AXIS, linewidth=1, zorder=0)
        ax.set_xticks([2000, 4000, 6000, 9000], ["2,000", "4,000", "6,000", "9,000"])
        ax.tick_params(labelsize=8, colors=INK2, length=0)
        ax.grid(axis="y", color=GRID, linewidth=0.8)
        ax.set_axisbelow(True)
        for s in ("top", "right", "left"):
            ax.spines[s].set_visible(False)
        ax.spines["bottom"].set_color(AXIS)
        ax.set_xlabel("new repositories (chosen: 4,000)", fontsize=9, color=INK2)
    fig.legend(*axes[0].get_legend_handles_labels(), loc="upper left", ncol=3, frameon=False, fontsize=9, bbox_to_anchor=(0.03, 1.06))
    fig.tight_layout(w_pad=2.5)
    out = ROOT / "figures" / "protocol"
    out.mkdir(parents=True, exist_ok=True)
    for ext in ("png", "svg"):
        fig.savefig(out / f"precision_by_size.{ext}", dpi=180, bbox_inches="tight", facecolor="white")
    print(out / "precision_by_size.png")


if __name__ == "__main__":
    main()
