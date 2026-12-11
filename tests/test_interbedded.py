"""The interbedded switch (petroharness.options): the thin beds between two lithology layers are a layer of their own,
with the share of each lithology, so that every sample of the interval lies in a layer. On for a question on the user's
own well, off for a benchmark question. The rule on typed and generated label sequences, the layer's record (shares,
names, rows), what the model reads of it (its values by rock type, its flags and thicknesses for the layer), and that a
saved run keeps the layers it was answered on."""
from __future__ import annotations

from types import SimpleNamespace

import numpy as np
import pytest

from petroharness import options
from petroharness.record.result import flag_runs
from petroharness.well.formation import (
    INTERBEDDED,
    MISSING_LITHOLOGY,
    ROCK_SHARE,
    label_beds,
    lithology_name,
    reading_name,
    readings,
    segment_zones,
    shares_text,
    zone_row,
)

STEP = 0.5


def layers(spec, interbedded=True, minimum=2.0):
    """The layers of a sequence of (lithology, samples) at 0.5 m a sample."""
    labels = np.array([lab for lab, n in spec for _ in range(n)], dtype=object)
    return segment_zones(1000.0 + STEP * np.arange(labels.size), labels, minimum, interbedded)


SAND, SILT, COAL, NONE = ("SAND", 10), ("SILT", 10), ("COAL", 2), (MISSING_LITHOLOGY, 2)


# --- the rule --------------------------------------------------------------------------------------------------------

def test_the_thin_beds_between_two_layers_are_one_layer_with_their_shares():
    got = layers([SAND, COAL, ("SILT", 1), ("COAL", 1), SILT])
    assert [(z.zone_id, z.lithology, z.n_samples) for z in got] == [("Z1", "SAND", 10), ("Z2", INTERBEDDED, 4), ("Z3", "SILT", 10)]
    mid = got[1]
    assert (mid.top, mid.base, mid.name) == (1005.0, 1006.5, "INTERBEDDED_GROUP_1")
    assert [(b.lithology, b.top, b.base, b.n_samples) for b in mid.beds] == [("COAL", 1005.0, 1005.5, 2), ("SILT", 1006.0, 1006.0, 1),
                                                                             ("COAL", 1006.5, 1006.5, 1)]
    assert mid.shares == [("COAL", 0.75), ("SILT", 0.25)]
    assert not got[0].beds and got[0].shares == []                             # a run thicker than the minimum is as it was


def test_one_thin_bed_keeps_its_own_lithology_and_one_sample_is_a_step_thick():
    got = layers([SAND, ("COAL", 1), SILT])
    assert [(z.lithology, z.name) for z in got] == [("SAND", "SAND_GROUP_1"), ("COAL", "COAL_GROUP_1"), ("SILT", "SILT_GROUP_1")]
    assert got[1].thickness == STEP and got[1].top == got[1].base == 1005.0


def test_samples_with_no_reading_never_name_a_layer_that_has_one():
    assert layers([SAND, NONE, ("COAL", 1), NONE, SILT])[1].lithology == "COAL"     # a thin bed broken by samples of no reading
    assert layers([SAND, NONE, SILT])[1].lithology == MISSING_LITHOLOGY
    assert layers([SAND, NONE, ("COAL", 1), ("SAND", 1), SILT])[1].lithology == INTERBEDDED


def test_thin_beds_at_the_ends_and_an_interval_of_thin_beds_only():
    ends = layers([COAL, ("SILT", 1), SAND, COAL])
    assert [(z.zone_id, z.lithology) for z in ends] == [("Z1", INTERBEDDED), ("Z2", "SAND"), ("Z3", "COAL")]
    only = layers([("SAND", 2), ("SILT", 2), ("SAND", 2)])
    assert [(z.lithology, z.n_samples) for z in only] == [(INTERBEDDED, 6)]
    assert layers([]) == []


