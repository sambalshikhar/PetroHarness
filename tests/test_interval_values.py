"""The interval_values switch (petroharness.options): `runs` lists the intervals of a condition each with its own values,
in the order the call asks for, joined across a gap it names, and a condition reads back its curves' units. On for a
question on the user's own well, off for a benchmark question, whose list is as it was (tests/test_runs_intervals.py).

The figures are checked against a calculation written here from the raw curves (reference): real wells in metres and feet,
conditions, orders, gaps and limits drawn at random from fixed seeds."""
from __future__ import annotations

import math
import random
import re

import numpy as np
import pytest

from petroharness import options
from petroharness.agent import engine as E
from petroharness.agent import schemas
from petroharness.agent.engine import ToolError

from _wells import CASES, formation_of

NUM = r"-?\d+(?:\.\d+)?"


def ask(f, **call) -> str:
    with options.use(interval_values=True):
        return schemas.call(f, "runs", call).text


def shows(written: str, value: float) -> bool:
    """`written` is `value` at the precision it is written with (four significant figures below 1)."""
    places = len(written.split(".")[1]) if "." in written else 0
    return abs(float(written) - value) <= 0.51 * 10 ** -places or math.isclose(float(written), value, rel_tol=6e-4)


# --- the reference: where a condition holds, worked out from the raw curves ---------------------------------------------

def curves_of(f) -> tuple:
    """(the flags, the curves of varied values) with data here."""
    values = lambda c: np.asarray(f.view.values(c), dtype=float)
    flags = [c for c in f.inv.curves if f.view.is_flag(c) and (values(c) > 0.5).any()]
    varied = [c for c in f.inv.curves if c not in flags and np.isfinite(values(c)).sum() > 50
              and np.unique(values(c)[np.isfinite(values(c))]).size > 20]
    return flags, varied


def drawn(f, rng) -> tuple:
    """A condition drawn at random, and the samples it holds at."""
    flags, varied = curves_of(f)
    said, mask = [], np.ones(f.depth.size, dtype=bool)
    for _ in range(rng.choice([1, 1, 2])):
        if flags and rng.random() < 0.4:
            c = rng.choice(flags)
            said.append(c)
            mask &= np.asarray(f.view.values(c), dtype=float) > 0.5
            continue
        c = rng.choice(varied)
        x = np.asarray(f.view.values(c), dtype=float)
        limit = float(f"{np.nanpercentile(x, rng.choice([5, 20, 50, 80, 95])):.4g}")
        if "e" in str(limit):
            limit = 0.0
        op = rng.choice(["<", ">="])
        said.append(f"{c} {op} {limit}")
        with np.errstate(invalid="ignore"):
            mask &= np.isfinite(x) & ((x < limit) if op == "<" else (x >= limit))
    return " and ".join(said), mask


def stretches(f, mask, gap: float, least: float, most: float) -> list:
    """The samples of each stretch where the mask holds, two with at most `gap` between them joined."""
    one, out = f.inv.gross / f.depth.size, []
    for j in np.flatnonzero(mask):
        if out and (j - out[-1][-1] - 1) * one <= gap + 1e-9:
            out[-1].append(int(j))
        else:
            out.append([int(j)])
    return [s for s in out if least <= len(s) * one <= most]


def read_rows(f, text: str) -> list:
    """(top, base, thickness as written, the rest of the line) of each interval listed."""
    u, rows = f.inv.depth_unit, []
    for ln in text.splitlines():
        m = re.match(rf"^    (?:at (?P<at>{NUM}) {u} \(one sample\)|(?P<top>{NUM})-(?P<base>{NUM}) {u}), (?P<t>{NUM}) {u}, (?P<rest>.*)$", ln)
        if m:
            top = float(m["at"] or m["top"])
            rows.append((top, float(m["at"] or m["base"]), m["t"], m["rest"]))
    return rows


