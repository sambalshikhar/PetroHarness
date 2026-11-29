"""The web UI's live progress (src/petroharness/ui/progress.py): the client wrapper passes every call through
unchanged and reports it; the results a prompt shows are read as the model read them; replies are read with the
harness's own parsers.

    python -m pytest tests/ui -q
"""
import json

import pytest

from petroharness.agent import components as C
from petroharness.llm import Usage
from petroharness.ui import progress as P


class Echo:
    """An inner client that records its calls and replies with a fixed text."""

    def __init__(self, reply="{}", fail=None):
        self.reply, self.fail, self.calls = reply, fail, []
        self.cfg = "the inner config"

    def replays_reasoning(self):
        return "inner"

    def chat(self, stage, messages, usage, max_tokens, *args, **kwargs):
        self.calls.append((stage, messages, usage, max_tokens, args, kwargs))
        if self.fail:
            raise self.fail
        usage.log.append({"stage": stage, "prompt_tokens": 100, "completion_tokens": 7, "seconds": 0.1})
        return self.reply


@pytest.mark.parametrize("stage, kind", [
    ("read", ("read", None)), ("read_retry", ("read", None)), ("step_1", ("step", 1)), ("step_12_retry", ("step", 12)),
    ("step_1_points", ("step", 1)), ("step_3_fix", ("step", 3)), ("settle", ("settle", None)),
    ("step_0_fix", ("settle", None)), ("writer", ("writer", None)), ("writer_again", ("writer", None)),
    ("repair_2", ("repair", 2)), ("repair_1_again", ("repair", 1)), ("something", ("other", None))])
def test_stage_kinds(stage, kind):
    assert P.kind_of(stage) == kind


def test_the_call_passes_through_unchanged():
    inner = Echo(reply='{"topics": ["porosity"], "named": ["PHIE"]}')
    events = []
    llm = P.Observed(inner, events.append)
    msgs = [{"role": "system", "content": "s"}, {"role": "user", "content": "q"}]
    usage = Usage()
    schema = {"type": "object"}
    out = llm.chat("read", msgs, usage, 512, json_schema=schema, temperature=0.3, retry=True)
    assert out == inner.reply
    assert inner.calls == [("read", msgs, usage, 512, (), {"json_schema": schema, "temperature": 0.3, "retry": True})]
    assert inner.calls[0][1] is msgs and inner.calls[0][2] is usage            # the same objects, not copies
    assert llm.replays_reasoning() == "inner" and llm.cfg == "the inner config"     # everything else is the inner's
    assert [e["kind"] for e in events] == ["call", "reply"]
    call, reply = events
    assert call == {"kind": "call", "stage": "read", "type": "read", "n": 1}
    assert reply["n"] == 1 and reply["prompt_tokens"] == 100 and reply["completion_tokens"] == 7
    assert reply["topics"] == ["porosity"] and reply["named"] == ["PHIE"] and reply["seconds"] >= 0


def test_the_harness_recording_wraps_it_as_it_wraps_the_llm():
    """components.recording replaces the client's chat on the instance (the trace's per-call attribution)."""
    inner = Echo(reply="answer")
    events, trace = [], {}
    llm = P.Observed(inner, events.append)
    C.recording(llm, trace, None)
    assert llm.chat("writer", [{"role": "user", "content": "x"}], Usage(), 10) == "answer"
    assert [c["stage"] for c in trace["calls"]] == ["writer"] and [e["kind"] for e in events] == ["call", "reply"]


def test_a_failed_call_is_reported_and_raised():
    events = []
    llm = P.Observed(Echo(fail=TimeoutError("no answer")), events.append)
    with pytest.raises(TimeoutError):
        llm.chat("step_2", [{"role": "user", "content": "x"}], Usage(), 10)
    assert events[-1]["kind"] == "reply" and events[-1]["error"] == "TimeoutError: no answer"


