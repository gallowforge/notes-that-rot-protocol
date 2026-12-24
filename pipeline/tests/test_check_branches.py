"""One case for every way a check can end that no other test reaches (second hostile reading of check.py).

The repository is a table in memory, so that every case states the whole tree it is judged against."""

import json

import pytest

from ntr import check as ck
from ntr.check import Listing, Tree, check, load_gitignore
from ntr.extract import Claim


class Files:
    """A commit given as {path: text}; a value may also be ("link", target) or ("submodule",)."""

    def __init__(self, files):
        self.rows, self.blobs = [], {}
        for i, (p, t) in enumerate(files.items()):
            oid = f"{i:040d}"
            mode, typ = ("120000", "blob") if t and t[0] == "link" else ("160000", "commit") if t == ("submodule",) else ("100644", "blob")
            self.rows.append((mode, typ, oid, p))
            self.blobs[oid] = (t if isinstance(t, str) else str(t)).encode()
        self.listing = Listing(self.rows)

    def ls_tree_all(self, commit):
        return self.rows

    def ls_paths(self, commit, paths):
        got = {p: self.listing.entries[p] for p in paths if p in self.listing.entries}
        return got | {p: ("040000", "tree", "") for p in paths if p in self.listing.dirs}

    def read_blobs(self, oids):
        return {o: self.blobs.get(o) for o in oids}


def tree(files, eager=False):
    return Tree(Files(files), "c", eager=eager)


def judge(files, ctype, target, subtype="", ifile="AGENTS.md", attrs=None, **kw):
    c = Claim(ifile, 1, target, ctype, target, subtype, attrs or {})
    out = []
    for eager in (False, True):  # the answer may not depend on how the tree is read
        t = tree(files, eager)
        v = check(c, t, ifile, load_gitignore(t), **kw)
        out.append((v.verdict, v.reason))
    assert out[0] == out[1]
    return out[0]


PKG = lambda name=None, scripts=(), **kw: json.dumps({"name": name, "scripts": {s: "x" for s in scripts}, **kw})


# ---- trees
def test_tree_lookups_outside_the_repository_and_of_odd_entries():
    t = tree({"a/b.py": "x", "l": ("link", "a/b.py"), "sub": ("submodule",)})
    assert t.kind("") is None and t.kind("/a") is None and t.kind("../a") is None
    assert t.read("l") is None and t.read("sub") is None and t.read("a") is None and t.read("a/b.py") == "x"
    assert t.listing.kind("sub") == "commit" and t.listing.kind("a") == "tree" and t.listing.kind("no") is None
    t.prime(["a/b.py"])  # nothing to look up once the listing is there
    assert t.entry("a") == ("040000", "tree", "") and t.entry("no") is None


def test_a_gitignore_that_cannot_be_parsed_ignores_nothing(monkeypatch):
    assert load_gitignore(tree({"a": "x"})) is None
    monkeypatch.setattr(ck.pathspec.PathSpec, "from_lines", lambda *a: 1 / 0)
    assert load_gitignore(tree({".gitignore": "x/"})) is None


def test_a_gitignore_that_fails_on_one_path_does_not_stop_the_check():
    class Broken:
        def match_file(self, p):
            raise ValueError(p)

    c = Claim("AGENTS.md", 1, "", "path", "src/no.py", "inline", {})
    assert check(c, tree({"src/a.py": "x"}), "AGENTS.md", Broken()).verdict == "false"
    assert check(c, tree({"src/a.py": "x"}), "AGENTS.md", lambda: None).verdict == "false"  # given as a function, called only when needed


