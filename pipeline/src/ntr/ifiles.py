"""What counts as a coding-agent instruction file, decided from its path alone."""

from __future__ import annotations

import re

# Instruction files under these directory names are not about the repository
# that contains them (vendored code, test data, templates meant to be copied).
EXCLUDED_DIRS = frozenset(
    {
        "node_modules", "vendor", "vendors", "third_party", "third-party", "thirdparty",
        "testdata", "fixtures", "__fixtures__", "fixture", "test", "tests", "__tests__",
        "examples", "example", "samples", "sample", "templates", "template", "dist",
        "build", ".git", "snapshots", "__snapshots__", "archive", "archived", "deprecated",
    }
)

_BASENAME_TYPES = {
    "agents.md": "AGENTS.md",
    "claude.md": "CLAUDE.md",
    "gemini.md": "GEMINI.md",
    ".cursorrules": ".cursorrules",
    ".windsurfrules": ".windsurfrules",
    ".clinerules": ".clinerules",
}
_MDC = re.compile(r"(^|/)\.cursor/rules/.+\.mdc$")
_COPILOT_SCOPED = re.compile(r"^\.github/instructions/.+\.instructions\.md$")
_CLINE_DIR = re.compile(r"(^|/)\.clinerules/[^/]+\.md$")


def classify(path: str) -> str | None:
    """Return the instruction-file type of ``path`` or None.

    Paths under an excluded directory (vendored, fixtures, templates...) are
    never instruction files for this study.
    """
    parts = path.split("/")
    if any(p.lower() in EXCLUDED_DIRS for p in parts[:-1]):
        return None
    base = parts[-1].lower()
    if path == ".github/copilot-instructions.md":
        return "copilot-instructions.md"
    if _COPILOT_SCOPED.match(path):
        return "copilot-scoped"
    if _MDC.search(path):
        return ".cursor/rules/*.mdc"
    if _CLINE_DIR.search(path):
        return ".clinerules"
    return _BASENAME_TYPES.get(base)
