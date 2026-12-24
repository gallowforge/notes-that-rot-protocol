# Claim grammar, version 1.1

This file states, in words, the rules implemented in `src/ntr/extract.py` (what is a claim) and
`src/ntr/check.py` (when a claim is true, false or not checkable). The tests in `tests/` exercise each
rule. No language model is involved anywhere.

A **claim** is a statement in an instruction file that can be checked against the repository's tree at
one commit. Each claim has: source file, line of first mention, exact text span, type, subtype,
normalised target, and attributes (working directory, workspace filter, hedged, ...). The same claim
mentioned several times in one file counts once (`n_mentions` records how often).

Versions of this grammar: 0.1 (paths and the first command types), 0.2 (listing lines, Python modules,
Composer and Deno scripts, version claims), 0.3 (the fixes the first hand validation asked for,
section 6; the pilot used 0.3), 1.0 (directory-tree diagrams, section 2a; a
written matching rule for versions and more manifests, section 4; comparison documents, section 7).
`GRAMMAR_VERSION` in `extract.py` is stamped on every output row, and the analysis and validation code
refuse to combine rows or labels of different versions. **1.1** is the version of the study: it corrects
what a check of the version claims and an end-to-end reading of forty files showed (both made by a language model) (section 9).

## 1. Where the extractor looks

| Place in the file | What is read |
|---|---|
| Inline code span `` `...` `` with no whitespace | one path token (section 2) |
| Inline code span with whitespace | one command line (section 3) |
| Fenced code block whose language is a shell (`bash`, `sh`, `shell`, `zsh`, `console`, `terminal`, `fish`, `cmd`, `text`, or none) | each line is a command line; `cd dir` on its own line changes the working directory for the following lines of that block |
| Markdown link or image `[text](target)` with a relative target; Cursor's own form `[text](mdc:path)` | a path claim, subtype `link` |
| `@path/file.md` outside code (the Claude Code import form), extensions `.md .mdc .txt` | a path claim, subtype `import` |
| Running text without code marks | a path with at least one slash and a known extension on its last segment only (`docs/setup.md`, `@.github/workflows/ci.yml`), or a directory in bold (`**docs/**`): a path claim, subtype `prose` |
| A drawing of a directory tree, in a fenced block or in plain lines | one path claim per drawn entry (section 2a) |

Not read: YAML front matter at the top of the file (the scope patterns of rule files stand there); a line
of unfenced source code that starts with `//`; fenced blocks in any other language (they are code
examples), unless they hold a directory tree.

A line is **hedged** when it (or, for a code block, the line just above the block) contains one of:
`e.g.`, `for example`, `for instance`, `such as`, `example(s)`, `placeholder`, `hypothetical`,
`to be created`, `will be created`, `will create`, `not yet`, `planned`, `todo`, `future`,
`if it exists`, `if present`, `create a new`, `add a new`, `new file`, `would be`, `imagine`, `suppose`.
A hedged claim can be true but is never called false.

## 2. Path tokens (type `path`)

A token is cleaned first: surrounding quotes, trailing `.,;:!?`, a `:line` / `:line-line` / `#L12`
suffix, a `::test_name` suffix and a `#fragment` are removed; leading `./` is dropped.

**Rejected outright** (not a claim): URLs and anything with `://`; tokens starting with `-` or `#`;
tokens with characters outside `[A-Za-z0-9_ . - / @ + ~ $ < > { } [ ] ( ) * ?]`; tokens containing `=`
`,` or `%`; numbers, versions and dates (`1/2`, `v1.2.3`, `2026/01/02`); `//...`; common slash words
(`and/or`, `I/O`, `CI/CD`, `async/await`, `try/catch`, ...); two-segment MIME types
(`application/json`); git-ref-like tokens without a file extension whose first segment is `origin`,
`upstream`, `feature`, `feat`, `fix`, `hotfix`, `release`, `chore`, `refs`, ...; npm scoped package names
(`@scope/name`).

