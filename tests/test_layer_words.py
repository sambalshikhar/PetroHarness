"""The layer_words switch (petroharness.options, well.words): on, the units that are runs of the lithology reading are
lithology layers, L1.., in every text the model reads and every id it writes back; the user's zones and the formation
layout's one zone stay zones; off (benchmark questions), every text is as before. A real well (HW-3, KHARAIB-2, eight
lithology runs) and the vocabulary's own rules."""
from __future__ import annotations

import re
from functools import lru_cache

import numpy as np
import pytest

from petroharness import options
from petroharness.well import words
from petroharness.well.words import LAYERS, ZONES, say

from _wells import CASES, task_cfg


@lru_cache(maxsize=None)
def formation(on: bool):
    from petroharness.agent.state import Session
    from petroharness.config import given_settings
    task, cfg, data = task_cfg(CASES["hw3"], f"layers{int(on)}")
    with given_settings({"data": data, "eval": {}}), options.use(layer_words=on):
        return Session.build(task, cfg)


def _call(on: bool, name: str, args: dict) -> str:
    from petroharness.agent.schemas import call
    with options.use(layer_words=on):
        return call(formation(on).f, name, args).text


# --- the vocabulary -------------------------------------------------------------------------------------------------

def test_say_leaves_zones_alone_and_turns_the_units_into_layers():
    text = 'each zone, the zones pooled, "find": "Z3", Z1-Z4; zoned thickness; Zones: 8'
    assert say(text, ZONES) == text
    assert say(text, LAYERS) == 'each layer, the layers pooled, "find": "L3", L1-L4; layered thickness; Layers: 8'


@pytest.mark.parametrize("kept", ["the flushed zone", "invaded zone", "transition zone", "pay zone", "your zones",
                                  "the user's zones", "a zones file", '"zones": ...', "zone_stats", "zone_classes",
                                  "{{ZONE_TABLE}}", "XZ3", "Z3_A", "as a tool's zones takes it"])
def test_say_keeps_geology_the_users_zones_arguments_and_names(kept):
    assert say(kept, LAYERS) == kept


def test_switch_off_by_default_on_for_the_users_own_well(monkeypatch):
    monkeypatch.delenv(options.ENV, raising=False)
    assert options.get().layer_words is False
    with options.own_well():
        assert options.get().layer_words is True


# --- the view and the texts ----------------------------------------------------------------------------------------

def test_off_every_unit_is_a_zone_and_on_lithology_runs_are_layers():
    off, on = formation(False).f, formation(True).f
    assert [z.zone_id for z in off.view.zones] == [f"Z{k}" for k in range(1, 9)]
    assert [z.zone_id for z in on.view.zones] == [f"L{k}" for k in range(1, 9)]
    assert [(z.top, z.base) for z in off.view.zones] == [(z.top, z.base) for z in on.view.zones]   # the same runs
    assert words.of(on.view) is LAYERS and words.of(off.view) is ZONES
    assert "Lithology layers: 8 (each a run of one lithology reading; not geological zones)" in formation(True).map
    assert "Zones: 8, covering" in formation(False).map and "layer" not in formation(False).map


def test_on_the_texts_say_layers_and_l_ids():
    text = _call(True, "stats", {"curves": ["PHIE"]})
    assert "  L1 SANDSTONE" in text and "layers pooled, PHIE" in text and "outside any layer (49 samples" in text
    assert not re.search(r"\bzones?\b|(?<![A-Za-z0-9_])Z\d+", text)
    off = _call(False, "stats", {"curves": ["PHIE"]})
    assert "  Z1 SANDSTONE" in off and "zones pooled, PHIE" in off and "layer" not in off


def test_on_the_brief_and_step_one_say_layers_off_as_before():
    from petroharness.agent import prompts as PR
    s_on, s_off = formation(True), formation(False)
    on = PR.brief(s_on.library, PR._reach(s_on), PR._words(s_on))
    off = PR.brief(s_off.library, PR._reach(s_off), PR._words(s_off))
    assert off == PR.brief(s_off.library, PR._reach(s_off))                      # zones: the brief as before
    assert '{"get": "E5", "find": "L3"}' in on and '"zones": ...' in on and "zone_contrast" in on
    assert "each layer" in on and "each zone" not in on


# --- the ids the model writes back ----------------------------------------------------------------------------------

def test_on_l_ids_select_units_in_zones_where_get_and_ranges():
    f = formation(True).f
    two = _call(True, "stats", {"curves": ["PHIE"], "zones": ["L2", "L3"]})
    assert "  L2 SANDSTONE" in two and "  L3 SANDSTONE" in two and "  L5 " not in two
    rng = _call(True, "stats", {"curves": ["PHIE"], "zones": "L2-L4"})
    assert all(f"  L{k} " in rng for k in (2, 3, 4)) and "  L5 " not in rng
    where = _call(True, "stats", {"curves": ["PHIE"], "where": "in L2"})
    n = int(np.asarray(f.view.zones[1].indices).size)
    assert f"n {n} of" in where
    from petroharness.agent.ledger import _terms, zones_in
    assert _terms("L3, LOW_SW", "L") == ({"L3"}, ["LOW_SW"]) and zones_in("L1-L3 and L7", "L") == {"L1", "L2", "L3", "L7"}
    assert _terms("Z3", "Z") == ({"Z3"}, [])


def test_off_l_ids_are_not_units():
    from petroharness.agent.engine import ToolError
    with pytest.raises(ToolError):
        _call(False, "stats", {"curves": ["PHIE"], "zones": ["L2"]})


def test_writer_reads_unit_ids_of_the_formation():
    from petroharness.agent.writer import claim_names
    assert claim_names("L2-L4 hold pay; LOW_SW in L7", "L") == (["L2", "L3", "L4", "L7"], ["LOW_SW"])
    assert claim_names("Z2 holds pay", "Z") == (["Z2"], [])


# --- what people read: the page and `petroharness ask` ----------------------------------------------------------------

def test_the_page_and_ask_name_the_lithology_runs_in_the_units_words():
    """The page's zone rule says what the runs of the lithology reading are called (lithology_words, only when
    layers); `ask` keeps the words in its record and its summary lines read them; before a well is read, the page
    and the --zones help take the user's well's setting."""
    from petroharness import ask
    from petroharness.ui import wellplot
    on, off = wellplot.made(formation(True).f.view)["zone_rule"], wellplot.made(formation(False).f.view)["zone_rule"]
    assert on["words"] == "layer" and on["lithology_words"] == "layer"
    assert "words" not in off and "lithology_words" not in off                  # off: the payload as before
    litho = {"source": "mineral solver", "curve": "LITHO", "domain": "clastic", "method": "multi_mineral_solver"}
    assert ask._lithology_text(litho, ask._words({"lithology_words": "layer"}, "lithology_words")).startswith(
        "no lithology log: lithology layers from Petrophys's mineral solver")
    assert ask._lithology_text(litho).startswith("no lithology log: lithology zones from Petrophys's mineral solver")
    bands = {"source": "shale-volume bands", "bands": [0.3, 0.6]}
    assert ask._lithology_text(bands, LAYERS).startswith("no lithology log: layers from shale-volume bands")
    assert ask._words({"unit_words": "layer"}, "unit_words") is LAYERS and ask._words({}, "unit_words") is ZONES
    for on_, said in ((True, "lithology layers"), (False, "lithology zones")):
        with options.use(layer_words=on_):
            assert ask._own_lithology() == said