# ---- paths
@pytest.mark.parametrize("files, target, subtype, attrs, kw, want", [
    ({"src/a.py": "x"}, "../../x.py", "link", {}, {}, ("nc", "outside_repo")),
    ({"src/a.py": "x"}, "/etc/x", "inline", {"pre_nc": "absolute"}, {}, ("nc", "absolute")),
    ({"src/a.py": "x"}, "/src", "inline", {"pre_nc": "absolute"}, {}, ("true", "root_slash")),
    ({"src/a.py": "x"}, "/src", "inline", {"pre_nc": "absolute"}, {"fuzzy": False}, ("nc", "absolute")),
    ({"src/a.py": "x"}, "/src/../src", "inline", {"pre_nc": "absolute"}, {}, ("nc", "absolute")),
    ({"lib": ("submodule",)}, "lib/x/y.py", "inline", {}, {}, ("nc", "submodule")),
    ({"src/a.py": "x"}, "src/b.py", "inline", {"cwd": None}, {}, ("nc", "cwd_unknown")),
    ({"web/src/a.py": "x"}, "src/a.py", "inline", {"cwd": "web"}, {}, ("true", "exact")),
    ({"src/a.py": "x"}, "src/a.py", "inline", {"cwd": "web"}, {}, ("true", "exact")),  # a named folder, but the path is given from the root
    ({"src/a.py": "x"}, "docs/a.py", "link", {"root_only": True}, {}, ("nc", "unanchored")),
    ({"docs/b.py": "x"}, "docs/a.py", "link", {"root_only": True}, {}, ("false", "missing")),
    ({"x/docs/a.py": "x", "docs/b.py": "x"}, "docs/a.py", "link", {"root_only": True}, {}, ("false", "missing")),  # nor is it looked for elsewhere
    ({"src/a.py": "x"}, "src/path/to/x.py", "inline", {}, {}, ("nc", "placeholder")),
    ({"src/a.py": "x"}, "src/b.py", "inline", {"hedged": True}, {}, ("nc", "hedged")),
    ({"src/b.py": "x"}, "src/b.py", "inline", {"hedged": True}, {}, ("true", "exact")),
    # a claim that was true once: names, hedges and unknown folders no longer excuse it, ignored and generated places still do
    ({"src/a.py": "x"}, "b.py", "bare", {}, {"anchored": True}, ("false", "missing")),
    ({"src/a.py": "x"}, "src/your_name.py", "inline", {}, {"anchored": True}, ("false", "missing")),
    ({"src/a.py": "x"}, "other/b.py", "inline", {}, {"anchored": True}, ("false", "missing")),
    ({"src/a.py": "x", ".gitignore": "gen.py"}, "src/gen.py", "inline", {}, {"anchored": True}, ("nc", "ignored")),
    ({"src/a.py": "x"}, "src/dist/b.py", "inline", {}, {"anchored": True}, ("nc", "generated")),
    # where it was found last counts, also when the search elsewhere is off
    ({"lib/src/b.py": "x"}, "src/b.py", "inline", {}, {"anchored": True, "hint": "lib/src/b.py", "fuzzy": False}, ("true", "hint")),
    ({"lib/src/b.py": "x"}, "src/b.py", "inline", {}, {"anchored": True, "fuzzy": False}, ("false", "missing")),
    ({"lib/src/b.py": "x"}, "src/b.py", "inline", {}, {"anchored": True}, ("true", "suffix")),
])
def test_paths(files, target, subtype, attrs, kw, want):
    assert judge(files, "path", target, subtype, attrs=attrs, **kw) == want


def test_a_tree_entry_is_not_looked_for_elsewhere_and_a_tree_without_a_top_level_says_nothing():
    f = {"src/a.py": "x", "docs/lib/a.py": "x"}
    assert judge(f, "path", "lib", "tree", attrs={"tree_top": ["src", "lib"]}) == ("false", "missing")
    assert judge(f, "path", "lib", "tree", attrs={"tree_top": []}) == ("nc", "tree_unanchored")
    assert judge(f, "path", "no", "tree", attrs={"tree_top": ["lib"], "tree_root": "docs"}) == ("false", "missing")  # the entries lie under the named folder


# ---- make
MK = "Makefile"


