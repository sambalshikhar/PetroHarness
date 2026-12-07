"""agent.ending: how an investigation ends. The loop's use of the rule (a run that stops at the first step that opens
nothing new, step 1's lookups beside a done, the rule said in the step's request) is tested in
test_investigation_end_and_repair.py.

    .venv/bin/python -m pytest tests/agent/test_ending.py -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src")]
from petroharness.agent.ending import ends, nothing_new  # noqa: E402


@pytest.mark.parametrize("k,done,unread,issues,last,end", [
    (2, True, [], [], False, True),                  # nothing unsettled
    (2, True, [], ["point 2"], False, True),         # a done after step 1 stands, issues or not
    (8, False, [], ["point 2"], True, True),         # the last step
    (1, True, [], ["point 2"], False, False),        # step 1 never ends on a done
    (1, False, [], ["point 2"], False, False),       # nor on a step 1 that asks for nothing
    (1, True, [], [], False, True),                  # unless nothing is unsettled
    (3, False, [], ["point 2"], False, True),        # a later step that asks for nothing
    (3, False, ["?"], ["point 2"], False, False),    # its lookups could not be read: it goes on
])
def test_a_done_or_an_empty_step_ends_the_investigation_after_step_1(k, done, unread, issues, last, end):
    assert ends(k, done, unread, issues, last) is end


@pytest.mark.parametrize("k,opened,carried,failed,unread,guides,stop", [
    (2, [], [], 0, [], set(), True),
    (1, [], [], 0, [], set(), False),                # step 1
    (2, ["E4"], [], 0, [], set(), False),            # a result opened
    (2, [], ["E3"], 0, [], set(), False),            # a result held back from the last step, shown now
    (2, [], [], 1, [], set(), False),                # a lookup failed: its message is news
    (2, [], [], 0, ["{}"], set(), False),            # a lookup could not be read
    (2, [], [], 0, None, {"porosity"}, False),       # a guide read the first time
])
def test_a_step_that_opens_nothing_new_ends_the_investigation(k, opened, carried, failed, unread, guides, stop):
    assert nothing_new(k, opened, carried, failed, unread, guides) is stop