**Without a slash** the token is a claim only if it is a well-known file name (`Makefile`, `Dockerfile`,
`LICENSE`, ...), a dotfile (`.env`, `.gitignore`, `.eslintrc.json`), or `name.ext` with a known file
extension, or `Dockerfile.<anything>`. Library names such as `Node.js`, `Next.js` and member accesses such as `console.log` are
rejected. These are subtype **`bare`**: the directory is unknown, so they are reported separately and
never called false at HEAD.

**With a slash** the token is a claim, subtype `inline`. Some are marked not checkable from the text
alone:

| Marker | Example | Reason code |
|---|---|---|
| starts with `/` | `/etc/hosts`, `/api/users` | `absolute` |
| starts with `~` | `~/.claude/settings.json` | `home` |
| starts with `@/` or `#/` | `@/components/ui/button.tsx` | `alias` |
| starts with `@scope/pkg/...` or a domain-like first segment | `github.com/foo/bar`, `k8s.io/klog/v2` | `external` |
| contains `$`, `<`, `>` or `...` | `src/<name>/index.ts` | `placeholder` |
| contains `*` or `?` | `src/**/*.ts` | `glob` |

A Windows path to a file (`tools\build.ps1`) is read with forward slashes. In running text, a list such as
`README.md/CONTRIBUTING.md` or `Vue.js/Next.js` is not a path.

A trailing `/` records a directory hint. Brackets, braces and parentheses are allowed (real framework
routes such as `app/[id]/page.tsx`); they only make the claim not checkable if the path is absent.

## 2a. Directory trees (type `path`, subtype `tree`)

A line is a **branch line** when, after optional indentation made of spaces and vertical bars, it has a
branch glyph (`├──`, `└──`, `|--`, `` `-- ``, `+--`, `\--` and their heavy or short variants) followed
by a name. Rules of a Markdown table (`|---|---|`) are not branch lines. A fenced block with at least two
branch lines is a tree and is never read as commands; a run of branch lines outside a fence is a tree too.

- Every drawn entry, file or directory, is one claim: "this path exists". Its path is built from its
  ancestors in the drawing, using the indentation depth. An entry that has children, or ends in `/`, is
  recorded as a directory.
- The name is the text up to the first comment or description (`#`, `//`, `<-`, `--`, two spaces, an
  opening parenthesis). Entries whose name is `...`, has spaces, starts with `~`, or has a placeholder
  ancestor are dropped together with their children.
- **The root line.** The line just above the first branch (`myproject/`, `src/`) is kept apart as
  `tree_root`: it is as often the project's own name as a real folder. The check tries both readings.
- An entry is hedged when its own line says so (section 1) or says `generated`, `gitignored`,
  `not committed`, `optional`, `created by ...`, `build output` and similar.
- Names with brackets, parentheses or `*` are marked not checkable (`placeholder`) when absent.

Check (in addition to section 5.1): candidate locations are the path as drawn and `tree_root/path`,
each from the repository root and from the note's directory. A one-name entry is never matched by suffix
somewhere else in the repository (a file called `index.ts` exists almost everywhere). When an entry is
absent, the drawing must first be shown to describe this repository: if fewer than half of its
first-level entries (at most 16 are looked at) exist at a candidate location, the claim is **nc**
(`tree_unanchored`: a drawing of a template, of another project, or of a structure to be built).
Otherwise an absent entry is **false** (`missing`).

## 3. Commands

A command line is split at `&&`, `||`, `;` and `|`. A leading prompt (`$`, `>`, `%`), leading
`VAR=value` assignments and the wrappers `sudo time exec env nice nohup command`, `uv run`,
`poetry run`, `pdm run`, `pipenv run`, `hatch run`, `rye run`, `bundle exec` are dropped. `cd dir &&`
sets the working directory of what follows (and `dir` itself is a `path` claim, subtype `cmdarg`);
`cd ~`, `cd ..`, `cd $X` make the working directory unknown.

