from ntr import manifests as mf
from ntr.check import Tree, check, load_gitignore
from ntr.extract import extract


def verdicts(builder, note, files, ifile="AGENTS.md", **kw):
    builder.commit({**files, ifile: note})
    repo = builder.repo()
    tree = Tree(repo, repo.head(), eager=True)
    gi = load_gitignore(tree)
    return {(c.ctype, c.target): check(c, tree, ifile, gi, **kw) for c in extract(note, ifile)}


def test_paths_true_false_and_not_checkable(builder):
    note = (
        "Code is in `src/app/main.py` and `src/gone/old.py`. Helpers: `utils/helpers.py`.\n"
        "Never touch `dist/bundle.js` or `secrets/key.pem`. Config at `~/.config/x.toml`, see `other/place.py`.\n"
        "Routes like `src/app/[id]/page.tsx`; e.g. `src/widgets/thing.py`. Also `src/<name>/x.py`, `src/app/*.py`.\n"
        "Docs: [guide](docs/guide.md), [lost](docs/lost.md). Lowercase `readme.md` vs `src/app/Main.py`.\n"
    )
    files = {"src/app/main.py": "x", "src/lib/utils/helpers.py": "x", "docs/guide.md": "x", "README.md": "x", ".gitignore": "secrets/\n"}
    v = verdicts(builder, note, files)
    g = lambda t: (v[("path", t)].verdict, v[("path", t)].reason)
    assert g("src/app/main.py") == ("true", "exact")
    assert g("src/gone/old.py") == ("false", "missing")  # `src` exists, so the note is about this repository
    assert g("utils/helpers.py") == ("true", "suffix")
    assert g("dist/bundle.js") == ("nc", "generated")
    assert g("secrets/key.pem") == ("nc", "ignored")
    assert g("~/.config/x.toml") == ("nc", "home")
    assert g("other/place.py") == ("nc", "unanchored")
    assert g("src/app/[id]/page.tsx") == ("nc", "placeholder")
    assert g("src/widgets/thing.py") == ("nc", "hedged")
    assert g("src/<name>/x.py") == ("nc", "placeholder")
    assert g("src/app/*.py") == ("nc", "glob")
    assert g("docs/guide.md") == ("true", "exact")
    assert g("docs/lost.md") == ("false", "missing")  # a relative link is a strong claim: no anchoring needed
    assert g("readme.md") == ("true", "basename") or g("readme.md") == ("true", "case")
    assert g("src/app/Main.py") == ("true", "case")


def test_bare_filename_is_never_false_at_head(builder):
    v = verdicts(builder, "Edit `config.yaml` and `package.json`.", {"web/package.json": "{}"})
    assert v[("path", "config.yaml")].verdict == "nc" and v[("path", "config.yaml")].reason == "bare_missing"
    assert v[("path", "package.json")].verdict == "true"


def test_nested_instruction_file_resolves_relative_to_itself_and_root(builder):
    note = "See `src/index.ts` and `packages/web/src/index.ts` and `src/nope.ts`."
    v = verdicts(builder, note, {"packages/web/src/index.ts": "x"}, ifile="packages/web/AGENTS.md")
    assert v[("path", "src/index.ts")].resolved == "packages/web/src/index.ts"
    assert v[("path", "packages/web/src/index.ts")].verdict == "true"
    assert v[("path", "src/nope.ts")].verdict == "false"


def test_github_dir_note_is_about_the_root(builder):
    v = verdicts(builder, "Run `./scripts/build.sh` then `./scripts/missing.sh`.", {"scripts/build.sh": "x"}, ifile=".github/copilot-instructions.md")
    assert v[("cmd_script", "scripts/build.sh")].verdict == "true"
    assert v[("cmd_script", "scripts/missing.sh")].verdict == "false"


def test_make_targets(builder):
    mk = "include mk/extra.mk\n.PHONY: lint\nVAR := x\nbuild: deps\n\tgo build\nlint:\n\tgolangci-lint run\ntest-%:\n\techo $*\n"
    note = "Run `make build`, `make lint`, `make test-unit`, `make docs`, `make deploy`."
    v = verdicts(builder, note, {"Makefile": mk, "mk/extra.mk": "docs:\n\techo\n"})
    g = lambda t: v[("cmd_make", t)].verdict
    assert [g(t) for t in ("build", "lint", "test-unit", "docs")] == ["true"] * 4
    assert v[("cmd_make", "deploy")].verdict == "false" and v[("cmd_make", "deploy")].reason == "target_missing"


