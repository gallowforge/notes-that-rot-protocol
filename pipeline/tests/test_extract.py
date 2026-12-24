from ntr.extract import extract, parse_command, path_token


def keys(text, file="AGENTS.md"):
    return {(c.ctype, c.target) for c in extract(text, file)}


def one(text):
    cs = extract(text, "AGENTS.md")
    assert len(cs) == 1, cs
    return cs[0]


# ---------------------------------------------------------------- path tokens


def test_inline_path_with_slash():
    c = one("Tests live in `tests/unit/`.")
    assert (c.ctype, c.target, c.subtype, c.line) == ("path", "tests/unit", "inline", 1)
    assert c.attrs.get("dir_hint") is True
    assert c.span == "`tests/unit/`"


def test_inline_file_line_suffix_and_dot_slash():
    assert keys("See `./src/app.ts:42` and `src/db.py#L10-L20`.") == {("path", "src/app.ts"), ("path", "src/db.py")}


def test_bare_filename_is_subtype_bare():
    c = one("Edit `package.json` first.")
    assert c.subtype == "bare" and c.target == "package.json"


def test_not_paths():
    for tok in ["and/or", "I/O", "application/json", "1/2", "v1.2.3", "Node.js", "console.log", "origin/main",
                "feature/my-branch", "@types/node", "https://example.com/a/b", "foo()", "--flag", "a=b/c", "*.ts",
                ".ts", "React.FC", "50%/50%", "//comment", "3.11"]:
        assert path_token(tok) is None, tok


def test_pre_not_checkable_reasons():
    assert path_token("/etc/hosts")["pre_nc"] == "absolute"
    assert path_token("~/.claude/settings.json")["pre_nc"] == "home"
    assert path_token("src/**/*.ts")["pre_nc"] == "glob"
    assert path_token("src/<name>/index.ts")["pre_nc"] == "placeholder"
    assert path_token("$HOME/bin/x.sh")["pre_nc"] == "placeholder"
    assert path_token("github.com/foo/bar")["pre_nc"] == "external"
    assert path_token("@/components/ui/button.tsx")["pre_nc"] == "alias"
    assert path_token("src/app/[id]/page.tsx")["pre_nc"] is None  # real Next.js route: decided against the tree


def test_markdown_link_and_import():
    text = "See [the guide](docs/guide.md#setup) and [site](https://x.dev) and [top](#top).\n@docs/rules.md\n"
    cs = {c.target: c for c in extract(text, "CLAUDE.md")}
    assert set(cs) == {"docs/guide.md", "docs/rules.md"}
    assert cs["docs/guide.md"].subtype == "link" and cs["docs/rules.md"].subtype == "import"
    assert cs["docs/rules.md"].line == 2


def test_hedged_line_is_flagged():
    c = one("For example, create `src/widgets/new_widget.py`.")
    assert c.attrs.get("hedged") is True


def test_front_matter_skipped():
    text = "---\nglobs: src/**/*.ts\ndescription: `src/x.ts`\n---\nUse `src/y.ts`.\n"
    assert keys(text, ".cursor/rules/a.mdc") == {("path", "src/y.ts")}


# ---------------------------------------------------------------- commands


def test_make_targets_and_dir():
    cl, _ = parse_command("make -C backend lint test VERBOSE=1")
    assert [(c["ctype"], c["target"], c["attrs"]["cwd"]) for c in cl] == [("cmd_make", "lint", "backend"), ("cmd_make", "test", "backend")]


def test_npm_pnpm_yarn_bun():
    def s(line):
        cl, _ = parse_command(line)
        return [(c["ctype"], c["target"], c["subtype"], c["attrs"].get("filter")) for c in cl]

    assert s("npm run build") == [("cmd_pkg_script", "build", "strict", None)]
    assert s("npm test") == [("cmd_pkg_script", "test", "strict", None)]
    assert s("npm install") == []
    assert s("npm start") == [("cmd_pkg_script", "start", "lenient", None)]  # 1.1; npm falls back to server.js
    assert s("pnpm run lint:fix") == [("cmd_pkg_script", "lint:fix", "strict", None)]
    assert s("pnpm --filter @acme/web run build") == [("cmd_pkg_script", "build", "strict", "@acme/web")]
    assert s("pnpm dev") == [("cmd_pkg_script", "dev", "lenient", None)]
    assert s("pnpm install") == []
    assert s("yarn workspace api test") == [("cmd_pkg_script", "test", "lenient", "api")]
    assert s("yarn typecheck") == [("cmd_pkg_script", "typecheck", "lenient", None)]
    assert s("yarn add react") == []
    assert s("bun run dev") == [("cmd_pkg_script", "dev", "lenient", None)]
    assert s("bun test") == []
    assert s("bun run scripts/seed.ts") == [("cmd_script", "scripts/seed.ts", "interp", None)]


