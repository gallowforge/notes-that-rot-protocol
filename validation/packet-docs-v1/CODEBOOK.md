# Codebook for the validation (grammar 1.1)

This codebook defines every answer a labeller gives. It is written so that two labellers who have never
seen each other's work give the same answer to the same item. When a case is not covered, write what you
decided and why in the `note` column; do not ask the other labeller.

The rules here say what a careful reader of the note would conclude. They are not a description of the
program that is being checked, and in places they are stricter than it. The program accepts a path that
exists only under a longer path or only in another letter case; this codebook calls such a path false.
Follow the codebook. The difference is one of the things the labels are there to measure.

A labeller can be a person or a language model. The results name which one made each pass.

## 1. What is being judged

Coding agents read instruction files in a repository (`AGENTS.md`, `CLAUDE.md`,
`.github/copilot-instructions.md`, `.cursorrules`, `GEMINI.md` and similar). A program has pulled
**claims** out of such files. A claim is a statement that can be checked against the repository's files
at one commit. There are three kinds:

| Kind | The claim says | Example in a note |
|---|---|---|
| path | a file or folder exists at this path in this repository | "handlers live in `src/api/handlers/`" |
| command | a command the note tells the reader to run is defined in this repository: a `make` target, a `package.json` script, a task-runner recipe, a script file, a Go package path, a Python module, a cargo package or alias | "run `make lint` before committing" |
| version | this project uses this version of a tool or dependency | "we use Node 20", "React 19" |

You judge each claim **at one commit**, which the item gives you. For claim items (C) it is the commit
that first put the claim into the file. For claims still in a note (S) it is the latest commit of the
repository when the data were collected. Nothing later matters.

You never run anything from a repository. Every judgement is made by reading files on GitHub at the
given commit.

## 2. Claim items (`claims.md`, answer sheet `answers_claims_<you>.csv`)

Each item shows: the repository, the file and line, the commit, the claim as the program read it, the
lines around it, two links (the file at that commit, the repository at that commit), and a few lookups
in that commit's file list. The lookups are raw name searches. They are there to save you clicks. They
are not a judgement, and they can mislead (a file with the same name in another folder is not
necessarily the one the note means).

### 2.1 `is_claim`: is this a statement about this repository as it is?

Answer **yes** when a careful reader of the note would take the marked text to mean that the thing
exists, works or is used in *this* repository *now* (at that commit).

Answer **no** when the text is any of these:

1. **An example or placeholder.** "for example `src/components/Button.tsx`", `path/to/file`,
   `your-module`, `<name>`, `foo/bar.py`, a name inside a code sample that shows a pattern.
2. **Something to be created.** "create `docs/plan.md`", "new migrations go in `db/migrations/NNN.sql`",
   a to-do list, a plan, a template for future work. A folder where new files should go counts as a
   claim only if the note says or clearly implies the folder is already there.
3. **Something outside the repository.** A path on the reader's machine (`~/.config/...`,
   `/usr/local/...`), a URL route (`/api/users`), a path in another repository or in a dependency, a
   package name that looks like a path, a container path, a branch name.
4. **A generated or local file the note says is not committed.** Build output, caches, `.env` (when
   the note treats it as a local file), logs, `node_modules`.
5. **A prohibition or a negative.** "do not edit `legacy/`" still claims the folder exists: answer
   yes. But "there is no `tests/` folder" claims the opposite: answer no.
6. **Not the kind the program says.** The text is a word, an identifier, a version of something else
   ("HTTP 2", "Section 3.1", "Python 2 is not supported"), or a command of an external tool that needs
   nothing from this repository (`npm install`, `git status`, `docker ps`).
7. **A version the project does not claim to use now.** "upgrade to React 19", "since Node 18",
   "PHPUnit 12 expects file names to match", "PHP 8.1+ enums" (where a feature exists), "tested on Python 3.9 to 3.12" (a range of supported versions is a claim only when the program's
   claim reads as a minimum, shown as `name@X+`), versions of a CI image.