def test_make_dynamic_and_generated_are_not_checkable(builder):
    v = verdicts(builder, "`make magic`", {"Makefile": "$(TARGETS): x\n\techo\n"})
    assert v[("cmd_make", "magic")].verdict == "nc"


def test_make_without_any_makefile_is_not_checkable(builder):
    v = verdicts(builder, "`make build`", {"CMakeLists.txt": "x"})
    assert v[("cmd_make", "build")].verdict == "nc"


def test_package_scripts_with_workspaces(builder):
    files = {
        "package.json": '{"name":"root","workspaces":["packages/*"],"scripts":{"build":"x","lint":"y"}}',
        "packages/api/package.json": '{"name":"@acme/api","scripts":{"dev":"x","test":"y"}}',
    }
    note = (
        "`npm run build`, `npm run missing`, `pnpm dev`, `pnpm --filter @acme/api run test`, "
        "`pnpm --filter @acme/api run nope`, `yarn nothere`, `pnpm --filter @acme/gone run test`"
    )
    cs = extract(note, "AGENTS.md")
    builder.commit({**files, "AGENTS.md": note})
    repo = builder.repo()
    tree = Tree(repo, repo.head(), eager=True)
    out = {(c.target, c.attrs.get("filter")): check(c, tree, "AGENTS.md") for c in cs}
    assert out[("build", None)].verdict == "true"
    assert (out[("missing", None)].verdict, out[("missing", None)].reason) == ("false", "script_missing")
    assert (out[("dev", None)].verdict, out[("dev", None)].reason) == ("true", "other_package")
    assert out[("test", "@acme/api")].verdict == "true"
    assert out[("nope", "@acme/api")].verdict == "false"
    assert out[("nothere", None)].verdict == "nc"  # `yarn x` may be a binary, not a script
    assert out[("test", "@acme/gone")].verdict == "nc"


def test_just_task_cargo(builder):
    files = {
        "justfile": "set shell := ['bash']\nalias t := test\ntest *args:\n    cargo test\n[private]\n_hidden:\n    echo\n",
        "Taskfile.yml": "version: '3'\nincludes:\n  docs: ./docs\ntasks:\n  build:\n    cmds: [go build]\n",
        "docs/Taskfile.yml": "version: '3'\ntasks:\n  serve:\n    cmds: [x]\n",
        ".cargo/config.toml": '[alias]\nxtask = "run -p xtask --"\n',
        "Cargo.toml": '[workspace]\nmembers = ["crates/*"]\n',
        "crates/core/Cargo.toml": '[package]\nname = "acme-core"\nversion = "0.1.0"\n',
    }
    note = "`just test`, `just t`, `just nope`, `task build`, `task docs:serve`, `task gone`, `cargo xtask ci`, `cargo nextest run`, `cargo test -p acme-core`, `cargo test -p acme-old`"
    v = verdicts(builder, note, files)
    assert v[("cmd_just", "test")].verdict == "true" and v[("cmd_just", "t")].verdict == "true"
    assert v[("cmd_just", "nope")].verdict == "false"
    assert v[("cmd_task", "build")].verdict == "true" and v[("cmd_task", "docs:serve")].verdict == "true"
    assert v[("cmd_task", "gone")].verdict == "false"
    assert v[("cmd_cargo_alias", "xtask")].verdict == "true"
    assert v[("cmd_cargo_alias", "nextest")].verdict == "nc"
    assert v[("cmd_cargo_pkg", "acme-core")].verdict == "true"
    assert v[("cmd_cargo_pkg", "acme-old")].verdict == "false"


def test_go_paths_and_cd_context(builder):
    note = "```bash\ngo run ./cmd/server\ngo test ./internal/gone/...\ncd web\nnpm run build\n```\n"
    files = {"cmd/server/main.go": "x", "internal/a/a.go": "x", "web/package.json": '{"scripts":{"build":"x"}}'}
    v = verdicts(builder, note, files)
    assert v[("cmd_go", "cmd/server")].verdict == "true"
    assert v[("cmd_go", "internal/gone")].verdict == "false"
    assert v[("cmd_pkg_script", "build")].resolved == "web/package.json"