| Form | Type | Target |
|---|---|---|
| `make [-C dir] [-f file] target ...` (also `gmake`) | `cmd_make` | each target |
| `npm run s`, `npm run-script s`, `npm test`; `pnpm run s` | `cmd_pkg_script`, subtype `strict` | script `s` |
| `pnpm s`, `yarn s`, `yarn run s`, `bun run s`, `bun s`, `yarn workspace W s` (when `s` is not a built-in sub-command of the tool) | `cmd_pkg_script`, subtype `lenient` | script `s` |
| `npm start` (also pnpm, yarn, bun) | `cmd_pkg_script`, subtype `lenient` (npm falls back to `server.js`) | script `start` |
| options `--filter X`, `-F X`, `--workspace X`, `-w X` (npm), `--prefix dir`, `-C dir`, `--cwd dir`, `-r`, `--if-present` | recorded as attributes | |
| `just [-f file] [-d dir] recipe` (not with `--list` and similar) | `cmd_just` | recipe |
| `task [-t file] [-d dir] name` (not with `--list` and similar) | `cmd_task` | task name |
| `cargo sub ...` where `sub` is not a built-in cargo command | `cmd_cargo_alias` | `sub` |
| `cargo build/test/run/check/clippy/bench/doc ... -p NAME` | `cmd_cargo_pkg` | package `NAME` |
| `go run/build/test/vet/install/generate/list ./path[/...]` | `cmd_go` | `path` |
| `./path/script args`, `../x.sh` | `cmd_script`, subtype `explicit` | script path |
| `bash/sh/zsh/source/python/python3/node/tsx/ts-node/ruby/perl/php/pwsh/Rscript/lua/deno run FILE` (not with `-m`, `-c`, `-e`) and `bun run FILE.ts` | `cmd_script`, subtype `interp` | `FILE` |
| a command whose first word contains a slash (`bin/rails server`, `scripts/lint.py`) | `cmd_script`, subtype `head` | first word |
| any other argument, also behind a script runner, that has a slash **and** a known file extension or file name (`pytest tests/unit/test_api.py`, `pnpm test -- src/a.test.ts`, `docker build -f docker/Dockerfile`), except after `>`, `-o`, `--output`, `--out-dir` ... | `path`, subtype `cmdarg` | the argument |

`strict` means the tool fails when the script is absent; `lenient` means the same word could be a
binary from `node_modules/.bin`, so absence proves nothing.

A single-token inline span `` `./x.sh` `` (shell extension, or `gradlew`, `mvnw`, `configure`,
`manage.py`) is a `cmd_script`, not a `path`.

## 3a. Additions in 0.2

- **Listing lines** (`path`, subtype `listing`): inside a fenced block, a line of the form
  `some/path/   words of description` (path, two or more spaces, text) is a path claim, not a command.
  Lines with box-drawing characters (tree diagrams) are still skipped.
- **`cmd_pymodule`**: `python -m pkg.mod` is true when `pkg/mod.py`, `pkg/mod/__main__.py` or
  `pkg/mod/__init__.py` exists (also under `src/`, or as the end of a longer path); a module whose first package is not in the repository is nc (`external_module`). Standard tools whose name is
  also a common folder name (`build`, `venv`, `pip`, `http`, `json`, `site`) are not claims.
- **`cmd_composer_script`**: `composer run NAME`, `composer run-script NAME`, `composer NAME` (lenient:
  only when NAME is not a Composer built-in) against `"scripts"` in `composer.json`.
- **`cmd_deno_task`**: `deno task NAME` against `"tasks"` in `deno.json` / `deno.jsonc`.
- **Mirrored notes**: when two instruction files of one repository share at least 80% of their 5-line
  shingles, the later one in path order is marked `mirror_of` and left out of the counts.

## 4. Tool and dependency versions (type `version`)

### 4.1 What is a version claim

1. **Named tools.** A name from a fixed vocabulary (`VERSION_VOCAB` in `extract.py`, about 70 spellings)
   followed by a version number in running text or a heading: `Node 20`, `Python 3.12+`, `React 19`,
   `Laravel 12`, `Tailwind CSS v4`, `Go >= 1.22`. Name and number may be separated by a colon, by bold or
   code marks, or by a table cell border (`**Node.js**: ^20.11`, `| React | 19.1 |`); a single bare number
   after a colon must end the item, and in a table it is read for toolchains only. A lower-case name glued
   to the number (`python3`, `php8.3-fpm`) is a program, not a version. The vocabulary covers toolchains (node, python, go,
   php, rust, ruby, java, terraform, .NET, swift, dart, flutter), package managers (npm, pnpm, yarn, bun)
   and common npm, Composer, PyPI and RubyGems packages. Each toolchain has a plausible range of major
   versions; a number outside it is not that tool's version. Words that are also common English
   (`next`, `express`, `rust`, `swift`, `java`, ...) count in lower case only inside a code span.
