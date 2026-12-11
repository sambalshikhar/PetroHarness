"""How the page draws the logs (petroharness.ui.logstyle, logview): Petrophys's tracks, colours, patterns and flags for a
real well (HW-3, KHARAIB-2), and the viewer's index and depth windows over them."""
from __future__ import annotations

import re

import numpy as np
import pytest

from petroharness.ui import logstyle, logview, wellplot

HEX = re.compile(r"#[0-9a-fA-F]{6}")


@pytest.fixture(scope="module")
def view():
    from test_layer_words import session
    return session(own=True).f.view


def test_each_lithology_has_petrophyss_look_and_no_two_look_alike():
    from petrophys.visualization.log_viewer import LITHOLOGY_LABEL_COLORS
    names = ["SAND", "SHALE", "CLAY", "LIMESTONE", "DOLOMITE", "COAL", "INTERBEDDED", "CLEAN (VCL BAND)", "SHALY (VCL BAND)",
             "SHALE-PRONE (VCL BAND)", "NO_LITHOLOGY_DATA", "A ROCK OF MY OWN", "ANOTHER ONE"]
    got = logstyle.lithologies(names)
    assert set(got) == set(names) and all(HEX.fullmatch(k["color"]) for k in got.values())
    looks = [(k["color"], k["pattern"]) for k in got.values()]
    assert len(set(looks)) == len(looks), looks
    theirs = {k.upper(): v for k, v in LITHOLOGY_LABEL_COLORS.items()}
    assert got["LIMESTONE"]["color"].lower() == theirs["LIMESTONE"].lower() and got["LIMESTONE"]["pattern"]
    assert logstyle.lithologies(reversed(names)) == got                       # whatever order they come in


def test_the_page_draws_every_pattern_petrophys_gives_a_lithology():
    """A pattern with no tile in the page is drawn plain: the page has one for each Petrophys uses."""
    from petrophys.visualization.log_viewer import LITHOLOGY_CUSTOM_PATTERNS
    from petroharness.ui import server
    js = (server.STATIC / "js" / "logviewer.js").read_text()
    block = js[js.index("const MARKS = "):js.index("const TILES")]
    missing = sorted(p for p in set(LITHOLOGY_CUSTOM_PATTERNS.values()) if p and p != "solid" and not re.search(rf"\b{re.escape(p)}\b", block))
    assert not missing, missing


def test_every_flag_of_the_interpretation_is_there_in_plain_words(view):
    flags = {f["name"]: f for f in logstyle.flags(view)}
    for name, label in (("NET_ROCK", "Net rock"), ("NET_RES", "Net reservoir"), ("NET_PAY", "Net pay"), ("BAD_HOLE", "Bad hole")):
        assert view.available(name) == (name in flags), name
        if name in flags:
            f = flags[name]
            assert f["label"] == label and HEX.fullmatch(f["color"]) and f["about"] and "flag, " not in f["about"][:6]
            on = np.asarray(view.values(name), dtype=float)
            assert f["share"] == pytest.approx(100 * np.mean(on[np.isfinite(on)] > 0), abs=0.06)
    assert "NET_PAY" in flags and len({f["color"] for f in flags.values()}) == len(flags)       # told apart by colour


def test_a_flag_the_well_has_no_logs_for_is_named_with_what_it_needs(view):
    """HW-3's file has no caliper, bit size or density correction: no bad-hole flag, and the viewer says so."""
    absent = {f["name"]: f for f in logstyle.absent_flags(view)}
    assert set(absent) | {f["name"] for f in logstyle.flags(view)} >= set(view.reg.curves["flags"])
    assert not set(absent) & {f["name"] for f in logstyle.flags(view)}
    assert absent["BAD_HOLE"]["label"] == "Bad hole" and absent["BAD_HOLE"]["about"].endswith("This well has no CALI, BS, DRHO")
    assert logview.index(view)["flags_absent"] == list(absent.values())


def test_the_tracks_are_petrophyss_layout_over_what_the_well_holds(view):
    tracks = logstyle.tracks(view, wellplot._scale)
    shown = [c["name"] for t in tracks for c in t["curves"]]
    assert "PHIE" in shown and "SW" in shown and all(view.available(c) for c in shown)
    for t in tracks:
        assert t["title"] and t["width"] > 0 and (not t["log"] or all(min(c["scale"]) > 0 for c in t["curves"])), t["title"]
        assert all(len(c["scale"]) == 2 and c["scale"][0] != c["scale"][1] and c["color"].startswith("#") for c in t["curves"])
        for c in t["curves"]:                                                 # a crossover names a curve of its own track, on its scale
            if "cross" in c:
                other = next(o for o in t["curves"] if o["name"] == c["cross"]["with"])
                assert c["cross"]["side"] in ("left", "right") and other["scale"]
    volumes = next((t for t in tracks if t["stacked"]), None)
    if volumes:
        assert volumes["curves"][-1]["name"] == "PHIE" and all(c["scale"] == [0, 1] for c in volumes["curves"])


def test_the_index_and_a_window_of_a_thin_layer(view):
    """What the viewer asks for a layer clicked in the answer: the index gives its depths to the sample, the window every
    sample of it."""
    idx = logview.index(view)
    assert [z["zone"] for z in idx["zones"]] == [z.zone_id for z in view.zones] and idx["samples"] == view.depth.size
    assert idx["made"]["zone_rule"]["interbedded"] is True and {f["name"] for f in idx["flags"]} >= {"NET_PAY"}
    thin = min(view.zones, key=lambda z: z.n_samples)
    row = next(z for z in idx["zones"] if z["zone"] == thin.zone_id)
    assert (row["top"], row["base"], row["samples"]) == (round(thin.top, 4), round(thin.base, 4), thin.n_samples) and sum(row["shares"].values()) == pytest.approx(100, abs=0.2)
    half = idx["step"] / 2
    got = logview.window(view, row["top"] - half, row["base"] + half, ["PHIE", "NET_PAY"], 1200)
    assert got["every"] == 1 and got["samples"] == thin.n_samples and len(got["values"]["PHIE"]) == thin.n_samples
    with pytest.raises(ValueError, match="no extent"):
        logview.index(view, "moon")


def test_the_lithology_column_is_every_bed(view):
    runs = wellplot.lithology_runs(view)
    assert all(a["base"] == pytest.approx(b["top"], abs=2e-3) for a, b in zip(runs, runs[1:]))          # no gap between two beds
    assert sum(r["base"] - r["top"] for r in runs) == pytest.approx(view.depth[-1] - view.depth[0] + view.step, abs=0.05)