@pytest.mark.parametrize("case", ["brent", "hw3", "teapot", "1671"])
@pytest.mark.parametrize("seed", range(4))
def test_every_figure_of_a_list_is_the_one_worked_out_from_the_curves(case, seed):
    f = formation_of(CASES[case])
    rng, one, u = random.Random(f"{case}{seed}"), f.inv.gross / f.depth.size, f.inv.depth_unit
    flags, varied = curves_of(f)
    for _ in range(8):
        condition, mask = drawn(f, rng)
        gap, least, thickest = rng.choice([0, 0, 0.5, 2]), rng.choice([None, 0.5, 3]), rng.choice([None, None, 4])
        sort, order = rng.choice([None, "thickness", "depth", *rng.sample(varied, 3)]), rng.choice([None, "high to low", "low to high"])
        call = {k: v for k, v in dict(condition=condition, gap=gap or None, min_thickness=least, max_thickness=thickest, sort=sort,
                                      order=order, limit=rng.choice([None, 3, 40])).items() if v is not None}
        want = stretches(f, mask, gap, least or 0.0, thickest if thickest is not None else math.inf)
        text = ask(f, **call)
        if not want:
            assert text.startswith("No interval where "), (call, text[:200])
            continue
        n, total, share = re.search(rf"\((\d+) intervals?, ({NUM}) {u}, ({NUM})% of the gross\)", text).groups()
        held = sum(map(len, want)) * one
        assert int(n) == len(want) and shows(total, held) and shows(share, 100 * held / f.inv.gross), (call, text[:200])
        rows = read_rows(f, text)
        most = min(call.get("limit", 20), len(want))
        assert len(rows) == most or (0 < len(rows) < most and len(text) > 6000), (call, len(rows), most, len(text))   # as fit
        head = next(ln for ln in text.splitlines() if "each: top-base" in ln)
        shown = re.findall(r"([A-Z][A-Z0-9_]*) (mean|median) \[", head)
        got = []
        for top, base, thick, rest in rows:
            s = next(s for s in want if abs(f.depth[s[0]] - top) < 2e-4 and abs(f.depth[s[-1]] - base) < 2e-4)
            got.append(s)
            assert shows(thick, len(s) * one), (call, top, thick)
            parts = 1 + sum(b - a > 1 for a, b in zip(s, s[1:]))
            joined = re.search(rf"\((\d+) joined, ({NUM}) {u} top to base\)", rest)
            assert (joined is not None) == (parts > 1), (call, rest)
            if joined:
                assert int(joined[1]) == parts and shows(joined[2], (s[-1] - s[0] + 1) * one), (call, rest)
            for curve, how in shown:
                x = np.asarray(f.view.values(curve), dtype=float)[s]
                said = re.search(rf"(?:: |, ){curve} (no value|{NUM})", rest)[1]
                x = x[np.isfinite(x)]
                assert said == "no value" if not x.size else shows(said, float(np.mean(x) if how == "mean" else np.median(x))), (call, curve, rest)
        key = {"depth": lambda s: f.depth[s[0]], None: len, "thickness": len}.get(sort)
        if key:                                                    # the first of the order asked, in that order
            falling = order == "high to low" or (order is None and sort != "depth")
            assert [key(s) for s in got] == sorted(map(key, want), reverse=falling)[:len(got)], call


# --- what a list says ---------------------------------------------------------------------------------------------------

@pytest.fixture(scope="module")
def brent():
    return formation_of(CASES["brent"])


def test_a_cut_list_says_what_it_holds_of_the_whole_and_get_gives_the_others(brent):
    from petroharness.agent.ledger import Ledger
    with options.use(interval_values=True):
        ledger = Ledger(brent)
        item, _ = ledger.open("runs", {"condition": "NET_PAY", "limit": 3})
        text = item.text
        head = text.splitlines()[1]
        n, total = re.search(rf"\((\d+) intervals, ({NUM}) m", text.splitlines()[0]).groups()
        assert re.search(rf"^  thickest first \(the first 3 of {n}, {NUM} m of {total} m; the other intervals: get \S+ with find "
                         r'"other intervals"\); each: top-base, thickness, layers: PHIE', head), head
        listed, others = read_rows(brent, text), ledger.get(item.id, "other intervals")
        assert len(re.findall(rf"{NUM} \({NUM}\)", others)) == int(n) - 3
        assert not any(f"{row[0]:.4f}".rstrip("0") in others for row in listed)


