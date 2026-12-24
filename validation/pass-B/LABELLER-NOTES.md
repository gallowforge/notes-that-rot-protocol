# Notes from the second labeller

Labeller: Claude Sonnet 5.6 (`claude-sonnet-5-6`), one pass, no subagents. No script decided an item;
scripts fetched files, showed items in batches and checked the format. Sources: this folder and
GitHub's read-only API (responses cached in `cache/`).

## Readings I applied where the codebook did not settle a case

1. **The program read a fragment.** If the marked target is a piece of something the note does not
   state (a word cut out of a placeholder, a path cut at a space, "Angular v5" taken from
   "MSAL Angular v5"), `is_claim` is `no`.
2. **Binaries from a declared dependency.** `yarn vitest run`, `pnpm changeset`, `yarn turbo ...`:
   `yes`/`true`. A file path inside a dependency's install folder (`vendor/bin/pint`, composer's
   `bin/phpstan`): `no`.
3. **Build output.** Running a binary or script that the build produces: `no`. A make target that
   CMake generates (`make cppcheck`): `yes`/`cannot_tell`.
4. **Local or runtime folders** (gitignored workspaces, result folders, fuzz corpora): `no`.
5. **Shortened paths and bare file names** that exist only deeper: `true` only when the note's own
   text (heading, tree, the same section, or a stated convention) sets up the parent; otherwise
   `false` with `elsewhere` yes. Paths relative to a package's `src/` count when the note works that
   way throughout. This is the softest rule; the affected rows are mostly `low`.
6. **`elsewhere` and generic names.** A `README.md` or `webpack.config.js` somewhere unrelated does
   not make `elsewhere` yes.
7. **Submodules** count as part of the repository, judged at the pinned commit.
8. **Versions with no manifest.** A dependency in no manifest at all: `false`. A tool whose version
   no manifest states: `cannot_tell`.
9. **Feature or behaviour versions** ("PHP 8 constructor promotion", "Vue 3.4+ features",
   "Ruby 3.2 has no prism"), CI versions, upgrade targets and hand-test records: `is_claim` `no`.
10. **Names that only look like paths** (API routes, RPC methods, config keys, package import
    specifiers, repository slugs, CSS classes, file extensions): `no`.
11. **Relative links with too few `../`:** `false`, `elsewhere` yes.
12. **Examples.** Lists headed "Example" and naming samples: `no`. A concrete command such as
    "run one test file: ... test_gacha.py" I read as naming a real file (`false`, `low`, and the
    note says it could be read as an example).
13. **The wording changed but the claim is still there** (`npm run` now `bun run`, a table now one
    line): judged as usual, `low`, with a note. `unsure` only when the claim itself is gone.

## Readings for the history events

- **Examples.** An "e.g." naming or grouping sample, or a block headed "Example": `not_a_claim`
  (E029, E059, E098, E111). "e.g." in front of one file cited as an existing instance: `real`, low
  (E113).
- **Versions that are not the version in use.** A range with no minimum (E118, although the project
  now needs a newer Python) and the version that introduced an API (E139): `not_a_claim`.
- A note saying a command fails does not claim that it exists (E104). A file the note downloads just
  before using it: `generated_or_local` (E147).
- A record of an earlier fix that names the old path (E103), a generic per-bundle tree (E099) and a
  `yarn prettier` line reworded to `pnpm prettier` with the script gone (E102, E105): `real`, low.
- A version line in a section about one subproject is judged against that subproject (E095).
- Where the note after the commit no longer says the claim: `moved_note_still_right`. I checked the
  note's text at that commit, not which commit edited it (E075, E091, E132).

## Points in the codebook that are unclear

- "Closest manifest wins" when the claim is about one subproject named in a root note (S006: the
  conformance suite's `pyproject.toml` allows 3.9, the root one needs 3.10). I took the manifest of
  the thing the sentence is about.
- Whether a Dockerfile base image or a demo compose file is "the project's own manifest" for a
  version (C378, S047). I accepted it, since nothing else states one; CI images stay excluded.
- A library version that stands in for a server version ("Elasticsearch 7.17+", C365).
- A version that comes only through another project's BOM (Spring Framework under Spring Boot, C420):
  I answered `cannot_tell`.
- A version written as alternatives ("4.7.2/4.8", C377) when the program marks only one.
- A folder "where new things go" that does not exist yet (C338, C347): "clearly implies it is already
  there" is a judgement call. I answered `no`.
- A compile target below a stated minimum versus a profile or extra target that keeps the older
  floor (C332).
- A command with a placeholder argument but a real script name (S117): I counted the script.
- A toolchain whose dependencies are emptied in `package.json` while the source still uses the
  framework (E011).

- `moved_note_still_right` speaks of the note being changed "by the same commit"; an earlier edit
  has the same effect on the reader and no other value fits it.
- A range such as "3.9-3.12" is excluded by case 7 even when it has become wrong and would mislead.
- "For example `x`" is listed as an example, but notes also use "e.g." to point at a real file.

## Self-check

- Format: all 420, 150 and 125 rows present, only allowed values, no duplicates.
- Relabel: 40 items drawn at random from all 695 (seed and list in `cache/relabel_sample.json`,
  second answers in `relabel_40_second.csv`; the sheets keep the first answers). 1 of 40 changed
  its answer: C001, `yes`/`cannot_tell` to `no`. Two more differ in confidence only (C044, S013).
- The relabel is weaker than a fresh pass: the same model in the same session did both, and the
  event items had been labelled shortly before, so some of those 9 answers were still in view.

## Limits of this pass

- Many script and version answers rest on the root or nearest manifest plus the lookups shown with the
  item; where a repository has dozens of manifests I did not open them all in the first pass (for
  example S013, checked in full only at the relabel).
- GitHub requests were capped at 1,950 in any rolling hour by a log in `cache/requests.log`.
- Before the relabel check I changed one of my own first answers for consistency with rule 13
  (C337, from `unsure` to `yes`/`true`), and one event (E029, from `real` to `not_real`).