2. **Named dependencies** (subtype `dep`). A capitalised product name followed by a version with at
   least two components (`Hibernate 6.4`, `Pinia 2.1.7`), a code span `` `name@1.2.3` ``, or a requirement
   (`compas>=2.0`, `numpy==1.26.4`). Common
   words that take numbers (`Section`, `Step`, `HTTP`, `Windows`, model names, ...) are on a stop list.
   The name means nothing by itself: the claim is checkable only if a manifest declares a dependency of
   that name (section 4.3), otherwise it is nc.

**Point or range.** The claim is a **range claim** ("this version or newer") when it is written with
a trailing `+`, with `>=` or `≥`, or with the words *or later / or higher / or newer / and above / at
least / minimum*. Otherwise it is a **point claim** ("we use this version"). `requires Node 20` is a
point claim, and so is `20.x`: a wildcard in the last place only states less precision. The target is written `node@20` (point) or `node@20+` (range).

**Skipped sentences.** A sentence is not read when it talks about a version other than the one in use:
*upgrade, migrate, will, planned, deprecated, instead of, legacy, older, previous, no longer, until,
not, never, avoid, versus, compatible, supports, tested on/with, e.g., example, if*; or about a build
job or image rather than the project: *CI, workflow, job, runner, matrix, pipeline, pre-commit,
container, image*. A mention is also skipped when it is preceded by *since, as of, starting with,
introduced in, added in, new in, before, after, prior to* or followed by *structure, style, era,
syntax* (`Laravel 10 structure`), *shorthand, allows, introduced, language mode*; when a range is preceded by *on*
(`used on PHP 7.1+`, a condition); and, for Ruby and PHP, when preceded by *target* (a linter's setting).
Lines with a URL are skipped.

### 4.2 The matching rule

The manifest states a **constraint**; the rule first turns it into the set of versions it allows
(`versions.py`). How a bare version is read depends on the manifest (the "style" column of 4.3):

| Constraint | Allowed versions |
|---|---|
| `1.2.3`, `=1.2.3`, `==1.2.3` | exactly that (style *pin*); `>= 1.2.3` (style *min*: `go.mod`, `rust-version`, `swift-tools-version`); `^1.2.3` (style *cargo*) |
| `^1.2.3` | `>= 1.2.3` and `< 2.0.0`; for `0.x` the first non-zero component is fixed (`^0.2.3` is `< 0.3.0`) |
| `~1.2.3` | `>= 1.2.3`, `< 1.3.0`; `~1.2` is `< 1.3.0` in npm and `< 2.0.0` in Composer, RubyGems (`~>`) and pip (`~=`) |
| `>=`, `>`, `<=`, `<`, `!=`, joined by spaces or commas | the intersection |
| `1.x`, `1.*`, `1` (npm) | the whole major line |
| `a || b` | either |
| `*`, `latest`, a tag, a URL, a `workspace:`, `file:` or git reference | not understood |

Then the stated version is compared, only on the components the note states ("5" has one, "5.2" two):

**Point claim** (`we use X 5`, against `^5.2.1`):
- **true** (`compatible`) when some allowed version starts with the stated components. `X 5` against
  `^5.2.1` is true; `X 5.2` against `^5.2.1` is true; `X 5.4` against `^5.2.1` is true (5.4 is allowed).
- **false** when no allowed version starts with them, graded by the first component that differs:
  `major` (`X 4` against `^5.2.1`), `minor` (`X 5.1` against `~5.2.0`), `patch`.

**Range claim** (`X 5+`):
- against an exact pin: **true** when the pin is at or above the stated minimum, else **false**
  (`pinned_below`);
- against a minimum or a range: **true** (`minimum_agrees`) when the manifest's minimum equals the
  stated one on the stated components; **false** (`minimum_raised`) when the manifest's minimum is
  higher (the note promises support the manifest no longer gives); **nc**
  (`note_stricter_than_manifest`) when the manifest's minimum is lower (the note asks for more than the
  manifest enforces, which is not an error of the note).