@pytest.mark.parametrize("files, attrs, kw, want", [
    ({"mk/a.mk": "go:\n\tx\n"}, {"file_arg": "mk/a.mk"}, {}, ("true", "exact")),
    ({MK: "a:\n\tx\n", "sub/Makefile": "go:\n\tx\n"}, {}, {}, ("true", "other_makefile")),
    ({MK: "a:\n\tx\n", "sub/Makefile": "go:\n\tx\n"}, {}, {"fuzzy": False}, ("false", "target_missing")),
    ({MK: "a:\n\tx\n", "sub/Makefile": "go:\n\tx\n"}, {}, {"fuzzy": False, "hint": "sub/Makefile"}, ("true", "exact")),
    ({"sub/Makefile": "go:\n\tx\n"}, {}, {"fuzzy": False}, ("nc", "no_exact")),
    ({MK: "a:\n\tx\n", "configure": "x"}, {}, {}, ("nc", "generated_makefile")),
    ({"src/a.c": "x"}, {}, {"anchored": True}, ("false", "manifest_gone")),
    ({MK: "a:\n\tx\n"}, {"cwd": None}, {}, ("nc", "cwd_unknown")),
    ({MK: "a:\n\tx\n"}, {"cwd": None}, {"anchored": True}, ("false", "target_missing")),
    ({MK: "a:\n\tx\n"}, {"hedged": True}, {}, ("nc", "hedged")),
    ({MK: "include $(X)\n", }, {}, {"anchored": True}, ("nc", "dynamic")),
    ({MK: "include gone.mk\n"}, {}, {}, ("nc", "dynamic")),  # an include that is not in the tree may define it
    ({MK: "include ../up.mk\n"}, {}, {}, ("nc", "dynamic")),
    ({MK: "include mk/*.mk\n", "mk/a.mk": "go:\n\tx\n"}, {}, {}, ("true", "exact")),
    ({MK: "include b.mk\n", "b.mk": "include Makefile\nb:\n\tx\n"}, {}, {}, ("false", "target_missing")),  # two files that include each other
])
def test_make(files, attrs, kw, want):
    assert judge(files, "cmd_make", "go", attrs=attrs, **kw) == want


def test_a_makefile_that_cannot_be_read_and_an_include_chain_that_is_too_long(monkeypatch):
    chain = {MK: "include 1.mk\n", **{f"{i}.mk": f"include {i + 1}.mk\n" for i in range(1, 6)}, "6.mk": "go:\n\tx\n"}
    assert ck._load_make(tree(chain), MK)[1] == [MK, "1.mk", "2.mk", "3.mk"]
    big = Files({MK: "go:\n\tx\n"})
    big.read_blobs = lambda oids: {o: None for o in oids}  # larger than the reader takes
    c = Claim("AGENTS.md", 1, "", "cmd_make", "go", "", {})
    assert check(c, Tree(big, "c"), "AGENTS.md").reason == "dynamic"