class Thinker(Echo):
    """An inner client that leaves its call's reasoning as petroharness.llm.LLM does (last_reasoning)."""

    def __init__(self, reply="{}", reasoning=""):
        super().__init__(reply)
        self.reasoning = reasoning

    def chat(self, *args, **kwargs):
        self.last_reasoning = self.reasoning
        return super().chat(*args, **kwargs)


def test_a_reply_carries_the_calls_reasoning():
    events = []
    text = "  The question asks for the mean PHIE.\nnext: stats on PHIE.  "
    out = P.Observed(Thinker(reply="done", reasoning=text), events.append).chat("step_1", [{"role": "user", "content": "x"}], Usage(), 10)
    assert out == "done"                                          # the reply itself is unchanged
    assert events[-1]["thinking"] == text.strip() and events[-1]["thinking_chars"] == len(text)


@pytest.mark.parametrize("inner", [Echo(), Thinker(reasoning=""), Thinker(reasoning="  \n ")])
def test_no_reasoning_no_thinking(inner):
    events = []
    P.Observed(inner, events.append).chat("read", [{"role": "user", "content": "x"}], Usage(), 10)
    assert "thinking" not in events[-1] and "thinking_chars" not in events[-1]


def test_a_long_reasoning_keeps_its_start_and_its_end():
    text = "a" * 5000 + "MIDDLE" + "b" * 9000
    out = P.clip_thinking(text)
    assert out.startswith("a" * P.THINK_HEAD) and out.endswith("b" * P.THINK_TAIL) and "MIDDLE" not in out
    assert f"[… {len(text) - P.THINK_HEAD - P.THINK_TAIL:,} characters left out …]" in out
    assert P.clip_thinking(" short ") == "short"


class Streamer(Echo):
    """An inner client that streams as petroharness.llm.LLM does: to stream_to, while it is set."""

    stream_to = None

    def __init__(self, pieces, fail=None):
        super().__init__(reply="{}", fail=fail)
        self.pieces, self.listeners = pieces, []

    def chat(self, *args, **kwargs):
        self.listeners.append(self.stream_to)
        for kind, text in self.pieces:
            self.stream_to(kind, text)
        return super().chat(*args, **kwargs)


def test_a_call_in_flight_goes_to_live_as_it_streams(monkeypatch):
    monkeypatch.setattr(P, "LIVE_EVERY", 0.0)                   # every piece
    inner, events, live = Streamer([("reasoning", "First "), ("reasoning", "PHIE."), ("content", "{}")]), [], []
    P.Observed(inner, events.append, live=live.append).chat("step_2", [{"role": "user", "content": "x"}], Usage(), 10)
    assert [(x.get("thinking"), x.get("thinking_chars"), x.get("reply_chars")) for x in live] == [
        ("First ", 6, 0), ("First PHIE.", 11, 0), ("First PHIE.", 11, 2), (None, None, None)]   # then cleared
    assert live[0]["n"] == 1 and live[0]["stage"] == "step_2"
    assert inner.listeners[0] is not None and inner.stream_to is None                   # set for the call only
    assert all(e["kind"] != "live" for e in events)                                       # not an event: never saved


def test_live_keeps_the_whole_reasoning_and_is_cleared_after_a_failure(monkeypatch):
    monkeypatch.setattr(P, "LIVE_EVERY", 0.0)
    live = []
    inner = Streamer([("reasoning", "a" * (P.LIVE_CHARS + 50) + "END")], fail=TimeoutError("no answer"))
    with pytest.raises(TimeoutError):
        P.Observed(inner, [].append, live=live.append).chat("writer", [{"role": "user", "content": "x"}], Usage(), 10)
    assert live[0]["thinking"] == "a" * (P.LIVE_CHARS + 50) + "END" and live[0]["thinking_chars"] == P.LIVE_CHARS + 53
    assert live[-1] == {} and inner.stream_to is None


