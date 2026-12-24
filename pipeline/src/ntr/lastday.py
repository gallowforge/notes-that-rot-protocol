"""The last day whose commits count (PROTOCOL.md, section 4.2).

Fixed by date before the run and already past when the plan was published. Every repository is therefore analysed at the same
moment, whenever it is cloned: a run that is interrupted, or repeated weeks later, reads the same histories.
"""

from datetime import datetime, timedelta, timezone

LAST_DAY = "2026-12-23"
END = (datetime.fromisoformat(LAST_DAY).replace(tzinfo=timezone.utc) + timedelta(days=1)).timestamp()  # the first moment that no longer counts


def last_commit(repo) -> str | None:
    """The newest commit on the first-parent line of the default branch that was committed on the last day or before it (UTC);
    None when the repository has none."""
    return next((sha for sha, t in reversed(repo.first_parent_chain()) if t < END), None)