# ---- package.json
@pytest.mark.parametrize("files, subtype, attrs, kw, want", [
    ({"package.json": PKG("r", ["x"])}, "strict", {"filter": "@a/*"}, {}, ("nc", "filter_pattern")),
    ({"package.json": PKG("r"), "p/a/package.json": PKG("a", ["go"])}, "strict", {"filter": "./p/a/"}, {}, ("true", "filter")),
    ({"package.json": PKG("r"), "p/a/package.json": PKG("a", ["go"])}, "strict", {"filter": "a"}, {"hint": "p/a/package.json", "fuzzy": False}, ("true", "hint")),
    ({"package.json": PKG("r"), "p/a/package.json": PKG("other", ["go"])}, "strict", {"filter": "./p/a"}, {"hint": "p/a/package.json", "fuzzy": False}, ("true", "hint")),
    ({"package.json": PKG("r"), "p/a/package.json": PKG("a", ["go"])}, "strict", {"filter": "a"}, {"fuzzy": False}, ("nc", "no_exact")),
    ({"package.json": PKG("r")}, "strict", {"filter": "a"}, {"anchored": True, "hint": "p/a/package.json"}, ("false", "package_gone")),
    ({"package.json": PKG("r"), "p/a/package.json": PKG("a")}, "lenient", {"filter": "a"}, {}, ("nc", "lenient_missing")),
    ({"package.json": PKG("r"), "w/package.json": PKG("w", ["go"])}, "strict", {}, {"fuzzy": False}, ("false", "script_missing")),
    ({"package.json": PKG("r"), "w/package.json": PKG("w", ["go"])}, "strict", {}, {"fuzzy": False, "hint": "w/package.json"}, ("true", "exact")),
    ({"a": "x"}, "strict", {}, {"fuzzy": False}, ("nc", "no_exact")),
    ({"a": "x"}, "strict", {}, {}, ("nc", "no_manifest")),
    ({"a": "x"}, "strict", {}, {"anchored": True}, ("false", "manifest_gone")),
    ({"package.json": "{oops"}, "strict", {}, {}, ("nc", "unparseable")),
    ({"package.json": "[1]"}, "strict", {}, {}, ("nc", "unparseable")),
    ({"package.json": PKG("r")}, "strict", {}, {"anchored": True}, ("false", "script_missing")),
    ({"package.json": PKG("r")}, "strict", {"recursive": True}, {}, ("nc", "recursive_or_optional")),
    ({"package.json": PKG("r")}, "strict", {"cwd": None}, {}, ("nc", "cwd_unknown")),
    ({"package.json": PKG("r")}, "strict", {"hedged": True}, {}, ("nc", "hedged")),
])
def test_package_scripts(files, subtype, attrs, kw, want):
    assert judge(files, "cmd_pkg_script", "go", subtype, attrs=attrs, **kw) == want


