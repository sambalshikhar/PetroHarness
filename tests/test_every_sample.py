"""The every_sample switch (petroharness.options): on, the samples outside the zones are classified by each analyzer's
run over the whole interval and reported as class shares and depth runs "between zones"; off (benchmark questions),
nothing changes. On for a question on the user's own well (options.own_well), off otherwise. A real well (HW-3,
KHARAIB-2: 49 samples outside its eight zones)."""
from __future__ import annotations

from functools import lru_cache

import numpy as np

from petroharness import options
from petroharness.record.analyzers import between_rows, sample_labels
from petroharness.well.words import ZONES

BETWEEN = ZONES.between      # the zones' words: these tests build the view with layer_words off

from _wells import CASES, task_cfg

KEY = "hydrocarbon.petrophysical_hydrocarbon_indicators"


@lru_cache(maxsize=None)
def formation(on: bool):
    """HW-3's session formation built with the switch off or on (as agent.state.Session.build)."""
    from petroharness.agent.state import Session
    from petroharness.config import given_settings
    task, cfg, data = task_cfg(CASES["hw3"], f"every{int(on)}")
    with given_settings({"data": data, "eval": {}}), options.use(every_sample=on):
        return Session.build(task, cfg).f


def _with(on: bool, fn):
    with options.use(every_sample=on):
        return fn()


# --- the switch ------------------------------------------------------------------------------------------------------

def test_off_by_default_on_for_the_users_own_well_and_the_setting_overrides(monkeypatch):
    monkeypatch.delenv(options.ENV, raising=False)
    assert options.get().every_sample is False
    with options.own_well():
        assert options.get().every_sample is True
        monkeypatch.setenv(options.ENV, "every_sample=false")
        assert options.get().every_sample is False                   # PETROHARNESS_SET wins in either mode
    monkeypatch.setenv(options.ENV, "every_sample=true")
    assert options.get().every_sample is True
    assert options.defaults(own=False) == options.Options()          # benchmark questions: every switch off


# --- off: the zones' samples only -------------------------------------------------------------------------------------

def test_off_no_run_between_zones_and_no_label_outside_them():
    f = formation(False)
    rows = between_rows(f.view)
    assert rows.size == 49
    assert not any(r.zone == BETWEEN for sec in f.store.sections.values() for rs in sec.classes.values() for r in rs)
    labs = _with(False, lambda: sample_labels(f.view, "hydrocarbon", "petrophysical_hydrocarbon_indicators"))
    assert all(x is None for x in labs[rows])
    from petroharness.agent.schemas import call
    text = _with(False, lambda: call(f, "section", {"key": KEY}).text)
    assert BETWEEN not in text and "no class (the analyzers classify the zones' samples)" in text


# --- on: every sample ----------------------------------------------------------------------------------------------

def test_on_every_sample_has_a_label_and_the_zones_keep_theirs():
    off, on = formation(False), formation(True)
    rows = between_rows(on.view)
    a = _with(False, lambda: sample_labels(off.view, "hydrocarbon", "petrophysical_hydrocarbon_indicators"))
    b = _with(True, lambda: sample_labels(on.view, "hydrocarbon", "petrophysical_hydrocarbon_indicators"))
    assert all(x is not None for x in b)                             # every sample classified
    inside = np.setdiff1d(np.arange(b.size), rows)
    assert list(a[inside]) == list(b[inside])                        # the zones' own runs, unchanged


def test_on_runs_between_zones_hold_only_samples_outside_them_and_count_each_once():
    f = formation(True)
    d, rows = f.view.depth, between_rows(f.view)
    out = np.zeros(d.size, dtype=bool)
    out[rows] = True
    sec = f.store.sections[KEY]
    seen = np.zeros(d.size, dtype=int)
    for runs in sec.classes.values():
        for r in runs:
            if r.zone != BETWEEN:
                continue
            held = (d >= r.top) & (d <= r.base)
            assert out[held].all(), f"run {r.top}-{r.base} crosses a zone"      # never joined across a zone
            seen += held
    assert (seen[rows] == 1).all() and (seen[~out] == 0).all()


def test_on_the_section_counts_the_samples_between_zones_apart_and_lists_their_runs():
    from petroharness.agent.schemas import call
    f = formation(True)
    text = _with(True, lambda: call(f, "section", {"key": KEY}).text)
    assert "the 49 samples outside the zones are classified too" in text
    assert "POTENTIAL_PAY in all:" in text and "between zones: 45 of the 49 samples outside the zones (91.8%)" in text
    pay = next(ln for ln in text.splitlines() if ln.startswith("  POTENTIAL_PAY: "))
    assert pay.index("Z8") < pay.index("between zones 7805.5-7806.5")   # the zones first, then the runs between
    assert "7846.5, 7866.5-7867.5" in pay                             # two gaps either side of a zone: two runs
    whole = next(ln for ln in text.splitlines() if "samples outside any zone (" in ln)
    assert "POTENTIAL_PAY 91.8%; where: POTENTIAL_PAY" in whole


def test_on_a_class_condition_takes_its_samples_between_zones_too():
    from petroharness.agent.engine.conditions import _class_mask
    f = formation(True)
    runs = f.store.sections[KEY].classes["POTENTIAL_PAY"]
    m = _class_mask(f, runs)
    rows = between_rows(f.view)
    assert int(m[rows].sum()) == 45
    assert int(_class_mask(f, [r for r in runs if r.zone != BETWEEN])[rows].sum()) == 0


def test_a_get_by_zone_reads_a_class_line_with_runs_between_zones():
    from petroharness.agent.ledger import _class_runs
    line = "  POTENTIAL_PAY: criterion x; 3 runs, top to base; runs: Z1 (SAND) 10-12; Z2 (SAND) 20-22; between zones 13-14, 18"
    at = {10: "Z1", 20: "Z2"}
    got = _class_runs(line, {"Z2"}, lambda d: at.get(int(d), "between zones"))
    assert got.endswith("runs: Z2 (SAND) 20-22")                     # the runs between zones are read, not "not listed"
