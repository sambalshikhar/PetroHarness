"""What the formation's units are called (petroharness.well.words): the runs of the lithology reading are lithology
layers, L1.., on every question, in every text the model reads and every id it writes back; the user's zones and the
formation layout's one zone stay zones, Z1... Real wells (HW-3, KHARAIB-2, eight lithology runs; the Brent Group as
one zone) and the vocabulary's own rules."""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import pytest

from petroharness import options
from petroharness.well import words
from petroharness.well.words import LAYERS, ZONES, say

from _support.model import ScriptedModel
from _wells import CASES, task_cfg


@lru_cache(maxsize=None)
def session(case: str = "hw3", own: bool = False):
    """A question's session as Session.build makes it: a benchmark question's, or (own) one on the user's own well."""
    from petroharness.agent.state import Session
    from petroharness.config import given_settings
    task, cfg, data = task_cfg(CASES[case], f"words-{case}-{int(own)}")
    with given_settings({"data": data, "eval": {}}), (options.own_well() if own else options.use()):
        return Session.build(task, cfg)


def _call(name: str, args: dict, case: str = "hw3") -> str:
    from petroharness.agent.schemas import call
    return call(session(case).f, name, args).text


# --- the vocabulary -------------------------------------------------------------------------------------------------

def test_say_leaves_zones_alone_and_turns_the_units_into_layers():
    text = 'each zone, the zones pooled, "find": "Z3", Z1-Z4; zoned thickness; Zones: 8; THE ZONE TABLE'
    assert say(text, ZONES) == text
    assert say(text, LAYERS) == ('each layer, the layers pooled, "find": "L3", L1-L4; layered thickness; Layers: 8; '
                                 'THE LAYER TABLE')


@pytest.mark.parametrize("kept", ["the flushed zone", "invaded zone", "Flushed-zone saturation", "transition zone",
                                  "Transition zones", "flow zone", "contact zone", "pay zone", "water zone",
                                  "hydrocarbon-bearing zones", "your zones", "the user's zones", "a zones file",
                                  '"zones": ...', "zone_stats", "zone_classes", "{{ZONE_TABLE}}", "XZ3", "Z3_A",
                                  "as a tool's zones takes it"])
def test_say_keeps_geology_the_users_zones_arguments_and_names(kept):
    assert say(kept, LAYERS) == kept


# --- the view: which units are layers ----------------------------------------------------------------------------------

def test_lithology_runs_are_layers_on_a_benchmark_question_and_on_the_users_own_well():
    bench, own = session(), session(own=True)
    for s, n in ((bench, 8), (own, 16)):
        assert [z.zone_id for z in s.f.view.zones] == [f"L{k}" for k in range(1, n + 1)] and words.of(s.f.view) is LAYERS
    assert "Lithology layers: 8 (each a run of one lithology reading; not geological zones)" in bench.map
    # on one's own well the thin beds between them are layers too (the interbedded switch)
    assert ("Lithology layers: 16 (8 runs of one lithology reading thicker than 6.56 ft, and 8 of the thinner beds between "
            "those runs, INTERBEDDED where they hold more than one lithology") in own.map
    runs = [(z.top, z.base) for z in own.f.view.zones if not z.beds]
    assert [(z.top, z.base) for z in bench.f.view.zones] == runs


def test_the_formation_as_one_zone_stays_a_zone():
    s = session("brent_formation")
    assert [z.zone_id for z in s.f.view.zones] == ["Z1"] and words.of(s.f.view) is ZONES
    text = _call("stats", {"curves": ["PHIE"]}, "brent_formation")
    assert "  Z1 " in text and not re.search(r"\blayers?\b|(?<![A-Za-z0-9_])L\d+", text)


# --- the texts ----------------------------------------------------------------------------------------------------------

def _zones_left(text: str) -> list:
    """The lines of a prompt that still call the units zones: a "zone" or a Z id that say() would turn into the layers'
    words. The zones argument in a call's title and "not geological zones" are meant as written."""
    meant = re.compile(r"not geological zones|its call names other zones|[(;,] ?zones (?=[L\[\"])|measured logs not in the input: .*")
    return [ln[:160] for ln in text.splitlines() if say(meant.sub("", ln), LAYERS) != meant.sub("", ln)]


def test_a_result_says_layers_and_l_ids():
    text = _call("stats", {"curves": ["PHIE"]})
    assert "  L1 SANDSTONE" in text and "layers pooled, PHIE" in text and "outside any layer (49 samples" in text
    assert not _zones_left(text)