8. **A description of another project**, of a template, or of a generic layout that is plainly not
   this repository (for example a tree diagram whose top-level folders do not exist here).

Answer **unsure** only when you have read the surrounding lines and still cannot decide between yes
and no. Say why in `note`.

For commands: the claim is about the part the repository must provide. For `npm run build` the claim
is "package.json defines a script called `build`". For `./scripts/deploy.sh staging` it is "the file
`scripts/deploy.sh` exists". For `make test` it is "a Makefile here has a target `test`".

### 2.2 `truth`: at that commit, is the claim true?

Fill this in only when `is_claim` is yes (leave it empty otherwise).

**true**: the thing is there at that commit, in a place a reader of this note would look.

- A path is true when it exists relative to the repository root, relative to the folder of the note,
  or relative to a folder the note names as the working directory ("in `frontend/`: ..."). A path
  that exists only somewhere unrelated is **false**; a path that exists under a clear parent the note
  set up in its text (a heading "## packages/core", a tree diagram's root) is true.
- Letter case counts on a case-sensitive file system: `Readme.md` for `README.md` is **false**. Note
  it.
- A folder claim is true if the folder exists; a file claim is true if the file exists. If the note
  says folder and it is a file (or the reverse), answer true and note it.
- A `make` target is true when a Makefile at the root, in the note's folder or in the named working
  directory defines it (a rule, a `.PHONY` entry or a pattern rule that matches), including through an
  `include` you can follow. A script is true when `"scripts"` of the relevant `package.json` has that
  key: the one at the root, in the note's folder, in the named directory, or in the workspace package
  the command names (`--filter`, `-w`, `--prefix`). If the script exists only in an unrelated package,
  answer **false**.
- A version claim is true when the project's own manifest allows the stated version, compared only on
  the parts the note states: "React 19" is true for `"react": "^19.1.0"` and for `"19.x"`, false for
  `"^18.3.0"`. "Node 20" is true for `.nvmrc` `20.11.1` and for `engines.node` `>=20`; it is
  **false** for `.nvmrc` `22`. A minimum ("Node 20+", "Python 3.10 or later") is true when the
  manifest's minimum is the same on the stated parts, false when the manifest requires more, and
  `cannot_tell` when the manifest requires less. Lock files do not count as the project's statement.
  A manifest that states only a compilation target (a Maven or Gradle `release`, `source` or `target`
  level, a .NET `TargetFramework`) makes "Java 17" true when the target is 17, false when the target is
  higher, and `cannot_tell` when it is lower: a newer JDK can build for an older target.
  When manifests disagree with each other, answer true if the one closest to the note (same folder,
  then root) agrees.

**false**: the thing is not there at that commit, anywhere a reader would look, and it is not one of
the cases of 2.1.

**cannot_tell**: the repository does not let you decide by reading: the Makefile builds its targets
with macros or includes a file that is not in the repository; the target is produced by a generator
(CMake, autotools); the `package.json` is not plain JSON; no manifest states the tool's version; the
file list of that commit cannot be loaded. Say which in `note`.

### 2.3 `elsewhere`

Fill this in only when `truth` is false. **yes**: the thing does exist somewhere else in the repository
at that commit, under a place a reader could find with a search but not the place the note names (the
file sits in another folder, the script is defined in another package, the name differs only in letter
case). **no**: it exists nowhere, or it is a version claim.

### 2.4 `confidence`

**high** when you would be surprised if a second careful reader disagreed. **low** otherwise.

## 3. History events (`events.md`, answer sheet `answers_events_<you>.csv`)

Each item is a claim that was true when it was written, and one later commit. The question is about
that later commit only:

> After this commit, would a reader who follows the note at that point be misled? That is: the note
> still makes the claim, and the claim is no longer true.

### 3.1 `event`

**real**: before the commit the claim held; after it, the note still says it and it no longer holds.
Typical cases: the file or folder was deleted, renamed or moved and the note still has the old path;
the `make` target or script was removed or renamed; the manifest now pins another version and the note
still states the old one.

**not_real**: any of these. Give the reason in `why_not`:

| `why_not` | Meaning |
|---|---|
| `still_there` | the thing still exists after the commit where the note says it is (the program looked in the wrong place, or missed a pattern rule, an include, a workspace) |
| `moved_note_still_right` | the thing moved, but the note's wording still leads to it (for example the note names a folder that still exists and the claim was only about the folder, or the note's own text was changed by the same commit so that it no longer makes the claim) |
| `not_about_this_repository` | the claim was never about this repository's own files (see 2.1, cases 3 and 8) |
| `not_a_claim` | the text was an example, a placeholder, a plan or not a claim of that kind (see 2.1, cases 1, 2, 5, 6, 7) |
| `generated_or_local` | the thing is build output or a local, uncommitted file whose removal from version control does not make the note wrong |
| `other` | anything else; explain in `note` |

