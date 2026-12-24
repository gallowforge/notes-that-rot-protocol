"""The independent settling program: its rules on made-up trees and files, and that it shares no code with the checker."""

import ast
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1] / "independent"
sys.path.insert(0, str(HERE))
import settle  # noqa: E402

FILE, DIR, LINK = ("100644", "x"), ("040000", "x"), ("160000", "x")


def tree(*paths: str, links: tuple = ()) -> dict:
    t = {p: FILE for p in paths}
    for p in paths:
        while "/" in p:
            p = p.rsplit("/", 1)[0]
            t[p + "/"] = DIR
    return t | {p: LINK for p in links}


def item(target: str, ctype: str = "path", file: str = "AGENTS.md", text: str = "", **kw) -> dict:
    return {"target": target, "ctype": ctype, "file": file, "text": text or target, "wd": None} | kw


class Fake:
    """Two commits in memory: 'a' before, 'b' after."""

    def __init__(self, a: dict, b: dict):
        self.c = {"a": a, "b": b}

    def tree(self, sha):
        self.c[sha].setdefault("tree", tree(*[p for p in self.c[sha] if p != "tree"]))
        return self.c[sha]["tree"]

    def read(self, sha, paths):
        return {p: self.c[sha][p] for p in paths if p in self.c[sha] and p != "tree"}

    def parent(self, sha):
        return {"b": "a"}.get(sha)


def test_no_shared_code():
    mods = set()
    for n in ast.walk(ast.parse((HERE / "settle.py").read_text())):
        mods |= {a.name.split(".")[0] for a in n.names} if isinstance(n, ast.Import) else {(n.module or ".").split(".")[0]} if isinstance(n, ast.ImportFrom) else set()
    assert mods <= set(sys.stdlib_module_names) | {"__future__"}, mods


def test_paths():
    t = tree("src/a/Button.tsx", "docs/x.md", "pkg/one/two.h", "pkg/one/two.cpp")
    p = lambda x, **k: settle.place(t, item(x, **k), x)[0]
    assert p("src/a/Button.tsx") == p("./docs/") == p("docs/x.md#L4") == "true"
    assert p("a/Button.tsx") == p("other/Button.tsx") == p("src/a/button.tsx") == "unsettled"  # the name exists somewhere: a reader decides
    assert p("src/gone.ts") == "false"
    assert p("one/two.h/cpp", file="pkg/AGENTS.md") == "true" and p("two.h/cpp") == "unsettled"
    assert p("test/.../e2e") == p("<name>/x") == "unsettled"
    assert p("routes/auth.", text="routes/auth.*") == "unsettled"
    assert settle.place(tree("x", links=("core",)), item("core/a.kt"), "core/a.kt")[0] == "unsettled"
    assert settle.place(tree("x", links=("core",)), item("gone.kt"), "gone.kt")[0] == "unsettled"


def test_commands():
    d = settle.defines
    assert d("cmd_make", "lint", "lint: deps\n\techo") == "yes" == d("cmd_make", "lint", ".PHONY: x\nfmt lint:\n") and d("cmd_make", "lint", "LINT := 1\nlint-all:\n") == "no"
    assert d("cmd_make", "lint", "include mk/a.mk\n") == "computed" and d("cmd_make", "lint", "lint := x\n") == "no"
    assert d("cmd_just", "test", "test arg='1': build\n") == "yes" and d("cmd_task", "lint", "tasks:\n  lint:\n") == "yes"
    f = Fake({"AGENTS.md": "", "package.json": '{"scripts":{"a":"x"},"devDependencies":{"vitest":"1"}}', "web/package.json": '{"scripts":{"b":"x"}}'}, {})
    c = lambda x, **k: settle.command(f, "a", item(x, "cmd_pkg_script", **k))[0]
    assert c("a") == "true" == c("b", file="web/AGENTS.md") == c("b", wd="web") and c("b") == "unsettled" == c("vitest") == c("a", text="npm run a -w packages/admin") and c("zz") == "false"


def test_versions():
    f = Fake({"package-lock.json": '{"packages":{"node_modules/react":{"version":"19.1.0"},"node_modules/vue":{"version":"3.4.1"}}}', "package.json": '{"peerDependencies":{"react":">=18"}}', ".nvmrc": "v22.1\n", "go.mod": "module x\ngo 1.24.0\n"}, {})
    v = lambda x: settle.version(f, "a", item(x, "version"))[0]
    assert v("react@19") == v("vue@3") == v("node@22") == v("go@1.24") == "true"
    assert v("node@20") == v("vue@2") == "false" and v("react@18") == v("vue@3.2") == v("go@1.23+") == v("java@17") == "unsettled"


def test_changes():
    def ch(before, after, it):
        return settle.change(Fake(before, after), it | {"commit": "b"})["answer"]

    note, i = "Look in `src/a.ts`.", item("src/a.ts", text="`src/a.ts`", line_text="Look in `src/a.ts`.")
    old = {"AGENTS.md": note, "src/a.ts": "", "z": ""}
    assert ch(old, {"AGENTS.md": note, "z": ""}, i) == "real"
    assert ch(old, {"AGENTS.md": note, "lib/a.ts": ""}, i) == "real"  # moved, and the note still names the old place
    assert ch(old, {"AGENTS.md": "Look in `lib/a.ts`.", "lib/a.ts": ""}, i) == "corrected"
    assert ch(old, {"AGENTS.md": note, "src/a.ts": ""}, i) == "not_real"
    assert ch(old, {"AGENTS.md": "`src/a.ts` is gone.", "z": ""}, i) == "unsettled"  # reading decides
    assert ch(old, {"AGENTS.md": "See CLAUDE.md", "CLAUDE.md": note, "z": ""}, i) == "unsettled"
    assert ch({"AGENTS.md": note, "z": ""}, {"AGENTS.md": note, "y": ""}, i) == "unsettled"  # it was not there before either
