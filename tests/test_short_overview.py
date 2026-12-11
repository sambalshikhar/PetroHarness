"""The short_overview switch (petroharness.options): past map.MANY lithology layers the map, the first look, a lookup's rows
and the answer's table say what the layers are together and name those that matter. On for a question on the user's own
well, off for a benchmark question. A synthetic well of 90 sand and shale layers; the user's own zones are always listed."""
from __future__ import annotations

import re
from types import SimpleNamespace

import numpy as np
import pytest

from petroharness import options
from petroharness.agent import schemas
from petroharness.agent.map import MANY, render, too_many

from _support.model import DONE, ScriptedModel
from _synthetic import plausible_logs, write_las
from _wells import CASES, Case, formation_of, task_cfg

THICK = [5, 6, 8, 7, 12]                       # samples of 0.5 m: each layer thicker than the 2 m minimum
LAYERS_HERE = 90


@pytest.fixture(scope="module")
def case(tmp_path_factory):
    codes, sizes = [7 if k % 2 else 3 for k in range(LAYERS_HERE)], [THICK[k % 5] for k in range(LAYERS_HERE)]
    lith = np.repeat(np.array(codes, dtype=float), sizes)
    depth = 1000.0 + 0.5 * np.arange(lith.size)
    logs = plausible_logs(depth, lith == 3)
    logs["LITHOLOGY"] = ("", lith)
    las = write_las(tmp_path_factory.mktemp("many") / "many.las", depth, logs, well="SYNTH-M")
    return Case(str(las))


@pytest.fixture(scope="module")
def many(case):
    with options.own_well():
        f = formation_of(case)
    assert len(f.view.zones) == LAYERS_HERE > MANY
    return f


def call(f, tool, **args) -> str:
    with options.own_well():
        return schemas.call(f, tool, args).text


# --- when ------------------------------------------------------------------------------------------------------------------

def test_for_more_lithology_layers_than_a_list_serves_and_only_under_the_switch(many):
    assert not too_many(many.view)                                             # a benchmark question
    with options.own_well():
        assert too_many(many.view) and too_many(many.inv)
        assert not too_many(many.view, many.view.zones[:MANY]) and too_many(many.view, many.view.zones[:MANY + 1])
        assert not too_many(formation_of(CASES["brent"]).view)
        own = SimpleNamespace(zones=many.view.zones, unit_words="zone")        # the user's own zones: always listed
        assert not too_many(own)


# --- the map --------------------------------------------------------------------------------------------------------------

def test_the_map_gives_each_lithologys_layers_together(many):
    listed = render(many.inv)
    with options.own_well():
        short = render(many.inv)
    rows = lambda text: re.findall(r"^  L\d+ .*$", text, re.M)
    assert len(rows(listed)) == LAYERS_HERE and not rows(short) and len(short) < len(listed) - 2000
    assert f"Lithology layers: {LAYERS_HERE} " in short
    for rock in {z.lithology for z in many.view.zones}:
        mine = [z.thickness for z in many.view.zones if z.lithology == rock]
        n, total, share, lo, hi = re.search(rf"^    {rock}: (\d+) layers, ([\d.]+) m \((\d+)% of the interval\), ([\d.]+)-([\d.]+) m$",
                                            short, re.M).groups()
        assert (int(n), float(total), float(lo), float(hi)) == (len(mine), round(sum(mine), 2), round(min(mine), 2), round(max(mine), 2))
        assert int(share) == round(100 * sum(mine) / many.inv.gross)
    big = max(many.view.zones, key=lambda z: z.thickness)
    assert f"The thickest, {big.zone_id} {big.lithology} " in short
    assert listed.split("Raw input")[1] == short.split("Raw input")[1]           # the rest of the map as it was


# --- the lookups --------------------------------------------------------------------------------------------------------------

def test_rows_that_do_not_fit_give_way_to_the_layers_together_and_are_there_to_fetch(many):
    from petroharness.agent.ledger import Ledger
    curves = ["PHIE", "SW", "VCL", "PERM", "NET_PAY", "NET_RES", "GR", "RHOB"]
    with options.own_well():
        ledger = Ledger(many)
        item, _ = ledger.open("stats", {"curves": curves})
        text = item.text
        assert text.count("\n  L") == 0 and f"{LAYERS_HERE} layers do not fit one result" in text
        assert all(f"layers pooled, {c}: " in text for c in curves)
        assert re.search(r"^  L37 \S+ .*, PHIE: n ", ledger.get(item.id, "L37"), re.M)     # every row is in the result
    assert text.count("\n  L") == 0 and "\n  L1" in schemas.call(many, "stats", {"curves": curves}).text
    named = call(many, "stats", curves=["PHIE"], zones=["L3", "L5"])
    assert "L3 " in named and "L5 " in named and "do not fit" not in named


