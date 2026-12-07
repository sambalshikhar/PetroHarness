"""How the loop ends an investigation (agent.ending: at the first step after step 1 that opens nothing new, or at the
model's done), where it goes next (settle, the writer), a repair round as the new text of each place its findings stand
(agent.repairs), and the card's thinking per kind of call (call_template_kwargs).

    .venv/bin/python -m pytest tests/agent/test_investigation_end_and_repair.py -q   (PETROHARNESS_DATA selects the dataset)
"""
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src"), str(ROOT), str(Path(__file__).resolve().parent)]
from petroharness.llm import LLM, Usage, call_kind  # noqa: E402
from petroharness.agent import graph  # noqa: E402
from petroharness.agent import repairs  # noqa: E402
from petroharness.agent.graph import investigate, write_answer  # noqa: E402
from _support.model import in_turn  # noqa: E402
from _support.sessions import pay_session as _session  # noqa: E402

FIRST = {"points": ["Where is net pay?"], "intent": "locate", "focus": "where",
         "edits": [{"op": "add", "point": 1, "text": "Pay likely in the upper zones", "grade": "hypothesis"}],
         "next": [{"runs": "NET_PAY"}], "done": False}
GET_ONLY = {"edits": [], "next": [{"get": "E1"}], "done": False}          # E1 is the first look: nothing new
NEW_LOOKUP = {"edits": [], "next": [{"stats": {"curves": ["SW"], "where": "NET_PAY"}}], "done": False}
STOP_TEXT = "ends the investigation"


# --- how an investigation ends -------------------------------------------------------------------------------------

