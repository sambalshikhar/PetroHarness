"""How an investigation ends: the rule a step's done, a step that asks for nothing and a step that opens nothing new are
read by. Each step's request says it (C5 step_stop); graph.decide asks whether a done or an empty step ends the
investigation (ends), graph.act whether the step's lookups opened nothing new (nothing_new). The step limit and
convergence end every investigation as well.

Step 1 writes hypotheses: a done there ends the investigation only when nothing is unsettled, and its lookups run even
beside a done. After step 1 the model's done stands, and so does a step that asks for nothing; a step whose lookups
open nothing new ends it. No unsettled point or flagged claim holds the investigation open: the settle call reads
every opened result next, and the writer's checker reads the answer.

    ends(k, done, unread, issues, last)                        a step that set done, or asks for nothing
    nothing_new(k, opened, carried, failed, unread, guides)    a step whose lookups opened nothing new
"""
from __future__ import annotations


def ends(k: int, done: bool, unread: list, issues: list, last: bool) -> bool:
    """Whether step k, which set done or runs no action, ends the investigation: when no point is unsettled and no claim
    flagged (issues), at the last step, or after step 1 on a done or a step that asks for nothing (a step whose actions
    could not be read, unread, asked for lookups: it goes on, and the next step reads why they did not run)."""
    return not issues or last or (k > 1 and (done or not unread))


def nothing_new(k: int, opened: list, carried: list, failed: int, unread: list, guides: set) -> bool:
    """Whether step k's lookups opened nothing a next step would read: after step 1, no result opened, none held back
    from the last step shown now, no lookup that failed or could not be read, no guide read the first time."""
    return k > 1 and not (opened or carried or failed or unread or guides)