def test_live_keeps_the_last_of_a_reasoning_longer_than_it_keeps(monkeypatch):
    monkeypatch.setattr(P, "LIVE_EVERY", 0.0)
    monkeypatch.setattr(P, "LIVE_KEEP", 10)
    live = []
    inner = Streamer([("reasoning", "0123456789"), ("reasoning", "abcde")])
    P.Observed(inner, [].append, live=live.append).chat("step_1", [{"role": "user", "content": "x"}], Usage(), 10)
    assert live[1]["thinking"] == "56789abcde" and live[1]["thinking_chars"] == 15
    # a page that stopped at character 3 is given what is still kept, and told where it starts
    assert P.Observed.live_view(live[1], 3, 1) == live[1] | {"from": 5, "thinking": "56789abcde"}


def test_a_page_reads_the_reasoning_piece_by_piece():
    """live_view: from where the page stopped; the whole call when the page had another call; the last LIVE_CHARS for
    a page that names no place."""
    now = {"n": 4, "stage": "step_2", "thinking": "First PHIE. Then SW.", "thinking_chars": 20, "reply_chars": 0}
    view = P.Observed.live_view
    assert view({}) == {} and view({}, 5, 4) == {}
    assert view(now, 0, 4)["thinking"] == "First PHIE. Then SW." and view(now, 0, 4)["from"] == 0
    assert view(now, 12, 4) == now | {"from": 12, "thinking": "Then SW."}
    assert view(now, 12) == now | {"from": 12, "thinking": "Then SW."}              # no call named: this one
    assert view(now, 20, 4)["thinking"] == "" and view(now, 99, 4)["from"] == 20      # nothing new; never past the end
    assert view(now, 12, 3) == now | {"from": 0, "thinking": "First PHIE. Then SW."}  # the page had the call before
    long = {"n": 1, "thinking": "x" * (P.LIVE_CHARS + 7), "thinking_chars": P.LIVE_CHARS + 7}
    assert view(long)["from"] == 7 and len(view(long)["thinking"]) == P.LIVE_CHARS
    pieces, at = [], 0                                           # read in three polls as the reasoning grows
    for said in ("First ", "First PHIE. ", "First PHIE. Then SW."):
        got = view({"n": 4, "thinking": said, "thinking_chars": len(said)}, at, 4)
        pieces.append(got["thinking"])
        at = got["from"] + len(got["thinking"])
    assert pieces == ["First ", "PHIE. ", "Then SW."] and "".join(pieces) == "First PHIE. Then SW."


def test_an_edit_carries_what_the_finding_means_and_what_could_change_it():
    got = P.read_reply_of("step_2", '{"focus": "pay by zone", "edits": [{"op": "add", "point": 1, "grade": "low", '
                          '"text": "SW 0.31 in Z5", "means": "Only the clean sands read low SW.", '
                          '"weak": "Bad hole in Z2.", "ev": ["E1"]}, {"op": "revise", "id": "C2", "means": "' + "m" * 900
                          + '"}], "next": [], "done": false}')
    assert got["edits"][0] == {"op": "add", "point": 1, "grade": "low", "text": "SW 0.31 in Z5",
                               "means": "Only the clean sands read low SW.", "weak": "Bad hole in Z2.", "ev": ["E1"]}
    assert got["edits"][1] == {"op": "revise", "id": "C2", "means": "m" * P.EDIT_CHARS}


def test_a_client_that_cannot_stream_is_not_followed():
    live = []
    P.Observed(Echo(), [].append, live=live.append).chat("read", [{"role": "user", "content": "x"}], Usage(), 10)
    assert live == []