@pytest.mark.parametrize("seed", range(40))
def test_every_sample_lies_in_one_layer_and_the_runs_are_those_of_the_old_rule(seed):
    """Generated sequences: the layers in order partition the samples; the runs thicker than the minimum are the ones the
    rule without interbedded layers gives; no two layers of thin beds touch; a layer's shares are its samples'."""
    rng = np.random.default_rng(seed)
    rocks = ["SAND", "SILT", "COAL", "SHALE", MISSING_LITHOLOGY]
    spec = [(str(rng.choice(rocks)), int(rng.integers(1, 9))) for _ in range(int(rng.integers(1, 30)))]
    labels = np.array([lab for lab, n in spec for _ in range(n)], dtype=object)
    got, old = layers(spec), layers(spec, interbedded=False)
    assert np.concatenate([z.indices for z in got]).tolist() == list(range(labels.size))
    key = lambda z: (z.name, z.lithology, z.top, z.base, z.n_samples)
    assert [key(z) for z in got if not z.beds] == [key(z) for z in old] and all(not z.beds for z in old)
    assert [z.zone_id for z in got] == [f"Z{k}" for k in range(1, len(got) + 1)]
    assert not any(a.beds and b.beds for a, b in zip(got, got[1:]))
    names = [z.name for z in got if z.lithology == INTERBEDDED]
    assert names == [f"INTERBEDDED_GROUP_{k}" for k in range(1, len(names) + 1)]
    for z in (z for z in got if z.beds):
        held = labels[z.indices]
        assert {lab: round(s * z.n_samples) for lab, s in z.shares} == {lab: int((held == lab).sum()) for lab in set(held)}
        assert sum(b.n_samples for b in z.beds) == z.n_samples and all(b.base - b.top <= 2.0 for b in z.beds)
        known = set(held) - {MISSING_LITHOLOGY}
        assert z.lithology == (INTERBEDDED if len(known) > 1 else known.pop() if known else MISSING_LITHOLOGY)
        assert z.thickness > 0


def test_the_beds_of_a_label_sequence():
    assert [(lab, idx.tolist()) for lab, idx in label_beds(np.array(["A", "A", "B", "A"], dtype=object))] == [("A", [0, 1]), ("B", [2]), ("A", [3])]
    assert label_beds(np.array([], dtype=object)) == []


# --- the layer in words and in records -----------------------------------------------------------------------------------

def test_a_layer_in_words_and_as_a_records_row():
    run, mixed, thin = layers([SAND, ("SILT", 3), ("COAL", 1), SILT, ("COAL", 1)])[:1] + layers([SAND, ("SILT", 3), ("COAL", 1), SILT, ("COAL", 1)])[1::2]
    assert shares_text(mixed) == "SILT 75%, COAL 25%" and lithology_name(mixed) == INTERBEDDED
    assert lithology_name(mixed, mix=True) == "INTERBEDDED (SILT 75%, COAL 25%)" and lithology_name(run, mix=True) == "SAND"
    assert zone_row(run) == {"zone": "Z1", "lithology": "SAND", "top": 1000.0, "base": 1004.5}                # as before the switch
    assert zone_row(mixed)["shares"] == {"SILT": 75.0, "COAL": 25.0} and zone_row(thin)["shares"] == {"COAL": 100.0}
    assert lithology_name(SimpleNamespace(lithology=MISSING_LITHOLOGY)) == "no lithology data"


def test_a_stretch_of_one_sample_has_its_run():
    """A layer of one sample has no sampling step for Petrophys to bound a run with: the sample is the run."""
    assert flag_runs(np.array([1000.0]), np.array([1.0])) == [(0, 0)] and flag_runs(np.array([1000.0]), np.array([0.0])) == []
    assert flag_runs(np.array([1000.0, 1000.5]), np.array([0.0, 1.0])) == [(1, 1)]


# --- where it is on ------------------------------------------------------------------------------------------------------

def test_on_for_the_users_own_well_off_for_a_benchmark_question_and_as_recorded_for_a_saved_run(monkeypatch):
    monkeypatch.delenv(options.ENV, raising=False)
    assert not options.get().interbedded
    with options.own_well():
        assert options.get().interbedded and options.as_dict()["interbedded"] is True
    with options.own_well({"every_sample": True}):                                 # a run from before the switch
        assert options.get().every_sample and not options.get().interbedded
    with options.own_well({"interbedded": True, "gone_switch": True}):             # a switch that is no more is left out
        assert options.get().interbedded and not options.get().every_sample
    monkeypatch.setenv(options.ENV, "interbedded=false")
    with options.own_well():
        assert not options.get().interbedded
    assert not options.get().interbedded