def test_cd_sets_cwd_and_is_a_path_claim():
    cl, cwd = parse_command("cd packages/web && npm run build")
    assert cwd == "packages/web"
    assert [(c["ctype"], c["target"]) for c in cl] == [("path", "packages/web"), ("cmd_pkg_script", "build")]
    assert cl[1]["attrs"]["cwd"] == "packages/web"


def test_cd_unknown_poisons_cwd():
    cl, cwd = parse_command("cd ~/work && make build")
    assert cwd is None and cl[0]["attrs"]["cwd"] is None


def test_just_task_cargo_go():
    def s(line):
        return [(c["ctype"], c["target"]) for c in parse_command(line)[0]]

    assert s("just test-all") == [("cmd_just", "test-all")]
    assert s("just --list") == []
    assert s("task lint") == [("cmd_task", "lint")]
    assert s("cargo xtask codegen") == [("cmd_cargo_alias", "xtask")]
    assert s("cargo test -p my-crate --all-features") == [("cmd_cargo_pkg", "my-crate")]
    assert s("cargo build --release") == []
    assert s("cargo +nightly fmt") == []
    assert s("go run ./cmd/server") == [("cmd_go", "cmd/server")]
    assert s("go test ./internal/... ./pkg/api") == [("cmd_go", "internal"), ("cmd_go", "pkg/api")]
    assert s("go test ./...") == []


def test_scripts():
    def s(line):
        return [(c["ctype"], c["target"], c["subtype"]) for c in parse_command(line)[0]]

    assert s("./scripts/setup.sh --fast") == [("cmd_script", "scripts/setup.sh", "explicit")]
    assert s("./gradlew build") == [("cmd_script", "gradlew", "explicit")]
    assert s("bash scripts/ci.sh") == [("cmd_script", "scripts/ci.sh", "interp")]
    assert s("python tools/gen.py --out x") == [("cmd_script", "tools/gen.py", "interp")]
    assert s("uv run python scripts/a.py") == [("cmd_script", "scripts/a.py", "interp")]
    assert s("python -m pytest tests/") == [("cmd_pymodule", "pytest", "")]
    assert s("FOO=1 sudo bin/rails server") == [("cmd_script", "bin/rails", "head")]
    assert s("pytest tests/unit/test_api.py::test_x -k foo") == [("path", "tests/unit/test_api.py", "cmdarg")]
    assert s("eslint src > out/report.txt") == []


def test_code_block_shell_and_cd_carry():
    text = "```bash\n# build\ncd web\n$ npm run build\n```\n\n```ts\nimport x from 'src/a/b.ts'\nnpm run nope\n```\n"
    cs = extract(text, "AGENTS.md")
    assert [(c.ctype, c.target, c.line) for c in cs] == [("path", "web", 3), ("cmd_pkg_script", "build", 4)]
    assert cs[1].attrs["cwd"] == "web"


def test_tree_block_gives_paths_and_never_commands():
    text = "```\nsrc/\n├── app/\n│   └── make build\n└── lib/\n```\n"
    assert [(c.ctype, c.subtype, c.target) for c in extract(text, "AGENTS.md")] == [("path", "tree", "app"), ("path", "tree", "lib")]


def test_inline_command():
    assert keys("Run `make lint` and `pnpm --filter api test` before pushing.") == {("cmd_make", "lint"), ("cmd_pkg_script", "test")}


def test_duplicates_merged():
    cs = extract("`src/a.ts`\n\n`src/a.ts` again\n", "AGENTS.md")
    assert len(cs) == 1 and cs[0].n_mentions == 2 and cs[0].line == 1


def test_python_module_composer_deno():
    def s(line):
        return [(c["ctype"], c["target"], c["subtype"]) for c in parse_command(line)[0]]

    assert s("python -m myapp.cli sync") == [("cmd_pymodule", "myapp.cli", "")]
    assert s("composer run test") == [("cmd_composer_script", "test", "strict")]
    assert s("composer lint") == [("cmd_composer_script", "lint", "lenient")]
    assert s("composer install --no-dev") == []
    assert s("deno task dev") == [("cmd_deno_task", "dev", "")]


def test_version_claims_in_prose():
    text = (
        "- Next.js 14 (App Router), React 18, TypeScript 5.x, Tailwind CSS v4\n"
        "- Requires Node.js 20+ and pnpm 9\n"
        "- Python 3.11 with Django 5.0\n"
        "- We will upgrade to React 19 later\n"
        "- Repeat for node 20 times, see https://x.dev/React 17\n"
    )
    got = {(c.target, c.attrs.get("plus", False), c.line) for c in extract(text, "AGENTS.md") if c.ctype == "version"}
    assert got == {("next@14", False, 1), ("react@18", False, 1), ("typescript@5", False, 1), ("tailwindcss@4", False, 1),
                   ("node@20+", True, 2), ("pnpm@9", False, 2), ("python@3.11", False, 3), ("django@5.0", False, 3)}


