# What is counted, and the questions

**The projects.** 4,000 public GitHub projects that have, or had, an instruction file for coding agents (`AGENTS.md`, `CLAUDE.md`, `.cursorrules`, Copilot instructions and the like). Half were drawn at random from a published list of projects that had one when it was made, between September 2025 and March 2026. Half were drawn in December 2026 from what GitHub's search returned, among projects that had one then: about a third with fewer than 50 stars, a third with more than 1,000, the rest between, spread over twelve programming languages. They stand for these 4,000 and not for all of GitHub. A text that stands in several projects is left out.

**A claim** is a statement in such a file that a program can check against the project at one commit. A **path** claim names a file or folder of the project; it is true when that exists. A **command** claim gives a command such as `npm run build`; it is true when the script or target is defined. A **version** claim says which version of a tool or library the project uses; it is true when the project's own files agree. **Only claims that were true when they were written are followed**, from that commit until the claim leaves the file or the data end, on 23 December 2026.

**A breaking change** is a commit on the main branch after which the claim, as it stood, would be false. It is **corrected at once** when the same commit also removes or corrects the claim. Otherwise the claim is **left stale**: the file says something false, for an hour or for good.

**A use** is any later commit on the main branch while the claim is still in the file. **Claim-month:** one claim, true, for one month.

**By use / by project.** *By use* adds up all projects, so busy ones count more. *By project* takes each project's own share and averages them.

**"Clear"** means: outside the 95% interval, projects being the unit, and not caused by one single project. Otherwise the answer is the option with "no clear" in it.

| | Question | Options |
| --- | --- | --- |
| `Q01` | How many **path** claims are left stale per 100 claim-months in 2026? | `under 0.2`, `0.2 to 0.5`, `0.5 to 1`, `1 to 2`, `over 2` |
| `Q02` | How many **version** claims are left stale per 100 claim-months in 2026? | `under 0.5`, `0.5 to 1`, `1 to 2`, `2 to 4`, `over 4` |
| `Q03` | Which kind of claim is left stale at the highest rate? | `path`, `command`, `version`, `no clear order` |
| `Q04` | Path claims: is the rate in the first 30 days after writing higher or lower than from day 31 to day 180? | `higher`, `no clear difference`, `lower` |
| `Q05` | Path claims: where is the rate higher, in the instruction files or in `README.md` and `CONTRIBUTING.md` of the same projects? | `instruction files`, `no clear difference`, `README and CONTRIBUTING` |
| `Q06` | Of all breaking changes of **path** claims, what share is corrected at once? | `under 20%`, `20 to 40%`, `40 to 60%`, `60 to 80%`, `over 80%` |
| `Q07` | For which kind is the largest share corrected at once? | `path`, `command`, `version`, `no clear order` |
| `Q08` | Path claims, last quarter of 2025 to last quarter of 2026: does the share corrected at once rise or fall? | `rises`, `no clear change`, `falls` |
| `Q09` | The same share, in the last quarter of 2025 alone | `under 20%`, `20 to 40%`, `40 to 60%`, `60 to 80%`, `over 80%` |
| `Q10` | The same share, in the last quarter of 2026 alone | `under 20%`, `20 to 40%`, `40 to 60%`, `60 to 80%`, `over 80%` |
| `Q11` | Of the path claims left stale, what share has been put right by the end (the file no longer says it, or the path is back)? | `under 20%`, `20 to 40%`, `40 to 60%`, `60 to 80%`, `over 80%` |
| `Q12` | Once stale, are version claims put right faster or slower than path claims? | `faster`, `no clear difference`, `slower` |
| `Q13` | Somebody checks a claim, trusts the result for 30 days, and checks again at the first use after that. Of all uses at which a **path** claim is stale, at what share does this person know it? *By use* | `under 40%`, `40 to 60%`, `60 to 80%`, `80 to 95%`, `over 95%` |
| `Q14` | The same, *by project* | `under 40%`, `40 to 60%`, `60 to 80%`, `80 to 95%`, `over 95%` |
| `Q15` | Another person checks nothing and distrusts every claim whose line is older than 90 days. Of all uses at which a path claim is **true**, at what share is it distrusted? *By use* | `under 20%`, `20 to 40%`, `40 to 60%`, `60 to 80%`, `over 80%` |
| `Q16` | Path claims: one tool checks again at the first use after the file was added, deleted or renamed, or the note was changed. Another checks again at the first use after 7 days. Which runs more checks per use? *By project*. "Clear" here: by more than 2 checks per 100 uses | `after a change`, `no clear difference`, `after 7 days` |
| `Q17` | Now be generous: a path claim corrected **up to 60 days after** the breaking change also counts as corrected in time. Inside one and the same project, last quarter of 2025 to last quarter of 2026: does the share that is **not** corrected in time rise or fall? | `rises`, `no clear change`, `falls` |