**Against a compilation target** (style *target*: the Java level of `--release`, `sourceCompatibility` or
the Maven compiler plugin, the .NET `TargetFramework`): **true** (`target_agrees`) when equal on the stated
components; **false** (`target_raised`) when the target is newer than the stated version; **nc**
(`newer_than_target`) when it is older, because a newer toolchain can build for an older target.

**A name alone never refutes.** For a named dependency found only by the last part of a longer name
(`cobra` for `github.com/spf13/cobra`), agreement confirms the claim, and disagreement is **nc** unless
the claim had been confirmed before. A server product (MySQL, PostgreSQL, Redis, MongoDB, SQLite, nginx,
WordPress, Docker, ...) is not looked up among the dependencies at all.

**When the statement disappears.** If no manifest states the tool any more, a toolchain or package-manager
claim becomes **nc** (the project stopped pinning it; nothing contradicts the note), and a claim about a
declared dependency becomes **false** (`manifest_gone`: the dependency was dropped).

A constraint that is not understood gives **nc**. When several manifests state the tool, one that
agrees makes the claim **true**, and the claim is then followed against that manifest for the rest of
its life; it is **false** only when no manifest agrees and at least one clearly disagrees.

### 4.3 Which manifest

Manifests are looked for in the note's directory and the repository root, then (for package and
dependency constraints) everywhere in the tree, shallowest first, up to a cap, outside `node_modules`
and `vendor`.

| Claim | Where the constraint is read | Style |
|---|---|---|
| node | `.nvmrc`, `.node-version`, `.tool-versions`, `mise.toml`, `volta.node` (pin); `engines.node` in `package.json` | pin; npm |
| npm, pnpm, yarn, bun | `packageManager` (pin, or its object form), `devEngines.packageManager` and `engines` in `package.json` | pin; npm |
| npm package | `dependencies`, `devDependencies` in any `package.json` | npm |
| python | `.python-version`, `.tool-versions`, `mise.toml` (pin); `requires-python` and Poetry's `python` in `pyproject.toml` | pin; pip |
| PyPI package | `pyproject.toml` (project, optional and group dependencies, Poetry tables), `requirements*.txt` | pip |
| php, Composer package | `require`, `require-dev` in `composer.json` | Composer |
| go | the `go` line of `go.mod` (minimum); `.tool-versions`, `mise.toml` | min; pin |
| rust | `rust-toolchain.toml`, `rust-toolchain` (pin); `rust-version` in `Cargo.toml` (minimum) | pin; min |
| ruby | `.ruby-version`, `.tool-versions` (pin); `ruby "..."` in `Gemfile` | pin; gem |
| Ruby gem | `gem "name", "..."` in `Gemfile` | gem |
| java | `.java-version`, `.tool-versions`, the toolchain in `build.gradle(.kts)`; `*java.version`, `jdk.version`, `maven.compiler.*`, `release`, `source`, `target` in `pom.xml` with `${property}` references followed through the repository's poms; compatibility, `jvmTarget` and `--release` settings in `build.gradle(.kts)`. An unresolved reference blocks "false" | pin; target |
| terraform | `.terraform-version`, `.tool-versions`; `required_version` in the main `.tf` files | pin; pip-like |
| .NET | `sdk.version` in `global.json`; `TargetFramework(s)` in project files | pin; target |
| swift | `swift-tools-version` in `Package.swift` (minimum); `.swift-version` | min; pin |
| dart, flutter | `environment` in `pubspec.yaml`; `.fvmrc`, `.tool-versions` for flutter | range; pin |
| named dependency (`dep`) | a dependency of that name in `package.json`, `composer.json`, `pyproject.toml` / `requirements*.txt`, `Cargo.toml`, `Gemfile`, `go.mod`, `pubspec.yaml` | that manifest's style |