def test_no_prompt_of_a_question_on_layers_calls_them_zones(monkeypatch):
    """Every message of a whole run (READ, the steps with a guide opened, settle, the writer):
    nothing in it calls a layer a zone or gives a Z id."""
    from petroharness.agent import graph
    from petroharness.agent.state import Session
    from petroharness.config import given_settings
    s = session()
    llm = ScriptedModel({"read*": {"topics": ["porosity", "permeability_rock_quality"], "named": ["porosity"]},
                         "step_*": [{"points": ["Which layer is most porous?"], "intent": "rank", "focus": "porosity",
                                     "edits": [{"op": "add", "point": 1, "text": "The top is tight", "grade": "hypothesis"}],
                                     "next": [{"stats": {"curves": ["PHIE"]}}, {"guide": "porosity"}], "done": False}],
                         "settle*": {"edits": [], "done": True}}, default="## Answer\nL2 is the most porous layer.\n")
    monkeypatch.setattr(Session, "build", classmethod(lambda cls, task, cfg: s))
    with given_settings({"data": task_cfg(CASES["hw3"], "words-hw3-0")[2], "eval": {}}):
        out = graph.answer(s.task, "k2-horizon-7b", 1, 4, "open", "profile", llm_factory=lambda cfg: llm)
    assert not out["trace"].get("error"), out["trace"].get("traceback")
    assert {"read", "step_1", "writer"} <= {c["stage"] for c in llm.sent}
    left = [(c["stage"], x) for c in llm.sent for m in c["messages"] if m["role"] != "assistant" for x in _zones_left(m["content"])]
    assert not left, (len(left), left[:8])


def test_the_brief_says_layers_and_keeps_the_zones_argument():
    from petroharness.agent import prompts as PR
    s = session()
    on = PR.brief(s.library, PR._reach(s), PR._words(s))
    assert on == say(PR.brief(s.library, PR._reach(s)), LAYERS)
    assert '{"get": "E5", "find": "L3"}' in on and '"zones": ...' in on and "zone_contrast" in on
    assert "each layer" in on and "each zone" not in on


# --- the ids the model writes back ----------------------------------------------------------------------------------

def test_l_ids_select_units_in_zones_where_get_and_ranges():
    f = session().f
    two = _call("stats", {"curves": ["PHIE"], "zones": ["L2", "L3"]})
    assert "  L2 SANDSTONE" in two and "  L3 SANDSTONE" in two and "  L5 " not in two
    rng = _call("stats", {"curves": ["PHIE"], "zones": "L2-L4"})
    assert all(f"  L{k} " in rng for k in (2, 3, 4)) and "  L5 " not in rng
    where = _call("stats", {"curves": ["PHIE"], "where": "in L2"})
    assert f"n {int(np.asarray(f.view.zones[1].indices).size)} of" in where
    from petroharness.agent.ledger import _terms, zones_in
    assert _terms("L3, LOW_SW", "L") == ({"L3"}, ["LOW_SW"]) and zones_in("L1-L3 and L7", "L") == {"L1", "L2", "L3", "L7"}
    assert _terms("Z3", "Z") == ({"Z3"}, [])


def test_an_l_id_is_no_unit_where_the_formation_is_one_zone():
    from petroharness.agent.engine import ToolError
    with pytest.raises(ToolError):
        _call("stats", {"curves": ["PHIE"], "zones": ["L2"]}, "brent_formation")


def test_writer_reads_unit_ids_of_the_formation():
    from petroharness.agent.writer import claim_names
    assert claim_names("L2-L4 hold pay; LOW_SW in L7", "L") == (["L2", "L3", "L4", "L7"], ["LOW_SW"])
    assert claim_names("Z2 holds pay", "Z") == (["Z2"], [])


# --- what people read: the page and `petroharness ask` ----------------------------------------------------------------

def test_the_page_and_ask_name_the_lithology_runs_in_the_units_words():
    """The page's zone rule says what the runs of the lithology reading are called; `ask` keeps the words in its record
    and its summary lines read them; a record written before the layers had their name reads as zones."""
    from petroharness import ask
    from petroharness.ui import wellplot
    rule = wellplot.made(session().f.view)["zone_rule"]
    assert rule["words"] == "layer" and rule["lithology_words"] == "layer"
    litho = {"source": "mineral solver", "curve": "LITHO", "domain": "clastic", "method": "multi_mineral_solver"}
    assert ask._lithology_text(litho, ask._words({"lithology_words": "layer"}, "lithology_words")).startswith(
        "no lithology log: lithology layers from Petrophys's mineral solver")
    assert ask._lithology_text(litho).startswith("no lithology log: lithology zones from Petrophys's mineral solver")
    bands = {"source": "shale-volume bands", "bands": [0.3, 0.6]}
    assert ask._lithology_text(bands, LAYERS).startswith("no lithology log: layers from shale-volume bands")
    assert ask._words({"unit_words": "layer"}, "unit_words") is LAYERS and ask._words({}, "unit_words") is ZONES
