from ntr import packet

NOTE = "# Notes\n\nRun `make  test` first.\nSee `src/app.ts`.\n\nSee `src/app.ts` again.\n"


def claim(line, span, file="CLAUDE.md", ltext=""):
    return {"repo": "o/r", "file": file, "line": line, "span": span, "ltext": ltext}


def test_find_line_keeps_the_recorded_line_or_takes_the_nearest():
    assert packet.find_line(NOTE, 6, claim(6, "`src/app.ts`")) == 6
    assert packet.find_line(NOTE, 5, claim(5, "`src/app.ts`")) in (4, 6)
    assert packet.find_line(NOTE, 1, claim(1, "make test")) == 3  # white space was normalised
    assert packet.find_line(NOTE, 1, claim(1, "`gone.ts`")) is None


def test_a_note_renamed_later_is_found_under_its_old_name_even_if_the_new_name_was_taken(monkeypatch):
    files = {"CLAUDE.md": "Read AGENTS.md.\n", "AGENTS.md": NOTE}
    monkeypatch.setattr(packet, "file_at", lambda repo, path, sha: files.get(path))
    assert packet.note_at(claim(4, "`src/app.ts`"), "c0", list(files)) == ("AGENTS.md", NOTE, 4)
    assert packet.note_at(claim(1, "`gone.ts`"), "c0", list(files))[0] == "CLAUDE.md"