Lock files are not read: they record what was resolved, not what the project requires, and a note that
says "React 19" is right for any 19.x.

### 4.4 Configured values: out of scope

Ports, environment-variable names, coverage thresholds, CI job names, branch names and similar
configured values are **not claims in this grammar**. They have no single authoritative place in a
repository (a port may be set in a compose file, a dotenv template, a framework config or code), the
same number often appears in several of them with different meanings, and the authoritative file is
frequently not committed (`.env`). No rule we could write decides "false" without reading code. A
measurement of them needs a different instrument and is left to future work.

## 5. Checks (verdict at one commit)

All checks are static lookups in the commit's tree and textual parses of manifests. Nothing is run.

**Where a relative target may live.** In order: the `cd`/`-C`/`--prefix` directory if one was given;
the repository root; the directory of the instruction file (for files inside `.github/`, `.cursor/`,
`.claude/`, `.clinerules/`, `.windsurf/`, `.gemini/`, `.codex/` the directory that contains that tool
directory). A markdown link starting with `/` is root-only.

### 5.1 Path-like claims (`path`, `cmd_script`, `cmd_go`)

1. Marked not checkable by section 2 -> **nc** with that reason.
2. A candidate location exists as file, directory or submodule -> **true** (`exact`).
3. Otherwise, a file or directory elsewhere in the tree ends with `/<target>` -> **true** (`suffix`);
   for `bare` names any file or directory with that name -> **true** (`basename`); a match that differs
   only in letter case -> **true** (`case`). These lenient matches make "false" conservative.
4. Otherwise the path is absent, and the claim is **nc** when any of these holds (first match wins):
   inside a submodule (`submodule`); matched by the root `.gitignore` (`ignored`); a path segment is a
   known output or local directory or the file is a known local file such as `.env`, `*.local.json`,
   `*.log` (`generated`); subtype `bare` (`bare_missing`); the target contains brackets, braces or
   parentheses or a placeholder word such as `path/to`, `foo`, `your-...`, `MyComponent`, `example`
   (`placeholder`); the line was hedged (`hedged`); the working directory is unknown (`cwd_unknown`);
   the first path segment exists nowhere at a candidate location and the claim is not a link, an import
   or an explicit `./` script (`unanchored`: the path was probably meant for another project).
5. Otherwise **false** (`missing`).

### 5.2 `cmd_make`

Makefiles considered: `GNUmakefile`, `makefile`, `Makefile` (or the `-f` file) at the candidate
directories, plus statically resolvable `include`s (literal paths and globs), three levels deep. A target
is defined when it appears on the left of a rule, in `.PHONY`, or matches a `%` pattern rule.
true: defined there (`exact`) or in any other `Makefile`/`*.mk` of the repository (`other_makefile`).
nc: a build-system generator exists at the root (`CMakeLists.txt`, `configure.ac`, `Makefile.am`,
`meson.build`, ...) (`generated_makefile`); no Makefile anywhere (`no_manifest`); the Makefile computes
targets or includes (`$(...)` in a target or include, `define`, `$(eval`), or an include is not in the
tree (`dynamic`); unknown working directory; hedged line. Otherwise **false** (`target_missing`).

### 5.3 `cmd_pkg_script`

The script must be a key of `"scripts"` in `package.json`. With a workspace filter the package is found
by its `"name"` (or directory) among all `package.json` files outside `node_modules` (at most 300,
shallowest first). true: in the candidate `package.json` (`exact`), in the filtered package (`filter`),
or, without a filter, in any `package.json` of the repository (`other_package`).
nc: filter is a pattern (`filter_pattern`) or names no package (`filter_unresolved`); no `package.json`
anywhere (`no_manifest`); a `package.json` is not plain JSON, or there are more than 300 (`unparseable`);
`-r`/`--if-present`; subtype `lenient` (`lenient_missing`); unknown working directory; hedged line.
Otherwise **false** (`script_missing`), for `strict` forms only.

### 5.4 `cmd_just`, `cmd_task`

