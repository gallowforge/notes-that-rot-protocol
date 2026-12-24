import math

from ntr.ifiles import classify
from ntr.stats import cluster_bootstrap_share, quantiles, wilson


def test_wilson_known_values():
    p, lo, hi = wilson(10, 100)
    assert p == 0.1 and abs(lo - 0.0552) < 1e-3 and abs(hi - 0.1744) < 1e-3
    p, lo, hi = wilson(0, 20)
    assert lo == 0.0 and abs(hi - 0.1611) < 1e-3
    assert math.isnan(wilson(0, 0)[0])


def test_cluster_bootstrap_is_wider_when_clustered():
    clustered = [("a", 1, 1)] * 50 + [("b", 0, 1)] * 50
    spread = [(f"r{i}", i % 2, 1) for i in range(100)]
    _, lo1, hi1 = cluster_bootstrap_share(clustered)
    p, lo2, hi2 = cluster_bootstrap_share(spread)
    assert p == 0.5 and (hi1 - lo1) > (hi2 - lo2)


def test_quantiles():
    assert quantiles([1, 2, 3, 4, 5]) == [2, 3, 4]


def test_instruction_file_classification():
    assert classify("AGENTS.md") == "AGENTS.md"
    assert classify("packages/web/CLAUDE.md") == "CLAUDE.md"
    assert classify(".github/copilot-instructions.md") == "copilot-instructions.md"
    assert classify(".cursor/rules/style.mdc") == ".cursor/rules/*.mdc"
    assert classify(".github/instructions/api.instructions.md") == "copilot-scoped"
    assert classify("templates/AGENTS.md") is None  # a template for other repositories
    assert classify("node_modules/x/AGENTS.md") is None
    assert classify("docs/agents.md") == "AGENTS.md"
    assert classify("README.md") is None