@pytest.mark.parametrize("case, condition", [("brent", "PHIE < 0.1"), ("hw3", "GR < 30"), ("teapot", "PHIE >= 0.1"), ("1671", "GR >= 60")])
def test_the_result_holds_every_interval_listed_or_kept_with_its_own_depths_and_thickness(case, condition):
    f = formation_of(CASES[case])
    curve, op, limit = condition.split()
    x = np.asarray(f.view.values(curve), dtype=float)
    with np.errstate(invalid="ignore"):
        mask = np.isfinite(x) & ((x < float(limit)) if op == "<" else (x >= float(limit)))
    one, want = f.inv.gross / f.depth.size, stretches(f, mask, 0, 0.0, math.inf)
    with options.use(interval_values=True):
        r = schemas.call(f, "runs", {"condition": condition, "limit": 5})
    lines = [ln for ln, _ in r.rows]
    held = [(top, base, t) for top, base, t, _ in read_rows(f, "\n".join(lines))]
    kept = [ln.split(": ", 1)[1] for ln in lines if ln.startswith("  other intervals in ")]
    assert all(len(re.findall(r"\(", ln)) <= 60 for ln in kept)                       # a get cut at its size gives whole lines
    for ln in kept:
        held += [(float(a or b), float(a or c), t) for a, b, c, t in re.findall(rf"(?:at ({NUM})|({NUM})-({NUM})) \(({NUM})\)", ln)]
    left = re.search(r"the other (\d+), each at most", r.text)
    assert len(held) + (int(left[1]) if left else 0) == len(want) and len(held) >= min(len(want), 200)
    for top, base, t in held:
        s = next(s for s in want if abs(f.depth[s[0]] - top) < 2e-4 and abs(f.depth[s[-1]] - base) < 2e-4)
        assert shows(t, len(s) * one)


def test_a_flag_set_at_every_sample_has_no_column_and_a_curve_at_its_limit_says_so(brent):
    head = lambda c: ask(brent, condition=c).splitlines()[1]
    assert "NET_PAY set" not in head("NET_PAY") and "NET_PAY set" in head("NET_RES") and "BAD_HOLE set" in head("NET_PAY")
    f = formation_of(CASES["hw3"])
    sw, depth = np.asarray(f.view.values("SW"), dtype=float), f.depth
    text = ask(f, condition="SW >= 0.9", limit=40)
    row = next(r for r in read_rows(f, text) if "at its limit 1 in" in r[3])
    inside = (depth >= row[0] - 1e-3) & (depth <= row[1] + 1e-3)
    assert shows(re.search(rf"SW {NUM} \(at its limit 1 in ({NUM})% of it\)", row[3])[1], 100 * float((sw[inside] == 1).mean()))


def test_a_wide_interval_names_the_units_it_touches_as_a_range(brent):
    z = brent.view.zones
    assert f", {z[0].zone_id}-{z[-1].zone_id} and outside any layer: " in ask(brent, condition="DEPTH > 0")


@pytest.mark.parametrize("sort, order, said", [
    (None, None, "thickest first"), ("thickness", "low to high", "thinnest first"), ("thinnest", None, "thinnest first"),
    ("depth", None, "top to base"), ("depth", "deepest first", "base to top"), ("deepest", None, "base to top"),
    ("SW", "lowest first", "by SW, lowest first"), ("sw asc", None, "by SW, lowest first"), ("-PHIE", None, "by PHIE, highest first"),
    ("SW low to high", "descending", "by SW, highest first"), ("BAD_HOLE", None, "by BAD_HOLE, highest first")])
