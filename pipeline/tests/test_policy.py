from ntr.policy import Uses, metrics, replay_repo

DAY = 86400


def life(**kw):
    base = {"repo": "r/x", "file": "AGENTS.md", "group": "agent", "ctype": "path", "born_verdict": "true", "truncated": False,
            "born_idx": 0, "false_idx": None, "end_idx": 100, "event": "still_true", "repair": None, "line_touch": [0], "target_touch": [], "struct_touch": []}
    base.update(kw)
    return base


def run(rows, n=101, trace=None, step=DAY):
    chain = {"offset": 0, "times": [1_700_000_000 + i * step for i in range(n)], "trace": trace or [0] * n}
    files = [{"repo": "r/x", "file": "AGENTS.md", "version_idx": [0]}]
    return replay_repo(rows, files, chain)


def test_uses_prefix_sums():
    u = Uses([0, 1, 0, 2, 1])
    assert u.count(0, 4) == 4 and u.count(2, 3) == 2 and u.count(4, 9) == 1 and u.count(3, 2) == 0
    assert u.nxt[0] == 1 and u.nxt[2] == 3 and u.nxt[5] == 5


def test_a_claim_that_goes_stale_and_stays():
    # born at commit 0, false from commit 40 (a deletion at 40), still in the note at HEAD (commit 100); one commit a day
    r = life(false_idx=40, event="became_false", repair="still_false", target_touch=[20, 40], struct_touch=[40])
    cell = run([r])["commits"]["agent|AGENTS.md"]["path"]
    assert cell["uses"] == 100 and cell["stale"] == 61  # commits 1..100; stale at 40..100
    m = lambda p: metrics(cell, p)
    assert m("never")["recall"] == 0 and m("never")["missed_per_1000_uses"] == 610
    assert m("check-at-use")["recall"] == 1 and m("check-at-use")["checks_per_use"] == 1 and m("check-at-use")["false_alarms"] == 0
    assert m("age>30d")["caught"] == 61 and m("age>30d")["false_alarms"] == 9  # flags commits 31..100
    assert m("age>90d")["caught"] == 10 and m("age>90d")["false_alarms"] == 0  # flags commits 91..100
    assert m("touched")["caught"] == 61 and m("touched")["false_alarms"] == 20  # flags from the first change (commit 20)
    assert m("touched-struct")["caught"] == 61 and m("touched-struct")["false_alarms"] == 0
    assert m("every-50-commits")["caught"] == 51 and m("every-50-commits")["checks"] == 3  # runs at 0, 50, 100; knows from 50
    assert m("every-10-commits")["recall"] == 1  # a run falls exactly on commit 40
    assert m("every-7-days")["caught"] >= 55 and m("every-30-days")["caught"] >= 32
    assert m("trigger+check")["recall"] == 1 and m("trigger+check")["checks"] == 2  # one check per change of the target
    assert m("trigger-struct+check")["recall"] == 1 and m("trigger-struct+check")["checks"] == 1
    assert m("ttl-30d")["checks"] == 3 and m("ttl-30d")["caught"] == 39  # re-checks at commits 31, 62, 93: knows from 62


def test_repair_ends_the_stale_stretch_and_line_edits_reset_age():
    # false at 40, removed from the note at 60: uses are commits 1..59, stale 40..59
    r = life(false_idx=40, event="became_false", repair="removed", end_idx=60, line_touch=[0, 35], target_touch=[40], struct_touch=[40])
    cell = run([r])["commits"]["agent|AGENTS.md"]["path"]
    assert cell["uses"] == 59 and cell["stale"] == 20
    assert metrics(cell, "age>30d")["caught"] == 0 and metrics(cell, "age>30d")["false_alarms"] == 4  # 31..34, then the edit at 35 resets the clock
    assert metrics(cell, "touched")["caught"] == 20


def test_only_claims_true_when_written_are_replayed_and_schemes_differ():
    born_false = life(born_verdict="false", false_idx=0, event=None, repair="still_false")
    stale = life(false_idx=40, event="became_false", repair="still_false", target_touch=[40], struct_touch=[40])
    trace = [0] * 101
    trace[10] = 2
    trace[50] = 2
    trace[70] = 1
    out = run([born_false, stale], trace=trace)
    assert out["commits"]["agent|AGENTS.md"]["path"]["claims"] == 1
    a = out["agent"]["agent|AGENTS.md"]["path"]
    assert a["uses"] == 2 and a["stale"] == 1
    assert metrics(a, "trigger+check")["caught"] == 1 and metrics(a, "trigger+check")["checks"] == 1  # checked at the agent commit after the change
    assert out["agent_or_bot"]["agent|AGENTS.md"]["path"]["uses"] == 3
    assert 15 <= out["uniform"]["agent|AGENTS.md"]["path"]["uses"] <= 20  # 20 moments per file; those before the claim existed do not count


def test_a_claim_that_moved_follows_the_note_it_moved_to():
    # written in CLAUDE.md at 0, moved to AGENTS.md at 30; an edit of AGENTS.md at 60 triggers a re-check, one of CLAUDE.md at 50 does not
    chain = {"offset": 0, "times": [1_700_000_000 + i * DAY for i in range(101)], "trace": [0] * 101}
    files = [{"repo": "r/x", "file": "CLAUDE.md", "fid": "CLAUDE.md", "version_idx": [0, 10, 30, 50]}, {"repo": "r/x", "file": "AGENTS.md", "fid": "AGENTS.md", "version_idx": [30, 60]}]
    r = life(file="CLAUDE.md", fid="CLAUDE.md", moves=[[30, "AGENTS.md"]], line_touch=[0, 30])
    out = replay_repo([r], files, chain)
    assert out["commits"]["agent|CLAUDE.md"]["path"]["policies"]["trigger+check"][2] == 3  # after commits 10, 30 and 60
    assert out["uniform"]["agent|CLAUDE.md"]["path"]["uses"] > 0
    plain = replay_repo([dict(r, moves=[])], files, chain)
    assert plain["commits"]["agent|CLAUDE.md"]["path"]["policies"]["trigger+check"][2] == 3  # 10, 30, 50