def test_lazy_tree_matches_eager_tree(builder):
    note = "`src/a.py` `src/b.py` `make x` `npm run y`"
    builder.commit({"AGENTS.md": note, "src/a.py": "x", "Makefile": "x:\n\techo\n", "package.json": '{"scripts":{}}'})
    repo = builder.repo()
    for c in extract(note, "AGENTS.md"):
        eager = check(c, Tree(repo, repo.head(), eager=True), "AGENTS.md")
        lazy = check(c, Tree(repo, repo.head()), "AGENTS.md")
        assert (eager.verdict, eager.reason) == (lazy.verdict, lazy.reason), c


def test_makefile_parser_ignores_assignments():
    info = mf.parse_makefile("CC ?= gcc\nFOO := a:b\nall: main.o\n\t$(CC) -o x\nexport PATH := x\n")
    assert info.targets == {"all"} and not info.dynamic


def test_python_module_composer_deno_checks(builder):
    files = {
        "myapp/__init__.py": "", "myapp/cli.py": "x", "src/tool/__main__.py": "x",
        "composer.json": '{"scripts":{"test":"phpunit"},"require":{"php":"^8.2","laravel/framework":"^11.0"}}',
        "deno.jsonc": '{\n  // tasks\n  "tasks": {"dev": "deno run main.ts",},\n}',
    }
    note = ("`python -m myapp.cli`, `python -m tool`, `python -m myapp.gone`, `python -m pytest`, `composer run test`, "
            "`composer run nope`, `composer lint`, `deno task dev`, `deno task nope`")
    v = verdicts(builder, note, files)
    g = lambda t, n: v[(t, n)].verdict
    assert g("cmd_pymodule", "myapp.cli") == "true" and g("cmd_pymodule", "tool") == "true"
    assert g("cmd_pymodule", "myapp.gone") == "false"
    assert g("cmd_pymodule", "pytest") == "nc"  # an installed third-party module, not part of the repository
    assert g("cmd_composer_script", "test") == "true" and g("cmd_composer_script", "nope") == "false"
    assert g("cmd_composer_script", "lint") == "nc"
    assert g("cmd_deno_task", "dev") == "true" and g("cmd_deno_task", "nope") == "false"


def test_version_matching_rule():
    from ntr.versions import compare as c

    v = lambda *a, **k: c(*a, **k)[0]
    # point claims: true when some allowed version starts with the stated components
    assert v((18,), False, "^18.2.0", "npm") is True
    assert c((18,), False, "^19.0.0", "npm") == (False, "major")
    assert c((19,), False, "^18.2.0", "npm") == (False, "major")  # caret pins the major version
    assert c((18, 2), False, "^18.3.1", "npm") == (False, "minor")  # "we use 18.2" against a manifest that needs 18.3.1 or later
    assert c((5, 4, 5), False, "^5.4.6", "npm") == (False, "patch")
    assert v((20,), False, ">=18", "npm") is True and v((16,), False, ">=18", "npm") is False
    assert v((3, 13), False, ">=3.12,<3.13", "pess") is False and v((3, 12), False, ">=3.12,<3.13", "pess") is True
    assert v((1, 21), False, "1.23", "min") is False and v((1, 24), False, "1.23", "min") is True  # go.mod `go 1.23` is a minimum
    assert v((20,), False, "v20.11.1") is True and v((22,), False, "20.11.1") is False
    assert v((5,), False, "~5.4.2", "npm") is True and v((5, 3), False, "~5.4.2", "npm") is False
    assert v((12,), False, "^11.0|^12.0", "pess") is True and v((10,), False, "^11.0 || ^12.0", "pess") is False  # alternatives
    assert v((7, 2), False, "~> 7.1.3", "pess") is False and v((7,), False, "~> 7.1", "pess") is True
    assert v((2, 2), False, "~2.1", "npm") is False and v((2, 2), False, "~2.1", "pess") is True  # the tilde differs between ecosystems
    assert v((0, 5), False, "0.4", "cargo") is False and v((0, 4), False, "0.4", "cargo") is True
    # anything not understood is not checkable, never false
    assert v((18,), False, "workspace:*", "npm") is None and v((18,), False, "latest", "npm") is None and v((5,), False, "dev-main as 5.3.7", "pess") is None
    # range claims
    assert c((18,), True, ">=20", "npm") == (False, "minimum_raised")  # the note promises more than the manifest allows
    assert v((18,), True, ">=18.17.0", "npm") is True
    assert v((20,), True, ">=18", "npm") is None  # the note is stricter than the manifest: not checkable
    assert v((18,), True, "20.11.0") is True and c((22,), True, "20.11.0") == (False, "pinned_below")