def test_step_replies_are_read_with_the_harness_parser():
    text = json.dumps({"focus": "where is net pay", "points": ["Where?", "How thick?"], "asks": "Where is pay?",
                       "intent": "locate", "edits": [{"op": "add", "point": 1, "text": "Pay in Z2", "grade": "low",
                                                      "ev": ["E1"]}],
                       "next": [{"runs": "NET_PAY"}, {"stats": ["SW", "PHIE"]}, {"guide": "porosity"}, "nonsense"],
                       "done": False})
    got = P.read_reply_of("step_1", text)
    assert got["focus"] == "where is net pay" and got["intent"] == "locate" and got["asks"] == "Where is pay?"
    assert got["points"] == ["Where?", "How thick?"] and got["done"] is False
    assert got["next"][:3] == ['runs {"condition": "NET_PAY"}', 'stats {"curves": ["SW", "PHIE"]}', "guide porosity"]
    assert got["next"][3].startswith("(not an action")
    assert got["edits"] == [{"op": "add", "point": 1, "grade": "low", "text": "Pay in Z2", "ev": ["E1"]}]
    assert P.read_reply_of("step_2", "not json at all")["unreadable"] is True
    assert P.read_reply_of("step_2", "") == {"empty": True}
    assert P.read_reply_of("settle", '{"edits": [{"op": "drop", "id": "C2", "why": "no support"}], "done": true}') \
        == {"edits": [{"op": "drop", "id": "C2", "text": "no support"}]}
    assert P.read_reply_of("read", "{}")["unreadable"] is True
    assert P.read_reply_of("writer", "## A\ntext") == {"draft": "## A\ntext", "chars": 9}


def test_a_reply_the_loop_salvages_is_shown_as_salvaged_not_unreadable():
    """A step reply cut off before its last brace: the loop reads the edits and actions it holds (salvage), so the
    page shows them, marked salvaged, rather than "could not be read; the harness asks the model to fix it"."""
    from petroharness.agent import replies as RP
    cut = ('{"focus": "pay by zone", "edits": [{"op": "add", "point": 1, "grade": "low", "text": "Pay in Z2", '
           '"ev": ["E1"]}], "next": [{"runs": {"condition": "NET_PAY"}}], "done": false')
    assert RP.complete_salvage(cut) is not None
    got = P.read_reply_of("step_2", cut)
    assert got.get("salvaged") is True and "unreadable" not in got
    assert got["edits"] == [{"op": "add", "point": 1, "grade": "low", "text": "Pay in Z2", "ev": ["E1"]}]


# --- results as the prompts show them -----------------------------------------------------------------------------------

E1 = "stats of PHIE, VCL\nPHIE [v/v]\n  Z1 mean 0.12 (n 40)\n  zones pooled: mean 0.11"
E2 = "runs of NET_PAY\n  Z2: 1010.5-1012.0 (1.5)\n  total 1.5 in 1 run"
E3_DIGEST = "section porosity.classes\n  classes (by zone)\n  (12 more lines: get E3 with find: a zone (Z1-Z2), a curve, class, parameter or depth)"
E3 = "section porosity.classes\n  classes (by zone)\n" + "\n".join(f"  line {i}" for i in range(12))


def test_results_in_a_step_prompt():
    withheld = C.text("C8", "withheld")
    prompt = (f"QUESTION:\nq\n\nTHE MAP\nmap text [not a result]\n\nOPENED (fetch exact lines with get or find):\n"
              f"  E1 stats PHIE, VCL\n  E2 runs NET_PAY\n\n[E3] {E3_DIGEST}\n\n"
              f"NEW (from step 2):\n[E1] (opened before: stats PHIE, VCL) {E1}\n\n[E2] {E2}\n\n"
              f"{C.fill('C8', 'shown_above', id='E2')}\n\n[E2] runs NET_PAY (find: Z2)\n  Z2: 1010.5-1012.0\n\n"
              f"[E1] nothing in E1 matches Z9 (zone Z9)\n\n{withheld}[E4] stats SW\n[E5] runs SW < 0.5\n\n"
              "Step 3 of 8: reply with JSON.")
    got = P.results_in(prompt)
    assert set(got) == {"E1", "E2", "E3"}                       # E4 and E5 are only listed as withheld
    assert got["E1"] == (E1, False) and got["E2"] == (E2, False)
    assert got["E3"] == (E3_DIGEST, True)