def test_the_order_is_read_as_callers_write_it_and_said(brent, sort, order, said):
    assert ask(brent, condition="NET_RES", sort=sort, order=order).splitlines()[1].startswith(f"  {said} (")


# --- units ----------------------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("written, plain, said", [
    ("PERM > 0.1 darcy", "PERM > 100", "0.1 darcy = 100 mD"), ("PERM > 0.1 D", "PERM > 100", "0.1 D = 100 mD"),
    ("PERM > 0.05 darcies", "PERM > 50", "0.05 darcies = 50 mD"), ("PERM > 100 millidarcy", "PERM > 100", ""),
    ("PERM > 100 mD", "PERM > 100", ""), ("PHIE > 20%", "PHIE > 0.2", "20 % = 0.2 v/v"), ("PERM > 100", "PERM > 100", "PERM in mD"),
    ("PHIE > 0.2 and SW < 0.5", "PHIE > 0.2 and SW < 0.5", "PHIE in v/v; SW in v/v")])
def test_a_condition_reads_its_units_and_says_them(brent, written, plain, said):
    with options.use(interval_values=True):
        a, b = E.select(brent, written), E.select(brent, plain)
        assert (a.mask == b.mask).all() and a.mask.any()
        assert a.read == written + (f" ({said})" if said else "")
        again = E.select(brent, a.read)                                        # as a later call copies it
        assert (again.mask == a.mask).all() and again.read == a.read
        beside = E.select(brent, f"{a.read} and NET_RES")
        assert (beside.mask == (a.mask & E.select(brent, "NET_RES").mask)).all()


def test_a_unit_that_is_no_unit_of_the_curve_is_refused_with_the_one_that_is(brent):
    with options.use(interval_values=True), pytest.raises(ToolError, match="PERM is in mD; write the number in mD"):
        E.select(brent, "PERM > 1 kg")
    with options.use(interval_values=True), pytest.raises(ToolError, match="PHIE is in v/v"):
        E.select(brent, "PHIE > 1 darcy")


@pytest.mark.parametrize("question, metres, feet", [
    ("Is any interval thicker than 5 m with permeability above 1 darcy?", ["1 darcy = 1000 mD"], ["5 m = 16.4042 ft", "1 darcy = 1000 mD"]),
    ("Where is it a 5-metre, darcy-range sand?", ["1 darcy = 1000 mD"], ["5 metre = 16.4042 ft", "1 darcy = 1000 mD"]),
    ("PHIE from 2,500 to 2,600 ft, and in beds 10ft thick", ["2,500-2,600 ft = 762-792.48 m", "10 ft = 3.048 m"], []),
    ("Is DTC above 330 us/m where RHOB is 2300 kg/m3?", ["330 us/m = 100.584 us/ft", "2300 kg/m3 = 2.3 g/cm3"],
     ["330 us/m = 100.584 us/ft", "2300 kg/m3 = 2.3 g/cm3"]),
    ("Is PERM above 0.1 D?", ["0.1 D = 100 mD"], ["0.1 D = 100 mD"]),
    # no quantity in another unit: the record's own unit, a name, a seismic volume, a count, a share, the word "in"
    ("PERM above 100 mD and GR above 75 API in well 15/9-14 D on 3D seismic, the top 5 in 20% of 4 layers", [], []),
    # nor what only looks like one: a temperature (F is feet in a depth header), Archie's m, a word that starts like a unit
    ("Rw is 0.07 at 230 F and 110 C; with a=1 m=2 n=2, or a 1 m 2, or m = 1.8", [], []), ("Use Rw=0.05 m=1.8 in 7 Münster beds", [], []),
    # nor what can be read in two ways: a share or a value, a bed or the hole's size
    ("net-to-gross above 20 percent in beds under 50 cm", [], []),
    ("", [], []), ("9" * 400 + " darcy", ["1 darcy = 1000 mD"], ["1 darcy = 1000 mD"])])