`justfile` / `Justfile` / `.justfile` recipes and aliases, following literal `import`s; `Taskfile.yml`
(and `.yaml`, `.dist.` variants) task names and aliases, following local `includes` as `namespace:task`.
true when defined at a candidate directory or in another such file of the repository. nc when no such
file exists, when `mod`/unresolvable imports or includes are present, unknown working directory, hedged
line. Otherwise **false**.

### 5.5 `cmd_cargo_alias`, `cmd_cargo_pkg`

Alias: `[alias]` in `.cargo/config.toml` or `.cargo/config` at the candidate directory, its parents, or
anywhere in the repository -> true. Absent: `xtask` -> **false** (`alias_missing`) when the repository
has a `Cargo.toml`; any other sub-command -> nc (`external_subcommand`: it may be an installed plugin
such as `cargo nextest`). Package: `-p NAME` is true when some `Cargo.toml` (at most 400) has
`[package] name = "NAME"`; false when none has and all could be parsed; nc when there is no `Cargo.toml`.

### 5.6 Checks along history

A claim that was **true at the commit where it was born** is anchored: the repository really had the
thing. From then on the "probably another project" escapes (`bare_missing`, `placeholder`, `hedged`,
`unanchored`, `lenient_missing`, `no_manifest`, `external_subcommand`) no longer apply, and absence
means **false**. `ignored`, `generated`, `submodule`, `dynamic` and `generated_makefile` still give nc,
which ends the claim's observation (censoring) without an event.

*Coming back (history rules 3).* A claim that became false is checked again at every later commit that touches the note or what the claim depends on. It counts as restored at the first commit after which the check calls
it true again. The manifest that confirmed the claim when it was written is always read, also when it lies in a subfolder or beyond the limit on the number of manifests. A path that
comes back only at another place counts as restored if the checker accepts that place (section 5.2), whether or not the note was edited in between.
A file that cannot be downloaded stops the repository; it is never read as empty or absent.

### 5.7 What is recorded along history (1.0)

For every claim: the commit that introduced it and the verdict there; every commit that edited its line;
every commit that changed something the claim depends on, and whether that change was structural (a
deletion, addition or rename) or a content edit; the commit that made it false, with what that commit
did to the watched paths; and the end of its life (removed from the note, target restored, became
uncheckable, or still present). Each commit on the followed branch carries two flags used by the policy
replay: an automation account authored it, or it carries a visible trace of a coding agent (author or
committer name, co-author trailer, generation footer). Names and addresses are never stored.

## 6. Changes in 0.3, each from an error pattern found in the pilot validation

1. Link syntax shown inside a code span (`` `[text](URL)` ``) is not a link.
2. A command line is split on `&&`, `||`, `;`, `|` only outside quotes (a `\|` in a quoted grep pattern
   is not a pipe).
3. For `npm`/`pnpm`/`yarn`/`bun run`, flags after `--` belong to the script, not to the package manager.
4. Example markers in other languages count as hedges (例如, 比如, 例えば, например, z. B., por ejemplo,
   par exemple, ...).
5. More placeholder names: `specific_*`, `*-xyz`, `*-your-*`.
6. A Markdown link or `@import` is resolved relative to the file that holds it first, also for files in
   tool folders such as `.github/instructions/` and `.cursor/rules/`.
7. A link that starts with `/` needs an existing first folder at the repository root, otherwise nc
   (`unanchored`): such links are often routes of a documentation site.
8. An inline path that starts with `/` is **true** (`root_slash`) when the same path exists at the
   repository root; otherwise it stays nc (`absolute`). It can never be false.
9. `justfile` recipes with default-valued parameters (`name target="x":`) are recognised.
10. Makefile: `$(eval NAME := value)` only sets a variable and no longer makes the file "dynamic".
11. Makefile: a missing target is nc (`dynamic_elsewhere`) when no directory was named and another
    Makefile of the repository builds its targets dynamically (for example `include $(PGXS)`).
12. Version mentions on lines about build jobs or images are skipped (section 4).

Known error patterns that 0.3 does **not** fix are listed in PILOT.md, section 5.

### 5.8 Notes that ended, claims that move, and links (history rules 2)