def test_a_view_keeps_the_rule_it_was_built_with():
    """A stretch of a view, and the page's whole well, cut their layers by the view's own rule, whatever switch is on."""
    from _synthetic import runs_of, view
    depth = 1000.0 + STEP * np.arange(40)
    codes = runs_of([(1, 12), (7, 2), (1, 1), (7, 1), (1, 24)])                       # the library's table: 1 sand, 7 shale
    v = view(depth, lithology=codes, interbedded=True)
    assert len(v.zones) == 3 and v.zones[1].beds and not v.zones[0].beds
    assert [len(z.beds) for z in v.stretch(1000.0, 1012.0).zones] == [0, 3, 0]
    assert [len(z.beds) for z in v.stretch(1000.0, 1010.0).zones] == [0, 4]       # 2 m of the last run: a thin bed there
    with options.own_well():
        assert all(not z.beds for z in view(depth, lithology=codes).stretch(1000.0, 1010.0).zones)


# --- what the model reads --------------------------------------------------------------------------------------------------

def test_the_map_and_the_lithology_table_give_the_layers_beds():
    """A real well (HW-3, KHARAIB-2) as the user's own: the map says which layers are thin beds and what they hold, and the
    lithology table splits them by rock; every sample is in a layer, so nothing lies between layers."""
    from test_layer_words import session
    s = session(own=True)
    zones = s.f.view.zones
    assert np.concatenate([z.indices for z in zones]).tolist() == list(range(s.f.view.depth.size))
    mixed = [z for z in zones if z.lithology == INTERBEDDED]
    thin = [z for z in zones if z.beds and z.lithology != INTERBEDDED]
    for z in mixed:
        assert f"{len(z.beds)} beds: {shares_text(z)}; the thickest" in s.map
    for z in thin:
        assert "one thin bed" in next(ln for ln in s.map.splitlines() if ln.strip().startswith(f"{z.zone_id} "))
    assert "every sample of the interval lies in one" in s.map
    from petroharness.record import catalog
    got = catalog.lithology_stats(s.f.view, ["PHIE"], ["mean"])
    said = [str(r[0]) for r in got["rows"]]
    for z in mixed:
        for rock, _ in z.shares:
            assert any(INTERBEDDED in r and rock in r for r in said), (z.zone_id, rock, said)


# --- its values are its rock types' ----------------------------------------------------------------------------------------

def test_a_layers_rock_types_are_those_of_a_tenth_of_it_or_more_the_largest_first():
    spec = [SAND, ("SILT", 4), ("COAL", 3), ("SILT", 4), ("COAL", 2), ("SHALE", 1), ("SAND", 10)]
    mixed = layers(spec)[1]
    assert [(r.zone_id, r.lithology, r.n_samples) for r in mixed.rock_types] == [("Z2 SILT", "SILT", 8), ("Z2 COAL", "COAL", 5)]   # 1 of 14: 7%
    silt, coal = mixed.rock_types
    assert silt.indices.tolist() == [10, 11, 12, 13, 17, 18, 19, 20] and coal.indices.tolist() == [14, 15, 16, 21, 22]
    assert (silt.of, silt.layer, mixed.layer) == (mixed, mixed, mixed) and silt.rock_types == []
    assert (silt.top, silt.base) == (mixed.top, mixed.base) and silt.thickness == pytest.approx(mixed.thickness * 8 / 14)
    assert reading_name(silt) == "Z2 SILT (in INTERBEDDED)" and reading_name(mixed) == "Z2 INTERBEDDED"
    got = layers(spec)
    assert [z.zone_id for z in readings(got)] == ["Z1", "Z2 SILT", "Z2 COAL", "Z3"]
    assert [z.zone_id for z in readings(layers(spec, interbedded=False))] == ["Z1", "Z2"]           # a benchmark question's layers