# ---- just, task, cargo
@pytest.mark.parametrize("files, ctype, target, attrs, kw, want", [
    ({"justfile": "a:\n  x\n"}, "cmd_just", "m::go", {}, {}, ("nc", "module_recipe")),
    ({"justfile": "import 'b.just'\n", "b.just": "go:\n  x\n"}, "cmd_just", "go", {}, {}, ("true", "exact")),
    ({"justfile": "import 'no.just'\n"}, "cmd_just", "go", {}, {}, ("nc", "dynamic")),
    ({"justfile": "import '../../b.just'\n"}, "cmd_just", "go", {}, {}, ("nc", "dynamic")),
    ({"justfile": "mod m\n"}, "cmd_just", "go", {}, {}, ("nc", "dynamic")),
    ({"justfile": "a:\n  x\n", "w/justfile": "go:\n  x\n"}, "cmd_just", "go", {}, {}, ("true", "other_manifest")),
    ({"justfile": "a:\n  x\n", "w/justfile": "go:\n  x\n"}, "cmd_just", "go", {}, {"fuzzy": False}, ("false", "target_missing")),
    ({"justfile": "a:\n  x\n", "w/justfile": "go:\n  x\n"}, "cmd_just", "go", {}, {"fuzzy": False, "hint": "w/justfile"}, ("true", "exact")),
    ({"w/justfile": "a:\n  x\n"}, "cmd_just", "go", {}, {"fuzzy": False}, ("nc", "no_exact")),
    ({"a": "x"}, "cmd_just", "go", {}, {}, ("nc", "no_manifest")),
    ({"a": "x"}, "cmd_just", "go", {}, {"anchored": True}, ("false", "manifest_gone")),
    ({"justfile": "a:\n  x\n"}, "cmd_just", "go", {"cwd": None}, {}, ("nc", "cwd_unknown")),
    ({"justfile": "a:\n  x\n"}, "cmd_just", "go", {"hedged": True}, {}, ("nc", "hedged")),
    ({"b/justfile": "go:\n  x\n"}, "cmd_just", "go", {"file_arg": "b/justfile"}, {}, ("true", "exact")),
    ({"Taskfile.yml": "- 1\n"}, "cmd_task", "go", {}, {}, ("nc", "dynamic")),
    ({"Taskfile.yml": "tasks: {a: x}\nincludes: {d: '{{.X}}'}\n"}, "cmd_task", "go", {}, {}, ("nc", "dynamic")),
    ({"Taskfile.yml": "tasks: {a: x}\nincludes: {d: ./no}\n"}, "cmd_task", "go", {}, {}, ("nc", "dynamic")),
    ({"Taskfile.yml": "tasks: {a: x}\nincludes: {d: ./sub}\n", "sub/x": "x"}, "cmd_task", "d:go", {}, {}, ("nc", "dynamic")),
    ({"Cargo.toml": "[package]\nname='a'\n"}, "cmd_cargo_alias", "xtask", {}, {}, ("false", "alias_missing")),
    ({"Cargo.toml": "[package]\nname='a'\n"}, "cmd_cargo_alias", "xtask", {"hedged": True}, {}, ("nc", "external_subcommand")),
    ({"a": "x"}, "cmd_cargo_alias", "xtask", {}, {}, ("nc", "no_manifest")),
    ({"a": "x"}, "cmd_cargo_alias", "xtask", {}, {"anchored": True}, ("false", "alias_missing")),
    ({"a": "x"}, "cmd_cargo_alias", "xtask", {}, {"anchored": True, "fuzzy": False}, ("false", "alias_missing")),
    ({"a": "x"}, "cmd_cargo_alias", "xtask", {}, {"fuzzy": False}, ("nc", "alias_missing")),
    ({"w/.cargo/config.toml": "[alias]\nxtask='run'\n"}, "cmd_cargo_alias", "xtask", {}, {}, ("true", "other_manifest")),
    ({"w/.cargo/config.toml": "[alias]\nxtask='run'\n"}, "cmd_cargo_alias", "xtask", {}, {"fuzzy": False, "hint": "w/.cargo/config.toml"}, ("true", "exact")),
    ({"w/.cargo/config.toml": "[alias]\nxtask='run'\n"}, "cmd_cargo_alias", "xtask", {"cwd": "w/crates/a"}, {"fuzzy": False}, ("true", "exact")),  # cargo looks in every folder above
    ({"c/Cargo.toml": "[package]\nname='a'\n"}, "cmd_cargo_pkg", "a", {}, {"hint": "c/Cargo.toml", "fuzzy": False}, ("true", "hint")),
    ({"c/Cargo.toml": "[package]\nname='b'\n"}, "cmd_cargo_pkg", "a", {}, {"hint": "c/Cargo.toml", "fuzzy": False}, ("nc", "no_exact")),
    ({"a": "x"}, "cmd_cargo_pkg", "a", {}, {}, ("nc", "no_manifest")),
    ({"a": "x"}, "cmd_cargo_pkg", "a", {}, {"anchored": True}, ("false", "manifest_gone")),
    ({"Cargo.toml": "= broken"}, "cmd_cargo_pkg", "a", {}, {}, ("nc", "unparseable")),
    ({"Cargo.toml": "[package]\nname='b'\n"}, "cmd_cargo_pkg", "a", {"hedged": True}, {}, ("nc", "hedged")),
    ({"Cargo.toml": "[package]\nname='b'\n"}, "cmd_cargo_pkg", "a", {}, {}, ("false", "package_missing")),
])
def test_just_task_and_cargo(files, ctype, target, attrs, kw, want):
    assert judge(files, ctype, target, attrs=attrs, **kw) == want


def test_a_taskfile_include_may_name_a_folder_and_be_dynamic_itself():
    f = {"Taskfile.yml": "tasks: {a: x}\nincludes: {d: ./sub}\n", "sub/Taskfile.yml": "tasks: {go: x}\nincludes: {e: '{{.Y}}'}\n"}
    assert judge(f, "cmd_task", "d:go") == ("true", "exact") and judge(f, "cmd_task", "d:no") == ("nc", "dynamic")