The rules of this section have their own version (`history.HISTORY_VERSION`, field `hv` of every output
row); a program that reads the output refuses other versions. They decide what is followed, not what a
claim is, so the grammar stays at 1.1.

**A note ends** when its file is deleted from the default branch, replaced by a symbolic link, or cut
below 200 bytes and never grows back (`end_kind`: `deleted`, `link`, `cut_to_pointer`). The claims still
in it at that commit leave the note there. The identity of an ended file is `path#<first 12 characters of
the ending commit>`, so a path that ends and is created again is two files; a file that was cut and grew
back stays one file. A file that never held 200 bytes is counted (`always_a_stub`) and not followed. A
file is "deleted" only when no other instruction file carries it forward under another name (git rename
detection, 50% similarity); living files that are not followed themselves, because they are beyond the
cap or identical to another, are checked too.

**A claim moves** when it leaves one instruction file and the same claim (same type and target) appears
in another in the same commit. It stays one claim: introduction, state and exposure continue, and
`moves` counts the steps. If the other file already made the claim, the copy that left is censored and
nothing new is counted (`carried`, `merged`).

**Caps.** At most 60 living files (shallowest first) and 60 ended files (latest first) per repository.
An ended file that, at its end, was identical to another instruction file of the repository or shared
80% of its word 5-grams with it (estimated from 64-value sketches) is a mirror: recorded, not followed.

**Loose matches.** `loose_idx` is the first commit at which a claim that had been matched exactly was
found only elsewhere (longer path, same base name, other letter case).

**Corrected in the breaking commit.** When a claim leaves the note at a commit after which its check
says *false*, the removal carries `cochange`; the verdict at that commit is kept in `removal_verdict`.

A symbolic link is never analysed as a file. Where it points is recorded (`head.stats.links`): another
instruction file, another file, a directory, or outside the repository. A comparison document that an
instruction-file name links to is not used as a comparison document.

## 7. Comparison documents (1.0)

The same grammar is applied to the root `README.md` and to `CONTRIBUTING.md` (root, `.github/` or
`docs/`) of every repository that has an instruction file. These are observed over the same window as
the instruction files: from the commit that added the repository's first instruction file. The version
of the document in effect at that commit is the baseline; claims already in it are marked `prevalent`
(their introduction was not observed) and are kept out of the main analyses.

## 8. Replication mode

`src/ntr/replicate.py` is a separate, deliberately different instrument: this project's own
implementation of the path-reference definitions published by Ghimire & Damian (2026), used only for
the calibration in `CALIBRATION.md`. It shares no rule with sections 1 to 7.

## 9. Changes in 1.1

Grammar 1.0 was checked in two ways on the calibration slice, before any hypothesis was tested and before
the validation sample was drawn. A language model, the one that built the pipeline, compared sixty version
claims with their manifests and read forty instruction files end to end. "True" verdicts held in all twenty cases read; of twenty "false"
verdicts at birth only about six were real. The corrections, each described in its section above:

1. Java and .NET: a compilation target is not a toolchain; Maven properties are resolved (4.2, 4.3).
2. A toolchain that is no longer pinned makes a claim uncheckable, not false (4.2).
3. A dependency known only by the last part of its name confirms but never refutes; servers are not
   dependencies (4.2).
4. More ways of writing a version are read; the words that disqualify a mention are looked for in its
   sentence instead of its line (4.1).
5. Object form of `packageManager` and `devEngines` (4.3).
6. Cursor `mdc:` links, paths in running text, `npm start`, file arguments behind script runners,
   `Dockerfile` as an argument, `Dockerfile.*` names, Windows paths (1 to 3).
7. `python -m build` and similar standard tools are not claims (3a).

Known gaps that remain: single words that name a folder; bare file names in running text; scope patterns in
front matter; comments behind a command; task runners other than those of section 3 (invoke, poe, nox, Gradle
and Maven goals, CMake targets, editor tasks); package entry points (`uv run name`); versions of products the
vocabulary does not know when written with one component ("Tomcat 10"). For version claims, sentences that
say where a feature exists ("PHPUnit 12 expects ...") can still be misread as the version in use.