def test_listing_lines_in_plain_code_blocks_are_paths():
    text = "```\nengine/            Core query engine\ntools/list.py      # lists things\nmake build\n```\n"
    assert [(c.ctype, c.subtype, c.target) for c in extract(text, "AGENTS.md")] == [
        ("path", "listing", "engine"), ("path", "listing", "tools/list.py"), ("cmd_make", "", "build")]


def test_claim_keeps_its_source_line():
    c = one("  Run   `make lint`   first.")
    assert c.ltext == "Run `make lint` first."


# ---------------------------------------------------------------- grammar v0.3 (fixes found by the pilot validation)


def test_link_syntax_inside_code_span_is_not_a_link():
    assert keys("Use `[link text](URL)` for links, see [real](docs/a.md).") == {("path", "docs/a.md")}


def test_pipe_inside_quotes_does_not_split_the_command():
    assert keys('```bash\ngrep -r "DllImport\\|P/Invoke" .\n```') == set()


def test_flags_after_double_dash_belong_to_the_script():
    c = one('Run `pnpm run test:php:env -- --filter="test_x"`.')
    assert (c.ctype, c.target) == ("cmd_pkg_script", "test:php:env") and not c.attrs.get("filter")


def test_example_markers_in_other_languages():
    c = one("引用脚本时使用相对路径，例如：`python scripts/check.py input.pdf`")
    assert c.attrs.get("hedged") is True


def test_version_mentions_about_ci_jobs_are_skipped():
    assert keys("- `check-linters` runs the linter on Node 24 in CI") == set()


# ---------------------------------------------------------------- grammar 1.0


def test_tree_diagram_becomes_path_claims():
    note = "```\nproj/\n├── src/\n│   ├── api/          # handlers\n│   │   └── users.ts\n│   └── index.ts\n├── dist/             # generated\n└── package.json\n```\n"
    c = {x.target: x for x in extract(note, "AGENTS.md")}
    assert set(c) == {"src", "src/api", "src/api/users.ts", "src/index.ts", "dist", "package.json"}
    assert all(x.subtype == "tree" and x.attrs["tree_root"] == "proj" for x in c.values())
    assert c["src"].attrs["dir_hint"] and not c["src/index.ts"].attrs["dir_hint"]
    assert c["dist"].attrs.get("hedged") and c["src"].attrs["tree_top"] == ["src", "dist", "package.json"]


def test_tree_outside_a_fence_and_tables_are_not_trees():
    note = "Layout:\nsrc/\n|-- a.py\n|-- b.py\n\n| col | col |\n|-----|-----|\n| x   | y   |\n"
    c = [(x.subtype, x.target) for x in extract(note, "AGENTS.md")]
    assert c == [("tree", "a.py"), ("tree", "b.py")]


def test_version_ranges_history_and_named_dependencies():
    t = lambda s: sorted((x.target, x.subtype) for x in extract(s, "A.md") if x.ctype == "version")
    assert t("Node >= 20, Python 3.11 or later, pnpm 9+.") == [("node@20+", "node"), ("pnpm@9+", "pm"), ("python@3.11+", "python")]
    assert t("Requires Go 1.22.") == [("go@1.22", "go")]  # "requires X" states the version in use
    assert t("Since Laravel 11 the kernel is gone. Keep the Laravel 10 structure.") == []
    assert t("Tina4 PHP v3.10.70 ships a router.") == []  # not a PHP version
    assert t("State lives in `zustand@4.5.7`; desktop shell is Tauri 2.1.") == [("tauri@2.1", "dep"), ("zustand@4.5.7", "dep")]
    assert t("See Section 2.1, HTTP 1.1 and Step 3.2.") == []


def test_no_pattern_blows_up_on_long_runs():
    """Every line of every studied file goes through these patterns: none may take more than linear time."""
    import time

    from ntr.extract import extract, is_tree_line

    nasty = [" " * 400 + "text", "|" * 300, "| " * 200 + "x", "├" * 200, "-" * 400, "a/" * 300, "`" * 301, "`a " * 200, "1." * 300, "A1 " * 300,
             "[" * 300, "[a](" * 150, "@" * 300, "Node " * 200 + "20", "x" * 5000, "\t" * 300 + "└── a", "  " * 200 + "├── a/b", "$ " * 300, "&& " * 300,
             "make " * 300, "npm run " * 200, "../" * 300, "React 1" + "." * 300, "~" * 300, "# " * 300, "=" * 400, "│   " * 150 + "└── end"]
    for line in nasty:
        t = time.perf_counter()
        is_tree_line(line)
        extract(line + "\n\n```\n" + line + "\n```\n\n```bash\n" + line + "\n```\n", "AGENTS.md")
        assert time.perf_counter() - t < 1.0, line[:30]