# ---- python modules and JSON scripts
@pytest.mark.parametrize("files, ctype, target, subtype, attrs, kw, want", [
    ({"w/app/x.py": "x"}, "cmd_pymodule", "app.x", "", {}, {}, ("true", "suffix")),
    ({"w/app/x.py": "x"}, "cmd_pymodule", "app.x", "", {}, {"fuzzy": False, "hint": "w/app/x.py"}, ("true", "hint")),
    ({"w/app/x.py": "x"}, "cmd_pymodule", "app.x", "", {}, {"fuzzy": False}, ("nc", "no_exact")),
    ({"app/x.py": "x"}, "cmd_pymodule", "tool", "", {}, {"anchored": True}, ("false", "missing")),
    ({"app/x.py": "x"}, "cmd_pymodule", "app.y", "", {"hedged": True}, {}, ("nc", "hedged")),
    ({"app/x.txt": "x"}, "cmd_pymodule", "app.y", "", {}, {}, ("nc", "external_module")),  # a folder of that name without any Python in it
    ({"composer.json": "[]"}, "cmd_composer_script", "go", "strict", {}, {}, ("false", "script_missing")),
    ({"composer.json": "{x"}, "cmd_composer_script", "go", "strict", {}, {}, ("nc", "unparseable")),
    ({"composer.json": "{}", "w/composer.json": '{"scripts":{"go":"x"}}'}, "cmd_composer_script", "go", "strict", {}, {}, ("true", "other_manifest")),
    ({"composer.json": "{}", "w/composer.json": '{"scripts":{"go":"x"}}'}, "cmd_composer_script", "go", "strict", {}, {"fuzzy": False}, ("false", "script_missing")),
    ({"composer.json": "{}", "w/composer.json": '{"scripts":{"go":"x"}}'}, "cmd_composer_script", "go", "strict", {}, {"fuzzy": False, "hint": "w/composer.json"}, ("true", "exact")),
    ({"composer.json": "{}", "w/composer.json": "{x"}, "cmd_composer_script", "go", "strict", {}, {}, ("nc", "unparseable")),
    ({"a": "x"}, "cmd_composer_script", "go", "strict", {}, {"fuzzy": False}, ("nc", "no_exact")),
    ({"a": "x"}, "cmd_composer_script", "go", "strict", {}, {}, ("nc", "no_manifest")),
    ({"a": "x"}, "cmd_composer_script", "go", "strict", {}, {"anchored": True}, ("false", "manifest_gone")),
    ({"composer.json": "{}"}, "cmd_composer_script", "go", "lenient", {}, {"anchored": True}, ("false", "script_missing")),
    ({"composer.json": "{}"}, "cmd_composer_script", "go", "strict", {"cwd": None}, {}, ("nc", "cwd_unknown")),
    ({"composer.json": "{}"}, "cmd_composer_script", "go", "strict", {"hedged": True}, {}, ("nc", "hedged")),
])
def test_modules_and_json_scripts(files, ctype, target, subtype, attrs, kw, want):
    assert judge(files, ctype, target, subtype, attrs=attrs, **kw) == want


def test_a_manifest_too_large_to_read_is_not_an_empty_one():
    f = Files({"composer.json": "{}"})
    f.read_blobs = lambda oids: {o: None for o in oids}
    c = Claim("AGENTS.md", 1, "", "cmd_composer_script", "go", "strict", {})
    assert check(c, Tree(f, "c"), "AGENTS.md").reason == "unparseable"


def test_an_unknown_kind_of_claim_stops_the_program():
    with pytest.raises(ValueError):
        judge({"a": "x"}, "nothing", "x")


# ---- versions: (kind, tool, version, files, verdict)
def version(files, kind, tool, ver, attrs=None, **kw):
    return judge(files, "version", f"{tool}@{ver}", kind, attrs={"tool": tool, "version": ver, **(attrs or {})}, **kw)


TOML = lambda s: {"pyproject.toml": s}