@pytest.mark.parametrize("seed", range(30))
def test_every_reading_holds_one_rock_and_keeps_it_when_the_layer_is_cut(seed):
    """Generated sequences: each rock type holds exactly its label's samples of the layer; one is read when a tenth or
    more of the layer is of it; a layer cut to some of its samples (Zone.restricted) keeps the beds they lie in."""
    rng = np.random.default_rng(100 + seed)
    spec = [(str(rng.choice(["SAND", "SILT", "COAL", "SHALE", MISSING_LITHOLOGY])), int(rng.integers(1, 7))) for _ in range(40)]
    labels = np.array([lab for lab, n in spec for _ in range(n)], dtype=object)
    depth = 1000.0 + STEP * np.arange(labels.size)
    for z in layers(spec):
        for r in z.rock_types:
            assert r.indices.tolist() == [i for i in z.indices if labels[i] == r.lithology]
        if z.lithology == INTERBEDDED:
            share = {lab: float(np.mean(labels[z.indices] == lab)) for lab in set(labels[z.indices])}
            assert {r.lithology for r in z.rock_types} == {lab for lab, s in share.items() if s >= ROCK_SHARE}
            assert all(a.n_samples >= b.n_samples for a, b in zip(z.rock_types, z.rock_types[1:]))
        else:
            assert z.rock_types == []
        keep = rng.random(z.n_samples) < 0.6
        if keep.any():
            at = np.asarray(z.indices)[keep]
            cut = z.restricted(keep, at, depth[at])
            assert cut.n_samples == at.size and cut.top == round(float(depth[at[0]]), 4)
            assert not z.beds or [b.lithology for b in cut.beds for _ in range(b.n_samples)] == labels[at].tolist()


def _brent():
    from test_layer_words import session
    return session("brent", own=True)


def _rows(text: str, start: str) -> list:
    return [ln.strip() for ln in text.splitlines() if ln.strip().startswith(start)]


def test_a_lookup_gives_a_layers_values_by_rock_type_and_its_flags_for_the_layer():
    """A real well (30/6-5, the Brent Group) as the user's own: stats, profile and compare have a line for each rock type,
    with that rock's own mean, and none for the rocks together; a flag's share and thickness are the layer's; a rock
    type can be asked for by the name its line carries."""
    from petroharness.agent.schemas import call
    f = _brent().f
    v = f.view
    mixed = [z for z in v.zones if z.rock_types]
    z = max(mixed, key=lambda z: len(z.rock_types))
    phie = np.asarray(v.values("PHIE"), dtype=float)
    said = call(f, "stats", {"curves": ["PHIE", "NET_RES"], "zones": [z.zone_id], "statistics": ["mean"]})
    lines = _rows(said.text, f"{z.zone_id} ")
    assert [ln.split(" (in ")[0] for ln in lines if ", PHIE" in ln] == [r.zone_id for r in z.rock_types]
    for r in z.rock_types:
        assert any(abs(x - float(np.nanmean(phie[r.indices]))) < 1e-9 for x in said.numbers), r.zone_id
    assert not any(abs(x - float(np.nanmean(phie[z.indices]))) < 1e-9 for x in said.numbers)              # no mean of the rocks together
    assert len([ln for ln in lines if ", NET_RES" in ln and f"{z.zone_id} {INTERBEDDED}" in ln]) == 1
    one = z.rock_types[-1]
    asked = call(f, "stats", {"curves": ["PHIE"], "zones": [one.zone_id.lower()], "statistics": ["mean"]}).text
    assert len(_rows(asked, one.zone_id)) == 1 and f"of {one.n_samples}" in asked and len(_rows(asked, z.zone_id + " ")) == 1
    assert f"of {one.n_samples}" in _rows(call(f, "stats", {"curves": ["PHIE"], "where": f"in {one.zone_id}"}).text, one.zone_id)[0]
    prof = call(f, "profile", {"curve": "PHIE", "statistics": ["mean"]}).text
    best = max(readings(v.zones), key=lambda r: np.nanmean(phie[r.indices]) if np.isfinite(phie[r.indices]).any() else -1)
    assert f"mean {best.zone_id} (" in next(ln for ln in prof.splitlines() if "highest layer by each statistic" in ln)
    cmp_ = call(f, "compare", {"a": "PHIE", "b": "PHIT", "zones": [z.zone_id]}).text
    assert f"{len(z.rock_types)} layers and rock types" in cmp_ and len(_rows(cmp_, f"{z.zone_id} ")) == len(z.rock_types)


def test_a_result_cut_to_its_size_names_each_layer_once_and_keeps_every_line(monkeypatch):
    """Many curves over 32 layers do not fit: the shorter rows are by rock type too, and the cut line names layers, not
    one per rock type."""
    from petroharness.agent.schemas import call
    f = _brent().f
    said = call(f, "stats", {"curves": ["PHIE", "PHIT", "VCL", "SW", "PERM", "RHOB", "NPHI", "GR"]})
    z = next(z for z in f.view.zones if z.rock_types)
    across = next(ln for ln in said.text.splitlines() if ln.strip().startswith(f"{z.zone_id}:"))
    assert all(f"{r.lithology} " in across.split(";")[0] for r in z.rock_types)
    cut = said.text.splitlines()[-1]
    assert cut.startswith("(not shown here") and cut.count(f"{z.zone_id},") + cut.count(f"{z.zone_id}-") <= cut.count(" of ")
    for r in z.rock_types:                                                      # held in the result, for find
        assert any(ln.strip().startswith(f"{r.zone_id} (in {INTERBEDDED})") for ln, _ in said.rows)