def test_a_questions_quantities_are_restated_in_the_records_units(question, metres, feet):
    with options.use(interval_values=True):
        assert E.restated(formation_of(CASES["brent"]), question) == metres
        assert E.restated(formation_of(CASES["hw3"]), question) == feet


def test_the_restated_quantities_stand_under_the_question_on_the_users_own_well_only():
    from types import SimpleNamespace
    from petroharness.agent import vocabulary
    s = SimpleNamespace(f=formation_of(CASES["brent"]), reading={}, unit_note="", unit_facts=[],
                        task=SimpleNamespace(question="Is the permeability above 1 darcy?"))
    with options.own_well():
        assert vocabulary.note(s) == "In this well's units: 1 darcy = 1000 mD"
        assert vocabulary.facts(s) == [{"kind": "units", "said": ["1 darcy = 1000 mD"]}]
    with options.use():
        assert vocabulary.note(s) == "" and vocabulary.facts(s) == []


def test_a_thickness_takes_its_unit_on_a_well_in_feet():
    f = formation_of(CASES["hw3"])
    assert f.inv.depth_unit == "ft"
    said = lambda v: ask(f, condition="NET_RES", min_thickness=v).splitlines()[0]
    assert "at least 16.4042 ft thick" in said("5 m") and said("16.4042 ft") == said(16.4042) == said("16.4042") == said("5 m")
    assert "at least 5 ft thick" in said(5)


# --- refusals: each says what to send --------------------------------------------------------------------------------------

@pytest.mark.parametrize("call, said", [
    ({"gap": "half a metre"}, 'gap must be a thickness such as 5 (in m), "5 m" or "16 ft"'), ({"gap": "-1 m"}, "at least 0"),
    ({"gap": float("nan")}, "must be a thickness"), ({"gap": True}, "must be a thickness"), ({"min_thickness": "5 mD"}, "must be a thickness"),
    ({"max_thickness": "0 m"}, "leave it out for all runs"), ({"sort": "nonsense"}, "curves with data:"),
    ({"sort": ["SW", "PHIE"]}, "nor one curve"), ({"order": "best first"}, 'give "high to low" or "low to high"'),
    ({"order": "x" * 5000}, "names no direction"), ({"sort": "x" * 5000}, "curves with data:")])
def test_a_call_that_cannot_be_read_is_refused_with_what_to_send(brent, call, said):
    with pytest.raises(ToolError) as e:
        ask(brent, condition="NET_PAY", **call)
    assert said in str(e.value) and len(str(e.value)) < 2500


def test_class_codes_have_no_order(brent):
    with pytest.raises(ToolError, match="its values are class codes, which have no order"):
        ask(brent, condition="NET_PAY", sort=brent.view.lithology_curve)


# --- the switch: the arguments and the texts --------------------------------------------------------------------------------

def test_off_the_tool_takes_and_shows_no_more_than_it_did(brent):
    from petroharness.agent.prompts import tools_text
    from petroharness.agent.toolset import TOOLSET
    off = {"condition", "zones", "limit", "min_thickness", "max_thickness"}
    assert set(TOOLSET["runs"].properties()) == off
    text = schemas.call(brent, "runs", {"condition": "NET_PAY", "sort": "SW", "gap": 1}).text
    assert text.startswith("(ignored sort, gap: runs takes condition, zones, limit, min_thickness, max_thickness)\n")
    assert "top to base (top-base, thickness, layers)" in text and "PHIE" not in text
    with pytest.raises(ToolError, match="PERM is in mD; write the number in mD"):
        E.select(brent, "PERM > 1 darcy")
    assert E.select(brent, "PERM > 100").read == "PERM > 100"
    assert "runs lists every interval unless given a limit" in tools_text("well")
    with options.own_well():
        assert set(TOOLSET["runs"].properties()) == off | {"sort", "order", "gap"}
        assert "thickest first" in TOOLSET["runs"].text() and "runs lists every interval" not in tools_text("well")