@pytest.mark.parametrize("files, kind, tool, ver, want", [
    ({".tool-versions": "nodejs 20.1.0\nother\npython 3.1\n"}, "node", "node", "20", "true"),
    ({"mise.toml": "[tools]\nnode = '22'\n"}, "node", "node", "20", "false"),
    ({"mise.toml": "tools = 1\n"}, "node", "node", "20", "nc"),
    ({"mise.toml": "= broken"}, "node", "node", "20", "nc"),
    ({".nvmrc": "\n"}, "node", "node", "20", "nc"),
    ({".nvmrc": "lts/*\n"}, "node", "node", "20", "nc"),
    ({"package.json": '{"volta":{"node":"18.1.0"}}'}, "node", "node", "20", "false"),
    ({"package.json": '{"engines":1,"volta":1}'}, "node", "node", "20", "nc"),
    ({"package.json": "[1]"}, "node", "node", "20", "nc"),
    ({"package.json": "{oops"}, "node", "node", "20", "nc"),
    ({"package.json": '{"devEngines":{"packageManager":[{"name":"pnpm","version":"9.0.0"}]}}'}, "pm", "pnpm", "9", "true"),
    ({"package.json": '{"dependencies":1,"devDependencies":{"vite":"^5.0.0"}}'}, "npm", "vite", "5", "true"),
    ({"composer.json": '{"require":{"php":"^8.2"},"require-dev":1}'}, "php", "php", "8.2", "true"),
    ({"composer.json": '{"require":{"laravel/framework":"^11.0"}}'}, "composer", "laravel/framework", "10", "false"),
    ({"go.mod": "module x\n"}, "go", "go", "1.22", "nc"),
    ({".python-version": "3.12\n"}, "python", "python", "3.12", "true"),
    (TOML("[tool.poetry.dependencies]\npython='^3.11'\n"), "python", "python", "3.10", "false"),
    (TOML("[project]\nname='x'\n[project.optional-dependencies]\nd=['Django >=5.0,<6']\n"), "pypi", "django", "5", "true"),
    (TOML("[dependency-groups]\ndev=['ruff==0.4.1',{include-group='x'}]\n"), "pypi", "ruff", "0.5", "false"),
    (TOML("[tool.poetry.dependencies]\ndjango='^4.2'\nother={version='1'}\n"), "pypi", "django", "5", "false"),
    (TOML("project=1\ntool=1\n"), "pypi", "django", "5", "nc"),
    (TOML("[project]\ndependencies=1\noptional-dependencies=1\n[tool]\npoetry=1\n"), "pypi", "django", "5", "nc"),
    (TOML("[project]\ndependencies=[1,'django']\n[project.optional-dependencies]\na=1\n[dependency-groups]\nb=1\n"), "pypi", "django", "5", "nc"),
    ({"requirements-dev.txt": "# x\nDjango[a]==5.1.2 ; python_version>'3'\nflask\n"}, "pypi", "django", "5", "true"),
    ({"Gemfile": "gem 'rails', '~> 7.1.3'\n"}, "gem", "rails", "7.1", "true"),
    ({"rust-toolchain.toml": "[toolchain]\nchannel='1.80'\n"}, "rust", "rust", "1.75", "false"),
    ({"rust-toolchain.toml": "toolchain=1\n", "Cargo.toml": "workspace=1\npackage=1\n"}, "rust", "rust", "1.75", "nc"),
    ({"rust-toolchain": "1.75.0\n"}, "rust", "rust", "1.75", "true"),
    ({"Cargo.toml": "[workspace.package]\nrust-version='1.80'\n"}, "rust", "rust", "1.75", "false"),
    ({".ruby-version": "ruby-3.3.0\n"}, "ruby", "ruby", "3.3", "true"),
    ({"Gemfile": "source 'x'\n"}, "ruby", "ruby", "3.3", "nc"),
    ({"build.gradle": "java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }"}, "java", "java", "21", "true"),
    ({"versions.tf": 'terraform {\n  required_version = "~> 1.7"\n}\n'}, "terraform", "terraform", "1.7", "true"),
    ({"global.json": '{"sdk":1}', "a.csproj": "<TargetFrameworks>net8.0;netstandard2.0;net9.0-windows</TargetFrameworks>"}, "dotnet", "dotnet", "8", "true"),
    ({"Package.swift": "// swift-tools-version: 5.9\n"}, "swift", "swift", "5.9", "true"),
    ({"Package.swift": "x\n"}, "swift", "swift", "5.9", "nc"),
    ({"pubspec.yaml": "environment:\n  sdk: '>=3.3.0 <4.0.0'\n"}, "dart", "dart", "3", "true"),
    ({"pubspec.yaml": "environment:\n  other: 1\n"}, "dart", "dart", "3", "nc"),
    ({"pubspec.yaml": "name: x\n"}, "dart", "dart", "3", "nc"),
    ({"pubspec.yaml": "name: x\n", ".fvmrc": '{"flutter":"3.22.0"}'}, "flutter", "flutter", "3.22", "true"),
    ({".fvmrc": "{}"}, "flutter", "flutter", "3.22", "nc"),
    ({"pubspec.yaml": "dependencies:\n  riverpod: ^2.5.0\n"}, "dep", "riverpod", "2", "true"),
    ({"composer.json": '{"require":{"filament/filament":"^3.0"}}'}, "dep", "filament", "3", "true"),
    ({"composer.json": '{"require":{"filament/filament":"^3.0"}}'}, "dep", "filament", "2", "nc"),  # the last part of a name may confirm, never refute
    ({"package.json": '{"dependencies":{"mysql":"^2.0.0"}}'}, "dep", "mysql", "8", "nc"),  # a server, not the client of that name
    ({"Cargo.toml": "[dependencies]\ntokio={path='x'}\n[workspace]\ndependencies={tokio='1.38'}\n"}, "dep", "tokio", "1.38", "true"),
])
def test_versions(files, kind, tool, ver, want):
    assert version(files, kind, tool, ver)[0] == want