def test_the_cut_line_counts_rows_as_before_where_no_layer_is_interbedded():
    """Ids given once each are a layer's rock rows only; other repeated ids (a curve's rows), and a benchmark question's
    layers, are said as they were held."""
    from petroharness.agent.engine.output import cut_note
    from petroharness.well.words import LAYERS
    held = lambda ids: [(f"  {i}: 1", ("", i, "rows")) for i in ids]
    curves, layers = ["PHIC", "SWC"] * 4, ["L1", "L3", "L3", "L4"]
    assert "rows PHIC to SWC (8)" in cut_note(held(curves), LAYERS) and "(8)" in cut_note(held(curves), LAYERS, True)
    assert cut_note(held(layers), LAYERS).count("L3") > cut_note(held(layers), LAYERS, True).count("L3")


def test_the_records_tables_read_a_layers_means_by_rock_type():
    from petroharness.record import catalog
    v = _brent().f.view
    read, means = readings(v.zones), lambda c: {r.zone_id: np.nanmean(v.values(c)[r.indices]) for r in readings(v.zones)
                                                 if np.isfinite(v.values(c)[r.indices]).any()}
    got = catalog.threshold_exceedance(v, "VCL", 0.4)
    assert [r[0] for r in got["rows"]] == [r.zone_id for r in read]
    for row in got["rows"]:
        assert row[5] is None or row[5] == pytest.approx(means("VCL")[row[0]], rel=5e-3)
    assert [r[0] for r in catalog.zone_classes(v, "porosity")["rows"]] == [r.zone_id for r in read]
    assert [r[0] for r in catalog.curve_order(v, ["PHIT", "PHIE"])["rows"]] == [r.zone_id for r in read]
    roles = catalog.unit_roles(v)
    assert [r[0] for r in roles["rows"]] == [r.zone_id for r in read]
    strong = next(r for r in roles["rows"] if r[-1].startswith("strongest"))
    assert any(f"'strongest' role: {strong[0]}" in x for x in roles["facts"])
    lith = catalog.lithology_stats(v, ["PHIE"], ["mean"])
    row = next(r for r in lith["rows"] if r[0] == INTERBEDDED)
    assert row[-1] is None and any(str(r[0]).startswith(f"{INTERBEDDED}, its ") and r[-1] is not None for r in lith["rows"])


def test_a_class_by_rock_type_never_depends_on_the_other_rocks_place_in_depth(monkeypatch):
    """The topics that compare a zone with its neighbours in depth are named (topics.yaml along_depth) and classed layer
    by layer; every other topic gives each lithology of a layer the same class in whatever order they are read."""
    from petroharness.record import analyzers, catalog
    v = _brent().f.view
    along = v.reg.topics["along_depth"]
    classes = lambda: {t: analyzers.zone_classes_raw(v, t)["classes"] for t in v.reg.topics["topics"]}
    ids, parts = {z.zone_id for z in v.zones}, {r.zone_id for r in readings(v.zones)}
    got = classes()
    monkeypatch.setattr(analyzers, "readings", lambda zs: readings(zs)[::-1])
    turned = classes()
    assert [(t, sec) for t, by in got.items() for sec, labels in by.items()
            if labels != turned[t][sec] or not set(labels) <= (ids if t in along else parts)] == []
    assert [r[0] for r in catalog.zone_classes(v, "trend")["rows"]] == [z.zone_id for z in v.zones]
    mixed = catalog.zone_classes(v, "outliers")                        # a class by rock type beside one by layer
    at = next(i for i, c in enumerate(mixed["columns"]) if c.startswith("log_gradient_trend_analysis"))
    for row in mixed["rows"]:
        assert row[at] == got["trend"]["log_gradient_trend_analysis"].get(row[0].split()[0], "unresolved")