def test_the_layers_that_hold_the_most_and_those_it_fills_the_most(many):
    text = call(many, "runs", condition="NET_RES", limit=2)
    on = np.asarray(many.view.values("NET_RES"), dtype=float) > 0.5
    held = {z.zone_id: (z.thickness * on[np.asarray(z.indices)].mean(), on[np.asarray(z.indices)].mean()) for z in many.view.zones}
    held = {k: v for k, v in held.items() if v[0]}
    line = next(ln for ln in text.splitlines() if ln.startswith("  by layer "))
    assert f"{len(held)} of {LAYERS_HERE} layers hold some" in line
    thickest, _, fullest = line.split(": the ", 1)[1].partition("; the highest shares ")
    fullest = fullest or thickest                                                 # the same layers, named once
    cells = lambda s: [(i, float(t), float(p)) for i, t, p in re.findall(r"(L\d+) ([\d.]+) m \(([\d.]+)%\)", s)]
    for got, by in ((cells(thickest), 0), (cells(fullest), 1)):
        assert len(got) == min(8, len(held))
        assert [round(held[i][by], 6) for i, _, _ in got] == sorted((round(v[by], 6) for v in held.values()), reverse=True)[:len(got)]
        assert all(abs(t - held[i][0]) < 1e-3 and abs(p - 100 * held[i][1]) < 0.06 for i, t, p in got)
    full = sum(round(v[1], 6) == 1.0 for v in held.values())
    if full > 8:
        assert f", and {full - 8} more at 100.0%" in fullest


def test_every_layers_share_is_there_to_fetch(many):
    from petroharness.agent.ledger import Ledger
    with options.own_well():
        ledger = Ledger(many)
        item, _ = ledger.open("runs", {"condition": "NET_RES", "limit": 2})
        lines = [ln for ln in item.lines if ln.startswith("  by layer: ")]
    on = np.asarray(many.view.values("NET_RES"), dtype=float) > 0.5
    want = [z.zone_id for z in many.view.zones if on[np.asarray(z.indices)].any()]
    assert [i for ln in lines for i in re.findall(r"L\d+", ln)] == want


# --- the first look and the answer's table ------------------------------------------------------------------------------------

def _answered(case, own: bool):
    """A question answered by a scripted model, as the page asks it (own) or as the benchmark does: (model, result)."""
    from petroharness.agent import graph
    from petroharness.agent.state import Session
    from petroharness.config import given_settings
    task, cfg, data = task_cfg(case, f"short{int(own)}")
    step = {"points": ["Where is the pay?"], "intent": "locate", "focus": "net pay",
            "edits": [{"op": "add", "point": 1, "text": "L7 holds pay", "grade": "hypothesis"}], "next": [], "done": True}
    llm = ScriptedModel({"read*": {"topics": ["net_reservoir_pay"], "named": ["net pay"]}, "step_1": step, "step_*": DONE,
                         "settle*": DONE}, default="## Answer\nThe pay lies in the sands.\n")
    with given_settings({"data": data, "eval": {}}), (options.own_well() if own else options.use()):
        s = Session.build(task, cfg)
        mp = pytest.MonkeyPatch()
        mp.setattr(Session, "build", classmethod(lambda cls, t, c: s))
        try:
            out = graph.answer(task, "k2-horizon-7b", 1, 3, "open", "profile", llm_factory=lambda c: llm)
        finally:
            mp.undo()
    assert not out["trace"].get("error"), out["trace"].get("traceback")
    return llm, out


def test_the_first_look_opens_where_reservoir_and_pay_lie(case):
    own, bench = _answered(case, True)[0].prompt("step_1"), _answered(case, False)[0].prompt("step_1")
    for flag in ("NET_RES", "NET_PAY"):
        assert re.search(rf"^WHERE {flag} IS SET \(opened for you\):\n\[E\d\] (?:Intervals|No interval) where {flag} > 0.5", own, re.M), own[-3000:]
    assert "WHERE NET_RES IS SET" not in bench and "do not fit one result" not in bench
    assert len(own) < len(bench)


def test_the_answers_table_has_the_layers_the_claims_name(many):
    from petroharness.agent.writer import zone_table
    claims = SimpleNamespace(claims={"C1": SimpleNamespace(text="L7 has the highest PHIE, above L9-L11", means="", grade="finding")})
    s = SimpleNamespace(f=many, task=SimpleNamespace(question="Where is PHIE highest?"), topics=())
    ids = lambda t: list(dict.fromkeys(re.findall(r"^\| (L\d+)", t, re.M)))
    with options.own_well():
        assert ids(zone_table(s, claims)) == ["L7", "L9", "L10", "L11"]
        assert zone_table(s, SimpleNamespace(claims={})) == ""
    assert len(ids(zone_table(s, claims))) == LAYERS_HERE