**cannot_tell**: the commit or the files cannot be loaded, or the build system makes it undecidable
by reading (see 2.2).

A commit that deletes the thing **and** restores it under the same name later is still **real** at
this commit. A commit that renames `a/` to `b/` while the note says `a/` is **real** even if every
developer knows about the rename: the question is what the note says.

### 3.2 `confidence`

As in 2.4.

## 4. Claims still in a note (`still.md`, answer sheet `answers_still_<you>.csv`)

Same questions, same columns and same rules as in section 2, asked at the latest commit: is the text,
as the note stands there, a statement about this repository as it is, and is it true at that commit?
The claim was written earlier and the repository has moved on since. Some of these claims are now
wrong and some are not; nothing in the item tells you which. Look at the place the note names first,
and only then at the lookups.

If the note no longer contains the claim at that commit, answer `unsure` and say so.

## 5. Worked examples

| Text in the note | Kind | `is_claim` | `truth` | Why |
|---|---|---|---|---|
| "Tests live in `tests/unit/`." and the folder exists | path | yes | true | |
| "Tests live in `tests/unit/`." and only `test/unit/` exists | path | yes | false | the note's path is wrong |
| "e.g. add `src/routes/users.ts`" | path | no | | example |
| "`~/.claude/settings.json`" | path | no | | outside the repository |
| "Run `pnpm test`" and root `package.json` has `"test"` | command | yes | true | |
| "Run `npm run typecheck`" and no `package.json` anywhere has that key | command | yes | false | |
| "Run `npm run typecheck`" and only `examples/demo/package.json` has it, with nothing in the note pointing there | command | yes | false | a reader at the root gets an error |
| "`make docs`" and the Makefile has `include $(shell find mk -name '*.mk')` | command | yes | cannot_tell | computed include |
| "`npm install`" | command | no | | needs nothing from the repository |
| "We use React 19" and `package.json` says `"react": "^18.2.0"` | version | yes | false | |
| "Requires Node 20+" and `engines.node` is `>=18` | version | yes | cannot_tell | the note asks for more than the manifest enforces |
| "Migrating to Tailwind 4" | version | no | | a plan, not the version in use |

## 6. When two labellers disagree

The two passes are independent: neither labeller sees the other's answers or the program's verdict
until both sheets are complete and locked (the files are committed before they are compared).
Agreement is computed on the locked sheets and reported as it is.

Disagreements are then resolved by this rule, in order:

1. Each labeller re-reads the item and this codebook alone and may change their own answer only by
   citing the rule of this codebook that their first answer broke. Changes are recorded.
2. Items still in disagreement are decided by reading the item once more with both notes side by side.
   The final label must cite a rule of this codebook, and who decided is recorded.
3. If no rule decides the item, the final label is `cannot_tell`, the item counts **against** the program in every precision figure, and the case is written into
   the codebook's amendment log below. An amendment applies to later labelling only; it never changes
   labels already locked.

Reported with every validation number: the figure from the resolved labels (main), from each pass
alone, and from the items on which both passes agreed before any discussion.

## 7. Amendment log

No amendments yet.