def test_replication_patterns_do_not_blow_up_either():
    import time

    from ntr.replicate import rep_extract

    filler = "\n".join(f"line {i}" for i in range(30)) + "\n"
    for line in [" " * 400 + "text", "| " * 200 + "x", "├── " * 100, "a/" * 300, "`" * 301, "`a/b` " * 200, "│   " * 150 + "└── end", "[a](b/c) " * 200, "x" * 5000]:
        t = time.perf_counter()
        rep_extract(filler + line + "\n```\n" + line + "\n```\n")
        assert time.perf_counter() - t < 1.0, line[:30]


# ---------------------------------------------------------------- grammar 1.1


def test_cursor_mdc_links():
    text = "- **[starter/](mdc:examples/starter)** and [Gen](mdc:https:/cosy.uozi.org) and [setup.ts](mdc:tests/unit/setup.ts)"
    cs = {c.target: c.subtype for c in extract(text, ".cursor/rules/a.mdc")}
    assert cs == {"examples/starter": "link", "tests/unit/setup.ts": "link"}


def test_paths_in_running_text():
    t = lambda s: {(c.target, c.subtype) for c in extract(s, "AGENTS.md") if c.ctype == "path"}
    assert t("See docs/dependencies.md. For full detail, see the **docs/** directory; start with **docs/index.md**.") == {
        ("docs/dependencies.md", "prose"), ("docs", "prose"), ("docs/index.md", "prose")}
    assert t("the CI (.github/workflows/ci.yml) will fail") == {(".github/workflows/ci.yml", "prose")}
    assert t("full list in @.github/workflows/ci.yml)") == {(".github/workflows/ci.yml", "prose")}
    for s in ["Update README.md/CONTRIBUTING.md", "a Vue.js/Next.js app", "see https://x.dev/docs/a.md", "yes/no and and/or", "client/server.",
              "run **/foo/** and src/**/x.ts", "docs/<lang>/x.md", "version 1.2/1.3", "[docs/a.md](https://x.dev/a.md)"]:
        assert not {x for x in t(s) if x[1] == "prose"}, s


def test_windows_paths_and_known_names_as_arguments():
    assert ("path", "tools/build.ps1") in keys("Run `tools\\build.ps1`.") or ("cmd_script", "tools/build.ps1") in keys("Run `tools\\build.ps1`.")
    assert keys("`App\\Models\\User` is a class") == set()
    assert ("path", "docker/Dockerfile") in keys("`docker build -f docker/Dockerfile --target test .`")
    assert keys("`python -m build` and `python -m acme.cli`") == {("cmd_pymodule", "acme.cli")}


def test_version_forms_1_1():
    v = lambda s: {c.target for c in extract(s, "AGENTS.md") if c.ctype == "version"}
    assert v("- **Node.js**: ^20.11.1 || >=22.0.0") == {"node@20.11.1"}
    assert v("- **Python Requirements**: Python 3.9+. It supports CPython.") == {"python@3.9+"}
    assert v("- **Core Dependencies**: compas>=2.0, compas_model==0.4.4") == {"compas@2.0+", "compas_model@0.4.4"}
    assert v("| **React** | 19.1 |") == {"react@19.1"} and v("| Jest | 45 |") == set() and v("| Python | 3 |") == {"python@3"}
    assert v("- React: 19") == {"react@19"} and v("- Jest: 45 suites") == set()
    assert v("`Encryptor` is used on PHP 7.1+;") == set() and v("Some tests excluded on JDK 25+") == set()
    assert v("RuboCop is configured (target Ruby 3.3)") == set()
    assert v("Never commit secrets. We use React 19.") == {"react@19"} and v("Do not use React 17") == set()
    assert v("Run `python3 -m http.server` and `php8.3-fpm`") == set() and v("Vue3 and Python 3") == {"vue@3", "python@3"}
    assert v("| Forms | React Hook Form + Zod | 7.x + 4.x |") == set() and v("Laravel 11 allows limiting eagerly loaded records") == set()


def test_file_arguments_of_script_runners():
    assert keys("```bash\npnpm test -- src/platforms/u8g2.test.ts\nyarn vitest tests/a.spec.ts\n```") == {
        ("cmd_pkg_script", "test"), ("path", "src/platforms/u8g2.test.ts"), ("cmd_pkg_script", "vitest"), ("path", "tests/a.spec.ts")}
    assert keys("`bun run scripts/x.ts`") == {("cmd_script", "scripts/x.ts")}