def test_version_claims_against_manifests(builder):
    files = {
        "package.json": '{"packageManager":"pnpm@9.12.0","engines":{"node":">=20"},"dependencies":{"react":"^19.0.0","next":"15.1.0"},"devDependencies":{"typescript":"~5.6.2"}}',
        "go.mod": "module x\n\ngo 1.23\n",
        "pyproject.toml": '[project]\nname="x"\nrequires-python = ">=3.12"\ndependencies = ["django>=5.0,<6", "fastapi==0.115.0"]\n',
        ".nvmrc": "v20.11.0\n",
    }
    note = "Stack: React 18, Next.js 15, TypeScript 5, Node.js 20, pnpm 9, Go 1.21, Python 3.12, Django 5, FastAPI 0.110, Vue 3, pnpm 8.\n"
    v = verdicts(builder, note, files)
    g = lambda n: (v[("version", n)].verdict, v[("version", n)].reason)
    assert g("react@18") == ("false", "version_mismatch:major")
    assert g("next@15")[0] == "true" and g("typescript@5")[0] == "true" and g("node@20")[0] == "true"
    assert g("pnpm@9")[0] == "true" and g("pnpm@8")[0] == "false"
    assert g("go@1.21")[0] == "false" and g("python@3.12")[0] == "true" and g("django@5")[0] == "true"
    assert g("fastapi@0.110")[0] == "false"
    assert g("vue@3") == ("nc", "no_manifest_version")  # the dependency is not declared anywhere


# ---------------------------------------------------------------- grammar v0.3 (fixes found by the pilot validation)


def test_link_from_tool_directory_is_relative_to_the_file(builder):
    note = "See [README](../README.md), [guide](../../docs/guide.md) and [gone](../docs/gone.md).\n"
    v = verdicts(builder, note, {"README.md": "x", "docs/guide.md": "x", ".github/README.md": "x"}, ifile=".github/instructions/a.instructions.md")
    assert v[("path", "../README.md")].verdict == "true"
    assert v[("path", "../../docs/guide.md")].verdict == "true"
    assert v[("path", "../docs/gone.md")].verdict == "false"


def test_placeholder_names_and_site_links(builder):
    note = (
        "Run `bundle exec rspec spec/unit/specific_spec.rb` or `./scripts/deploy-your-service.sh`.\n"
        "Fixture `tests/notion/Export-xyz.zip`. See the [quickstart](/quickstart/server) and [docs](/docs/a.md). Root `/src/`.\n"
    )
    v = verdicts(builder, note, {"spec/unit/a_spec.rb": "x", "scripts/x.sh": "x", "tests/notion/a.zip": "x", "docs/a.md": "x", "src/a.py": "x"})
    assert v[("path", "spec/unit/specific_spec.rb")].verdict == "nc"
    assert v[("cmd_script", "scripts/deploy-your-service.sh")].verdict == "nc"
    assert v[("path", "tests/notion/Export-xyz.zip")].verdict == "nc"
    assert v[("path", "quickstart/server")].verdict == "nc"  # a link that starts with "/" needs an existing first folder
    assert v[("path", "docs/a.md")].verdict == "true"
    assert (v[("path", "/src")].verdict, v[("path", "/src")].reason) == ("true", "root_slash")


def test_just_recipe_with_default_parameter_and_make_eval_assignment(builder):
    assert "new-migration" in mf.parse_justfile('new-migration name target="relay":\n    echo hi\nx := "a:b"\n').recipes
    info = mf.parse_makefile("build:\n\t$(eval NEXT := $(shell date))\n\tgo build\n")
    assert not info.dynamic and info.targets == {"build"}
    assert mf.parse_makefile("$(eval $(call gen,a))\n").dynamic