@pytest.mark.parametrize("style", ["by_interval", "by_curve"])
def test_the_answers_table_has_a_row_for_each_rock_type(style):
    from petroharness.agent.writer import zone_table
    s = _brent()
    s = SimpleNamespace(f=s.f, task=SimpleNamespace(question="PHIE and NET_PAY of the interval?"), topics=("porosity",))
    table = [[c.strip() for c in ln.strip("|").split("|")] for ln in zone_table(s, SimpleNamespace(claims={}), True, style).splitlines()]
    head, rows = table[0], table[2:]
    if style == "by_curve":
        rows = [r for r in rows if r[head.index("Curve")].split(" ")[0] == "PHIE"]
    read = readings(s.f.view.zones)
    assert len(rows) == len(read)
    col = head.index("Mean") if style == "by_curve" else next(k for k, h in enumerate(head) if h.startswith("Mean PHIE"))
    phie = s.f.view.values("PHIE")
    for r, row in zip(read, rows):
        lith = row[1]
        if r.of is not None:
            assert lith == f"Interbedded: {r.lithology.title()} ({100 * r.n_samples / r.of.n_samples:.0f}%)"
            assert style == "by_interval" or row[0].startswith(r.zone_id)
        else:
            assert "Interbedded" not in lith
        x = phie[r.indices]
        assert row[col] == "-" if not np.isfinite(x).any() else float(row[col]) == pytest.approx(np.nanmean(x), rel=5e-3, abs=1e-4)


def test_the_map_says_how_an_interbedded_layers_values_are_given():
    s = _brent()
    names = ", ".join(next(z for z in s.f.view.zones if z.rock_types).rock_types[k].zone_id for k in (0, 1))
    assert f"an interbedded layer's values are given for each lithology of 10% of its samples or more, under the layer's id and the lithology ({names}" in s.map
    from test_layer_words import session
    assert "interbedded" not in session("brent").map.lower()                         # a benchmark question's layers


def test_the_pages_plot_has_a_layers_values_by_rock_type():
    from petroharness.ui import wellplot
    v = _brent().f.view
    got = wellplot.payload(v)
    for z, row in zip(v.zones, got["zones"]):
        assert [r["lithology"] for r in row.get("rocks", [])] == [r.lithology for r in z.rock_types]
        if z.rock_types:
            assert not set(row["stats"]) & {*wellplot.MEANS, *wellplot.MEDIANS}                            # its flags only
            for r, p in zip(z.rock_types, row["rocks"]):
                assert p["samples"] == r.n_samples and p["stats"]["PHIE"] == pytest.approx(np.nanmean(v.values("PHIE")[r.indices]), rel=1e-3)


def test_ids_of_rock_types_among_layer_ids():
    from petroharness.well.summary import zone_ids
    from petroharness.well.words import LAYERS
    assert zone_ids(["L1", "L2", "L3 SILT", "L3 COAL", "L4", "L5", "L6"]) == "L1-L2, L3 SILT, L3 COAL, L4-L6"
    assert zone_ids(["L1", "L2", "L3"]) == "L1-L3" and zone_ids(["L3 SILT"]) == "L3 SILT"
    got = layers([SAND, ("SILT", 2), ("COAL", 2), SAND])
    assert LAYERS.read(got).many == "layers" and LAYERS.read(readings(got)).many == "layers and rock types"


# --- a saved run ---------------------------------------------------------------------------------------------------------

def test_a_saved_runs_viewer_names_its_layers_as_the_run_did():
    """The log viewer of a run from before lithology layers calls them Z1.., one from before the interbedded layers has
    none: the ids its answer names are the ids on the logs."""
    from _synthetic import runs_of, view
    from petroharness.ui.adapter import _named_as
    v = view(1000.0 + STEP * np.arange(40), lithology=runs_of([(1, 20), (7, 20)]))
    from dataclasses import replace
    now = replace(v, unit_words="layer", lithology_words="layer", zones=[replace(z, zone_id=f"L{k}") for k, z in enumerate(v.zones, 1)])
    assert [z.zone_id for z in _named_as(now, {"words": "layer", "lithology_words": "layer"}).zones] == ["L1", "L2"]
    old = _named_as(now, {"layout": "lithology_runs"})
    assert [z.zone_id for z in old.zones] == ["Z1", "Z2"] and (old.unit_words, old.lithology_words) == ("zone", "zone")
    assert [z.zone_id for z in old.stretch(1000.0, 1015.0).zones] == ["Z1", "Z2"]