@pytest.mark.data
def test_a_step_that_opens_nothing_new_ends_the_investigation_and_the_model_is_told():
    s, trace = _session(), {}
    llm = in_turn([FIRST, NEW_LOOKUP, GET_ONLY, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert [st["step"] for st in trace["steps"]] == [1, 2, 3] and trace["steps"][-1]["stopped"] == "nothing_new"
    assert STOP_TEXT in llm.prompt("step_2") and STOP_TEXT in llm.prompt("step_3")
    assert llm.stages() == ["step_1", "step_2", "step_3"]


@pytest.mark.data
def test_step_1_s_lookups_open_nothing_new_and_it_goes_on():
    """Step 1 writes hypotheses; its lookups are its first: a step 1 whose lookups were all open already goes on."""
    s, trace = _session(), {}
    first = {**FIRST, "next": [{"get": "E1"}]}
    llm = in_turn([first, NEW_LOOKUP, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert [st["step"] for st in trace["steps"]] == [1, 2, 3]


@pytest.mark.data
@pytest.mark.parametrize("first", [{**FIRST, "next": []}, {**FIRST, "next": [], "done": True}])
def test_step_1_without_lookups_or_with_done_goes_on(first):
    """Step 1 writes hypotheses: no lookups there, or a done, does not end the investigation (and no refusal is said)."""
    s, trace = _session(), {}
    llm = in_turn([first, NEW_LOOKUP, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert [st["step"] for st in trace["steps"]] == [1, 2, 3] and "NOT DONE" not in llm.prompt("step_2")


@pytest.mark.data
def test_step_1_s_lookups_run_beside_a_done():
    s, trace = _session(), {}
    llm = in_turn([{**FIRST, "done": True}, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert trace["steps"][0]["actions"] and any(e.tool == "runs" for e in s.ledger.items) and len(trace["steps"]) == 2


@pytest.mark.data
def test_a_repeated_lookup_opens_nothing_new():
    s, trace = _session(), {}
    llm = in_turn([FIRST, {"edits": [], "next": [{"runs": "NET_PAY"}], "done": False}])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert len(trace["steps"]) == 2 and trace["steps"][-1]["stopped"] == "nothing_new"


@pytest.mark.data
def test_a_lookup_that_fails_goes_on_so_the_next_step_reads_why():
    s, trace = _session(), {}
    bad = {"edits": [], "next": [{"stats": {"curves": ["NOSUCH"]}}], "done": False}
    llm = in_turn([FIRST, bad, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert len(trace["steps"]) == 3 and "not run" in llm.prompt("step_3")


@pytest.mark.data
def test_lookups_that_cannot_be_read_go_on_so_the_next_step_reads_why():
    s, trace = _session(), {}
    unreadable = {"edits": [], "next": [{"jump": "Z3"}], "done": False}
    llm = in_turn([FIRST, unreadable, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert len(trace["steps"]) == 3 and "NOT DONE" not in llm.prompt("step_3")


@pytest.mark.data
def test_a_done_with_open_points_after_step_1_ends_the_investigation():
    """No unsettled point or flagged claim holds it open: settle reads every result next."""
    done = {"edits": [], "next": [], "done": True}
    s, trace = _session(), {}
    llm = in_turn([FIRST, done, done])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert len(trace["steps"]) == 2 and trace["done_issues"]
    assert all("NOT DONE" not in c["messages"][-1]["content"] for c in llm.sent)


@pytest.mark.data
def test_a_guide_read_the_first_time_is_new():
    s, trace = _session(), {}
    if s.library is None:
        pytest.skip("no skill library plugged")
    llm = in_turn([FIRST, {"edits": [], "next": [{"guide": "net_reservoir_pay"}], "done": False}, GET_ONLY])
    investigate(llm, s, Usage(), 4000, trace, max_steps=6)
    assert len(trace["steps"]) == 3


@pytest.mark.data
def test_the_last_step_still_ends_at_the_limit():
    s, trace = _session(), {}
    more = [{"edits": [], "next": [{"stats": {"curves": [c]}}], "done": False} for c in ("SW", "PHIE", "VCL", "GR")]
    llm = in_turn([FIRST] + more)
    investigate(llm, s, Usage(), 4000, trace, max_steps=3)
    assert len(trace["steps"]) == 3 and "This is the last step" in llm.prompt("step_3")
    assert STOP_TEXT not in llm.prompt("step_3")


# --- where it goes next --------------------------------------------------------------------------------------------

def _runtime(depth="investigate", items=True, claims=True):
    s = SimpleNamespace(claims=object() if claims else None, depth=depth, ledger=SimpleNamespace(items=[1] if items else []))
    return SimpleNamespace(context=SimpleNamespace(session=s))


def test_an_investigation_goes_to_settle_then_the_writer():
    assert graph.after_close({}, _runtime()) == "settle"
    assert graph.after_close({}, _runtime(depth="direct")) == "write_brief"
    assert graph.after_close({}, _runtime(items=False)) == "write"
    assert graph.after_close({}, _runtime(claims=False)) == "no_answer"


# --- a repair round as patches ---------------------------------------------------------------------------------------

DRAFT = "## Answer\nNet pay is 987.654 m thick [E1].\n\n## Conclusions\nPay holds 987.654 m."


@pytest.mark.data
def test_a_repair_with_no_place_to_quote_asks_for_old_and_new_text(real, monkeypatch):
    """A contradiction only: no place is quoted, so the request gives the old and new form, not a P1 that is not
    there."""
    monkeypatch.setattr(graph, "_check", lambda draft, r: ([], [], ["WHAT: the answer cites PHIE_CC."], [], [])
                        if "PHIE_CC" in draft else ([], [], [], [], []))
    draft = "## Answer\nPorosity from PHIE_CC is 0.21 [E1]."
    patch = {"edits": [{"old": "from PHIE_CC is", "new": "from PHIE is"}]}
    llm = in_turn([draft, patch], then="")
    trace = {}
    text, status = write_answer(llm, real, _cfg(), Usage(), trace, variant="open")
    ask = llm.sent[1]["messages"][-1]["content"]
    assert '"old"' in ask and '"passage"' not in ask and "P1:" not in ask
    assert "PHIE_CC" not in text and trace["patches"] == [{"round": 1, "passages": 0, "edits": 1, "placed": 1, "missed": [],
                                                          "kept": []}]


@pytest.fixture(scope="module")
def real():
    from test_b7_writer import _real_claims, _session as writer_session
    s = writer_session(["Where is net pay?", "How thick is it?"], [])
    for c in _real_claims(s):
        s.claims.claims[c.id] = c
    s.claims._n = 4
    return s


def _cfg():
    return SimpleNamespace(model=SimpleNamespace(max_tokens_writer=4000))


class _Light:
    """A scripted model that notes the light setting of each call (LLM.set_light)."""
    def __init__(self, inner):
        self.inner, self.light, self.lights = inner, False, []

    def set_light(self, on):
        self.light = on

    def chat(self, stage, *a, **kw):
        self.lights.append((stage, self.light))
        return self.inner.chat(stage, *a, **kw)

    def replays_reasoning(self):
        return True


@pytest.mark.data
def test_a_repair_places_the_passages_at_light_thinking(real):
    patch = {"edits": [{"passage": "P1", "new": "Net pay is set in the listed zones [E1]."},
                       {"old": "Pay holds 987.654 m.", "new": "Pay holds the listed zones."}]}
    llm = _Light(in_turn([DRAFT, patch], then=""))
    trace = {}
    text, status = write_answer(llm, real, _cfg(), Usage(), trace, variant="open")
    sent = llm.inner.sent
    assert [c["stage"] for c in sent] == ["writer", "repair_1"] and sent[1]["schema"] == repairs.SCHEMA
    ask = sent[1]["messages"][-1]["content"]
    assert "P1: Net pay is 987.654 m thick [E1].\nP2: Pay holds 987.654 m." in ask and '"passage"' in ask
    assert '987.654 (in "' not in ask                                  # the places are quoted once, in the list
    assert llm.lights == [("writer", False), ("repair_1", True)] and llm.light is False
    assert status == "ok" and "987.654" not in text
    assert trace["patches"] == [{"round": 1, "passages": 2, "edits": 2, "placed": 2, "missed": [], "kept": []}]


@pytest.mark.data
def test_a_patch_that_keeps_a_flagged_number_goes_on_as_the_whole_answer_from_the_patched_draft(real):
    """A patch's new text can write the flagged number again. The checker reads the patched draft; what it finds again
    sends the round on to the whole answer, at normal thinking, from the patched draft."""
    patch = {"edits": [{"passage": "P1", "new": "P1: Net pay is 987.654 m thick in the listed zones [E1]."},
                       {"passage": "P2", "new": "Pay holds the listed zones."}]}
    whole = "## Answer\nNet pay is set in the listed zones [E1].\n\n## Conclusions\nPay holds the listed zones."
    llm = _Light(in_turn([DRAFT, patch, whole], then=""))
    trace = {}
    text, status = write_answer(llm, real, _cfg(), Usage(), trace, variant="open")
    sent = llm.inner.sent
    assert [c["stage"] for c in sent] == ["writer", "repair_1", "repair_1_whole"] and sent[2]["schema"] is None
    assert llm.lights == [("writer", False), ("repair_1", True), ("repair_1_whole", False)]
    turn, ask = sent[2]["messages"][-2]["content"], sent[2]["messages"][-1]["content"]
    assert "in the listed zones [E1]." in turn and "P1:" not in turn and "Pay holds the listed zones." in turn
    assert "987.654" in ask and "Reply with the whole corrected answer only" in ask
    assert trace["patches"] == [{"round": 1, "passages": 2, "edits": 2, "placed": 2, "missed": [], "kept": ["987.654"]}]
    assert status == "ok" and "987.654" not in text


@pytest.mark.data
def test_a_repair_with_nothing_placed_asks_for_the_whole_answer(real):
    whole = "## Answer\nNet pay is set in the listed zones [E1].\n\n## Conclusions\nPay holds the listed zones."
    llm = in_turn([DRAFT, {"edits": [{"old": "nowhere", "new": "x"}]}, whole], then="")
    trace = {}
    text, status = write_answer(llm, real, _cfg(), Usage(), trace, variant="open")
    assert llm.stages() == ["writer", "repair_1", "repair_1_whole"] and status == "ok"
    assert trace["patches"][0]["placed"] == 0 and trace["patches"][0]["missed"] == ["nowhere"]
    assert "Reply with the whole corrected answer only" in llm.sent[2]["messages"][-1]["content"]


# --- the card's thinking per kind of call ---------------------------------------------------------------------------

@pytest.mark.parametrize("stage,kind", [
    ("read", "read"), ("read_retry", "read"), ("read_scope", "read"), ("step_1", "step"), ("step_12_retry", "step"),
    ("step_1_points", "step"), ("step_3_fix", "fix"), ("settle_fix", "fix"), ("settle", "settle"), ("writer", "writer"),
    ("writer_again", "writer"), ("repair_2", "repair"), ("repair_1_whole", "repair"), ("figures_retry", "figures"),
    ("other", "other")])
def test_call_kind(stage, kind):
    assert call_kind(stage) == kind


@pytest.mark.usefixtures("plain_settings")                 # a model client: no well, no data settings file
def test_the_card_s_thinking_per_kind_of_call():
    from petroharness.config import HarnessConfig
    cfg = HarnessConfig()
    cfg.model.chat_template_kwargs = {"reasoning_effort": "high"}
    cfg.model.retry_template_kwargs = {"reasoning_effort": "low"}
    cfg.model.light_template_kwargs = {"reasoning_effort": "low"}
    cfg.model.call_template_kwargs = {"read": {"reasoning_effort": "low"}, "writer": {"reasoning_effort": "medium"}}
    llm = LLM(cfg)
    assert llm.template_kwargs(stage="read") == {"reasoning_effort": "low"}
    assert llm.template_kwargs(stage="writer_again") == {"reasoning_effort": "medium"}
    assert llm.template_kwargs(stage="step_3") == {"reasoning_effort": "high"}          # a kind it does not name
    assert llm.template_kwargs(retry=True, stage="writer") == {"reasoning_effort": "low"}   # the retry's own
    llm.set_light(True)
    assert llm.template_kwargs(stage="writer") == {"reasoning_effort": "medium"}          # the table before light
    assert llm.template_kwargs(stage="figures") == {"reasoning_effort": "low"}
    cfg.model.call_template_kwargs = None
    llm.set_light(False)
    assert llm.template_kwargs(stage="read") == {"reasoning_effort": "high"}            # no table: as before


@pytest.mark.parametrize("card", ["k2_horizon_7b.yaml", "welllogllm_7b.yaml"])
def test_the_7b_cards_write_and_settle_at_medium(card):
    """Reading the question stays at the card's high effort: at low it misread scopes and what lies outside the
    well's logs (the live question suite)."""
    import yaml
    m = yaml.safe_load((ROOT / "src" / "petroharness" / "resources" / "models" / card).read_text())["model"]
    assert m["chat_template_kwargs"] == {"reasoning_effort": "high"}                     # reading, the steps
    assert m["call_template_kwargs"] == {"writer": {"reasoning_effort": "medium"}, "settle": {"reasoning_effort": "medium"}}
    assert m["light_template_kwargs"] == {"reasoning_effort": "low"}                     # a repair's patches


# --- the prompt each call shares with the one before ------------------------------------------------------------------

def test_each_call_records_its_prompt_and_the_prefix_the_previous_call_shares():
    import json as _json
    from types import SimpleNamespace as NS
    model = NS(model="m", max_tokens_param="max_tokens", send_temperature=False, send_template_kwargs=False, top_p=None,
               temperature=0.0, structured_output="none", chat_template_kwargs=None, retry_template_kwargs=None,
               light_template_kwargs=None, call_template_kwargs=None, reasoning_end=None, enable_thinking=False,
               reasoning=False)
    llm = LLM.__new__(LLM)
    llm.cfg = NS(model=model)
    llm._create = lambda kwargs: (NS(choices=[NS(message=NS(content="ok", reasoning=None, reasoning_content=None),
                                                 finish_reason="stop")], usage=None), None)
    usage = Usage()
    first = [{"role": "system", "content": "the brief"}, {"role": "user", "content": "QUESTION: q\nNEW: a"}]
    second = [{"role": "system", "content": "the brief"}, {"role": "user", "content": "QUESTION: q\nNEW: b"}]
    llm.chat("step_1", first, usage, 10)
    llm.chat("step_2", second, usage, 10)
    a, b = usage.log
    assert a["prompt_chars"] == len(_json.dumps(first, ensure_ascii=False)) and a["prefix_chars"] == 0
    assert b["prefix_chars"] == _json.dumps(second, ensure_ascii=False).index("b\"}]")