def test_make_target_missing_is_not_checkable_when_another_makefile_is_dynamic(builder):
    files = {"Makefile": "all:\n\techo\n", "src/Makefile": "include $(PGXS)\n"}
    v = verdicts(builder, "Run `make installcheck` and `make all`.", files)
    assert (v[("cmd_make", "installcheck")].verdict, v[("cmd_make", "installcheck")].reason) == ("nc", "dynamic_elsewhere")
    assert v[("cmd_make", "all")].verdict == "true"


# ---------------------------------------------------------------- grammar 1.0


def test_tree_diagram_entries_are_checked_from_root_and_under_the_root_line(builder):
    note = "## Layout\n\n```\nmyapp/\n├── src/\n│   ├── main.py\n│   └── gone.py\n├── tests/\n└── README.md\n```\n"
    v = verdicts(builder, note, {"src/main.py": "x", "tests/t.py": "x", "README.md": "x", "lib/src/gone.py": "x"})
    g = lambda t: (v[("path", t)].verdict, v[("path", t)].reason)
    assert g("src") == ("true", "exact") and g("src/main.py") == ("true", "exact") and g("tests")[0] == "true"
    assert g("src/gone.py") == ("true", "suffix")  # same lenient end-of-path matching as inline paths
    builder.commit(delete=["lib/src/gone.py"])
    repo = builder.repo()
    tree = Tree(repo, repo.head(), eager=True)
    c = next(c for c in extract(note, "AGENTS.md") if c.target == "src/gone.py")
    assert check(c, tree, "AGENTS.md").verdict == "false"  # the tree is about this repository: most first-level entries exist


def test_tree_of_another_project_is_not_checkable(builder):
    note = "Create this layout:\n\n```\n├── cmd/\n│   └── server/\n├── internal/\n├── pkg/\n└── go.mod\n```\n"
    v = verdicts(builder, note, {"src/main.py": "x", "README.md": "x"})
    assert all(x.verdict == "nc" and x.reason == "tree_unanchored" for x in v.values())


def test_tree_root_line_can_be_a_real_folder(builder):
    note = "```\nbackend/\n├── app/\n│   └── api.py\n└── tests/\n```\n"
    v = verdicts(builder, note, {"backend/app/api.py": "x", "backend/tests/t.py": "x"})
    assert v[("path", "app/api.py")].verdict == "true" and v[("path", "tests")].verdict == "true"


def test_versions_of_toolchains_and_named_dependencies(builder):
    files = {
        "package.json": '{"dependencies":{"zustand":"^4.5.7","react":"^18.3.1"},"engines":{"node":">=20"}}',
        "Cargo.toml": '[package]\nname="x"\nrust-version = "1.75"\n[dependencies]\ntokio = { version = "1.38", features = ["full"] }\nserde = "1.0"\n',
        "Gemfile": 'source "https://rubygems.org"\nruby "3.3.0"\ngem "rails", "~> 7.1.3"\n',
        ".terraform-version": "1.7.5\n",
        "global.json": '{"sdk":{"version":"8.0.100"}}',
        "pom.xml": "<project><properties><java.version>21</java.version></properties></project>",
    }
    note = ("Uses `zustand@4.5.7`, Tokio 1.38 and Serde 1.0. Rust 1.75, Ruby 3.3, Rails 7.1, Terraform 1.7, .NET 8, Java 21.\n"
            "Requires Node 18+. Works with React 18.2. Old notes said Rails 6.1 and Java 17 and Zustand 3.7.\n")
    v = verdicts(builder, note, files)
    g = lambda n: (v[("version", n)].verdict, v[("version", n)].reason)
    for ok in ("zustand@4.5.7", "tokio@1.38", "serde@1.0", "rust@1.75", "ruby@3.3", "rails@7.1", "terraform@1.7", "dotnet@8", "java@21"):
        assert g(ok)[0] == "true", ok
    assert g("node@18+") == ("false", "version_mismatch:minimum_raised")
    assert g("react@18.2") == ("false", "version_mismatch:minor")
    assert g("rails@6.1") == ("false", "version_mismatch:major") and g("java@17")[0] == "false" and g("zustand@3.7")[0] == "false"


