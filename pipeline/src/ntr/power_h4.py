"""Power of H4 when the full sample is half cohort and half fresh repositories.

power.py treats the calibration slice as the population. The pilot repositories, processed again under the same grammar,
show a larger difference by use, so the same calculation is repeated with half of the repositories drawn from each set.

    python -m ntr.power_h4 COHORT_RUN FRESH_RUN
"""
from __future__ import annotations

import json
import sys

import numpy as np

from . import study
from .paths import DATA_DIR
from .power import FAMILY, MARGIN, power

SIZES = (1000, 2000, 3000, 4000, 6000, 9000)


def per_repository(run: str, kind: str = "path") -> np.ndarray:
    vec: dict = {}
    study.run([run], with_cox=False, vectors=vec)
    c = vec[("replay", f"commits/agent/{kind}")]
    return np.array([c["policies"]["trigger-struct+check"][2] - c["policies"]["ttl-7d"][2], c["uses"]], dtype=float)


def main(cohort: str, fresh: str) -> None:
    study.B_CURVE, study.DRAWS = 10, 1000
    sets = [per_repository(cohort), per_repository(fresh)]
    rng, out = np.random.default_rng(20), {}
    for n in SIZES:
        draws = np.array([[(lambda d, u: (d.sum() / u.sum(), (d[u > 0] / u[u > 0]).mean()))(
            *np.concatenate([s[:, rng.integers(0, s.shape[1], n // 2)] for s in sets], axis=1))] for _ in range(20000)])[:, 0]
        for name, v in zip(("by use", "by repository"), draws.T):
            est, sd = float(v.mean()), float(v.std())
            out.setdefault(name, {})[n] = round(power(est - study.H4_MARGIN, sd * MARGIN, 0.05 / FAMILY), 3)
            print(f"{n} {name}: difference {est:+.4f}, standard error {sd:.4f}; power at the strict level {power(est - study.H4_MARGIN, sd * MARGIN, 0.05 / FAMILY):.2f}"
                  f" (without the factor {MARGIN}: {power(est - study.H4_MARGIN, sd, 0.05 / FAMILY):.2f}), at 0.05: {power(est - study.H4_MARGIN, sd * MARGIN, 0.05):.2f}")

    (DATA_DIR / "stream" / "power_h4.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:3])