def test_version_text_without_a_number_is_not_checkable():
    assert version({"a": "x"}, "node", "node", "latest") == ("nc", "unparseable")


def test_a_dependency_that_is_gone_is_false_and_a_toolchain_that_is_no_longer_pinned_is_not():
    assert version({"package.json": "{}"}, "npm", "react", "18", anchored=True) == ("false", "manifest_gone")
    assert version({"package.json": "{}"}, "node", "node", "20", anchored=True) == ("nc", "no_manifest_version")
    assert version({"package.json": '{"dependencies":{"react":"^19.0.0"}}'}, "npm", "react", "18", attrs={"hedged": True}) == ("nc", "hedged")
    assert version({"package.json": '{"dependencies":{"react":"workspace:*"}}'}, "npm", "react", "18") == ("nc", "constraint_unclear")


@pytest.mark.parametrize("path, text, kind, tool, ver", [
    ("w/package.json", '{"dependencies":{"react":"^18.2.0"}}', "npm", "react", "18"),
    ("w/requirements.txt", "django==5.1.2\n", "pypi", "django", "5"),
    ("w/versions.tf", 'required_version = "~> 1.7"\n', "terraform", "terraform", "1.7"),
    ("w/a.csproj", "<TargetFramework>net8.0</TargetFramework>", "dotnet", "dotnet", "8"),
])
def test_the_manifest_that_confirmed_a_version_is_read_again_wherever_it_lies(path, text, kind, tool, ver):
    """A stale version claim comes back when its own manifest goes back, also in a subfolder: before history rules 3 it never did."""
    f = {path: text, "README.md": "x"}
    assert version(f, kind, tool, ver, anchored=True, fuzzy=False, hint=path)[0] == "true"
    assert version(f, kind, tool, ver, anchored=True, fuzzy=False)[0] == "nc"
    assert version({"README.md": "x"}, kind, tool, ver, anchored=True, fuzzy=False, hint=path)[0] == "nc"


def test_the_confirming_manifest_counts_beyond_the_limit_of_files_read(monkeypatch):
    f = {f"a{i:03d}/package.json": "{}" for i in range(320)} | {"z/package.json": '{"dependencies":{"react":"^18.2.0"}}'}
    assert version(f, "npm", "react", "18", anchored=True, hint="z/package.json")[0] == "true"
    assert version(f, "npm", "react", "18")[0] == "nc"