def test_version_stays_with_the_manifest_that_confirmed_it(builder):
    files = {"apps/web/package.json": '{"dependencies":{"react":"^18.3.1"}}', "apps/admin/package.json": '{"dependencies":{"react":"^19.0.0"}}'}
    note = "The web app uses React 18.\n"
    v = verdicts(builder, note, files)
    assert v[("version", "react@18")].verdict == "true" and v[("version", "react@18")].resolved == "apps/web/package.json"
    builder.commit({"apps/web/package.json": '{"dependencies":{"react":"^19.0.0"}}', "apps/admin/package.json": '{"dependencies":{"react":"^18.3.1"}}'})
    repo = builder.repo()
    tree = Tree(repo, repo.head(), eager=True)
    c = extract(note, "AGENTS.md")[0]
    assert check(c, tree, "AGENTS.md", anchored=True, hint="apps/web/package.json").verdict == "false"


# ---------------------------------------------------------------- grammar 1.1


def test_java_level_is_a_target_not_a_toolchain(builder):
    from ntr import manifests as mf

    pom = "<project><properties><jdk.version>17</jdk.version><maven.compiler.release>${jdk.version}</maven.compiler.release></properties></project>"
    child = "<project><build><plugin><configuration><release>${jdk.version}</release></configuration></plugin></build></project>"
    assert mf.maven_java({"pom.xml": pom, "a/pom.xml": child}) == [("pom.xml", "17"), ("a/pom.xml", "17")]
    assert mf.maven_java({"pom.xml": "<release>${unknown}</release>"}) == [("pom.xml", "?")]
    assert mf.maven_java({"pom.xml": "<main.java.version>1.8</main.java.version><rx.java.version>1.3.8</rx.java.version>"}) == [("pom.xml", "8")]
    assert mf.gradle_java("java { toolchain { languageVersion = JavaLanguageVersion.of(21) } }\nsourceCompatibility = JavaVersion.VERSION_1_8") == [("21", "pin"), ("8", "target")]
    assert mf.gradle_java("options.compilerArgs.addAll(['--release', '8'])") == [("8", "target")]
    assert mf.gradle_java("jvmToolchain(libs.versions.java.get().toInt())")[0][0] == "?"
    v = verdicts(builder, "Java 17 here.\n\nBuild with JDK 21.\n\nWe are on Java 11.\n", {"pom.xml": pom})
    g = lambda n: (v[("version", n)].verdict, v[("version", n)].reason)
    assert g("java@17")[0] == "true" and g("java@21")[0] == "nc" and g("java@11") == ("false", "version_mismatch:target_raised")


def test_a_name_alone_confirms_but_does_not_refute(builder):
    files = {"go.mod": "module x\n\ngo 1.22\n\nrequire (\n\tgithub.com/go-sql-driver/mysql v1.9.3\n\tgithub.com/spf13/cobra v1.8.0\n)\n",
             "package.json": '{"packageManager":{"name":"pnpm","version":"11.1.0"}}'}
    v = verdicts(builder, "MySQL 8.0 server.\n\nCobra 1.8 CLI.\n\nCobra 1.7 CLI.\n\npnpm 10 here.\n", files)
    g = lambda n: v[("version", n)].verdict
    assert g("mysql@8.0") == "nc" and g("cobra@1.8") == "true" and g("cobra@1.7") == "nc" and g("pnpm@10") == "false"


def test_a_folder_is_found_when_something_inside_it_is_asked_for_in_the_same_call(tmp_path):
    import subprocess

    from ntr.gitrepo import Repo

    def git(*a):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.org", *a], cwd=tmp_path, check=True, capture_output=True)

    git("init", "-q", "-b", "main")
    for f in ("app/messager/a.go", "app/store/b.go", "tool", "docs/x.md"):
        (tmp_path / f).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / f).write_text("x")
    git("add", ".")
    git("commit", "-qm", "one")
    r = Repo(tmp_path / ".git")
    head = r.git("rev-parse", "HEAD").strip()
    got = r.ls_paths(head, ["app", "app/messager", "app/messager/a.go", "app/none.go", "tool", "tool/x", "docs", "gone", "gone/x"])
    assert {k: v[1] for k, v in got.items()} == {"app": "tree", "app/messager": "tree", "app/messager/a.go": "blob", "tool": "blob", "docs": "tree"}
