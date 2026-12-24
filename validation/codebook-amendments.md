# Amendments to the codebook

For labelling after packet v1 only. `packet-v1/CODEBOOK.md` is locked, and none of these points changed a label of packet v1.
They come from the notes of the second labeller and from the items on which the passes disagreed.
Points 15 to 18 come from the notes of the second labeller of `packet-docs-v1`, which was labelled with the codebook as it stands; they changed no label of that packet either and hold for the held-out packet.

| # | Point that was unclear | Items | Rule from now on |
|---|---|---|---|
| 1 | Is a Dockerfile or a demo compose file the project's own manifest? | C378, S047 | Only when no manifest states the version and the note speaks of that image. Otherwise *cannot tell*. |
| 2 | A library's version that stands in for a server's ("Elasticsearch 7.17+") | C365 | *cannot tell*, unless the note names the library. |
| 3 | A version that comes only through another project's list of versions | C420 | *cannot tell*. |
| 4 | Two versions written as alternatives, one of them marked | C377 | The claim is true if the manifest allows either. |
| 5 | A folder "where new things go" that does not exist yet | C338, C347, C057 | Not a claim, unless the note says that something is already in it. |
| 6 | "The closest manifest" when a note at the root speaks about one part of the project | S006, E095 | The manifest of the part the sentence is about. |
| 7 | A stated minimum, and a profile or extra target that keeps an older one | C332 | True if any released part still supports the stated version. |
| 8 | A command with a placeholder as argument and a real script name | S117 | The claim is about the script. |
| 9 | "e.g." in front of a file that exists | E113, C-items under 2.1 case 1 | A claim if the sentence says something about that very file; an example if any file of the kind would do. |
| 10 | The note's text was changed by an earlier commit, not by the one in question | E091 (as first read) | Same code, `moved_note_still_right`; say which commit. |
| 11 | A range of supported versions that has become wrong ("3.9-3.12") | E118 | A claim about both ends. |
| 12 | The dependency lists are empty at that commit while the source still uses the framework | E011 | *cannot tell*. |
| 13 | A path that was already wrong before the commit in question | E009, E021, E025 | *not real*, code `other`, with the words "wrong before". |
| 14 | Generated files that the project's own settings still write to the named place | E017 | *not real*, code `generated_or_local`. |
| 15 | A folder that the note shows in its picture of the repository and that is also where new files go; it vanishes because git keeps no empty folders | README and CONTRIBUTING packet | A claim: the picture says that it is there. |
| 16 | A list of the files a command creates, in a repository that also commits them | README and CONTRIBUTING packet | A claim if the note shows them in its picture of the repository, otherwise something to be created (2.1 case 2). |
| 17 | A file name inside a command that the note shows | README and CONTRIBUTING packet | A claim if the command reads the file, not if the command writes it. |
| 18 | A note that calls a folder a leftover and forbids its use | README and CONTRIBUTING packet | Not a claim: the note does not lead anyone there. "Do not edit `legacy/`" without the word that it is a leftover stays a claim (2.1 case 5). |