def test_results_in_the_first_look_and_all_results():
    first = f"FIRST LOOK (each zone's key curves for the topics you chose: porosity; opened for you):\n[E1] {E1}\n\nStep 1."
    assert P.results_in(first) == {"E1": (E1, False)}
    settle = f"ALL RESULTS:\n[E1] {E1}\n\n[E2] {E2}\n\n[E3] {E3}\n\nBOOKKEEPING (lists)"
    assert P.results_in(settle) == {"E1": (E1, False), "E2": (E2, False), "E3": (E3, False)}
    writer = (f"RESULT LINES (what the claims cite):\n[E1] stats PHIE, VCL (for C1)\n  Z1 mean 0.12\n\n"
              f"[E2] runs NET_PAY (for C2: holds 1.5)\n  total 1.5\n\nALL RESULTS (everything the investigation "
              f"computed):\n[E1] {E1}\n\nTHE MAP\nm")
    assert P.results_in(writer) == {"E1": (E1, False)}


def test_each_result_is_emitted_once_and_again_when_seen_whole():
    events = []
    llm = P.Observed(Echo(reply='{"edits": [], "next": [], "done": true}'), events.append)
    llm.chat("step_2", [{"role": "system", "content": "s"}, {"role": "user", "content": f"NEW (from step 1):\n[E1] {E1}\n\n[E3] {E3_DIGEST}\n\nx"}], Usage(), 10)
    llm.chat("step_2_retry", [{"role": "system", "content": "s"}, {"role": "user", "content": f"NEW (from step 1):\n[E1] {E1}\n\n[E3] {E3_DIGEST}\n\nx"}], Usage(), 10)
    llm.chat("settle", [{"role": "user", "content": f"ALL RESULTS:\n[E1] {E1}\n\n[E3] {E3}\n\nend"}], Usage(), 10)
    shown = [(e["stage"], [(i["id"], i["digest"]) for i in e["items"]]) for e in events if e["kind"] == "results"]
    assert shown == [("step_2", [("E1", False), ("E3", True)]), ("settle", [("E3", False)])]
    assert llm.results["E3"] == (E3, False)
    first = next(e for e in events if e["kind"] == "results")
    assert first["items"][0]["title"] == "stats of PHIE, VCL" and first["items"][0]["text"] == E1
    kinds = [e["kind"] for e in events]
    assert kinds[:3] == ["results", "call", "reply"]         # the results a request shows come before its call


def test_a_repair_round_carries_the_checker_findings():
    events = []
    llm = P.Observed(Echo(reply="## Fixed"), events.append)
    msgs = [{"role": "system", "content": "w"}, {"role": "user", "content": "draft this"},
            {"role": "assistant", "content": "## Draft"}, {"role": "user", "content": "These numbers appear in no result: 0.98."}]
    llm.chat("repair_1", msgs, Usage(), 10)
    call = next(e for e in events if e["kind"] == "call")
    assert call["type"] == "repair" and call["number"] == 1 and call["findings"].startswith("These numbers")


def test_the_page_is_told_how_a_question_was_read_and_answered():
    from petroharness.agent import direction
    from petroharness.ui import adapter as A
    area = next(iter(direction.areas()))
    plain = P.read_reply_of("read", json.dumps({"topics": [area], "named": ["porosity"]}))
    assert plain == {"topics": [area], "named": ["porosity"]}                      # no depth asked: none said
    direct = P.read_reply_of("read", json.dumps({"topics": [area], "named": [], "depth": "direct"}))
    assert direct["depth"] == "direct"
    look = {"read": {"topics": [area], "depth": "direct"}, "steps": [{"step": 1, "direct": True}]}
    assert A.summary(look, {}, "ok")["route"] == "direct" and A.summary(look, {}, "ok")["read"]["depth"] == "direct"
    back = {**look, "depth": {"read": "direct", "investigated_from_step": 1, "why": "the model asked for it"}}
    assert A.summary(back, {}, "ok")["route"] == "investigation after a look"
    assert A.summary({"read": {"topics": [area]}, "steps": []}, {}, "ok")["route"] == "investigation"
