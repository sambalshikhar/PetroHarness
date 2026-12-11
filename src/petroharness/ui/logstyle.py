"""How the page draws the logs: Petrophys's display styles (petrophys.visualization, its log viewer), so that the page,
an answer's figures and Petrophys's own log display agree.

    tracks(view, scale)    the tracks of Petrophys's automatic layout over what the well holds, each with its curves,
                           their scales, colours, line styles and shadings
    flags(view)            every 0/1 flag of the interpretation, with a plain name, what it is and its colour
    absent_flags(view)     the flags it could not compute on this well, with what they are computed from
    lithologies(names)     each lithology's colour and pattern; two names never share one look
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable

import numpy as np

from petroharness.well.formation import INTERBEDDED, MISSING_LITHOLOGY

# the flags in plain words; another flag goes by its curve name
FLAG_LABELS = {"NET_ROCK": "Net rock", "NET_RES": "Net reservoir", "NET_PAY": "Net pay", "RESFLAG": "Reservoir quality",
               "SEALFLAG": "Seal", "CROSSOVER_FLAG": "Gas crossover", "BAD_HOLE": "Bad hole",
               "PRIME_GAS_TARGET": "Prime gas target", "PRIME_OIL_TARGET": "Prime oil target"}
# colours of the flags Petrophys's flag track does not draw (bad hole: its shading's)
FLAG_COLORS = {"BAD_HOLE": "#d73027", "CROSSOVER_FLAG": "#f46d43", "PRIME_GAS_TARGET": "#c51b7d",
               "PRIME_OIL_TARGET": "#276419"}
OTHER_FLAG = "#7b8794"
# names of the harness's own, each drawn as a rock of Petrophys's table: a layer of mixed beds, and the shale-volume
# bands (well.formation.vcl_band_labels); a sample with no reading is grey
OURS = {INTERBEDDED: "mixed", "CLEAN (VCL BAND)": "sand", "SHALY (VCL BAND)": "shaly sand",
        "SHALE-PRONE (VCL BAND)": "shale"}
NO_LITHOLOGY = {"color": "#e9e9e6", "pattern": ""}
# further colours, for a name Petrophys's table has none for
SPARE = ("#8da0cb", "#e78ac3", "#a6d854", "#66c2a5", "#fc8d62", "#b3b3b3", "#80b1d3", "#bebada")


def lithologies(names: Iterable[str]) -> dict:
    """{lithology: {color, pattern}} in Petrophys's lithology colours and patterns, by its own name matching."""
    from petrophys.visualization.log_viewer import (
        LITHOLOGY_CUSTOM_PATTERNS,
        LITHOLOGY_LABEL_COLORS,
        _lookup_lithology_style,
    )
    out: dict = {}
    spare = list(SPARE)
    for name in sorted({str(n) for n in names}):           # one order: a name looks the same in every list it is in
        if name.upper() == MISSING_LITHOLOGY:
            out[name] = dict(NO_LITHOLOGY)
            continue
        known = OURS.get(name.upper(), name)
        color = _lookup_lithology_style(known, LITHOLOGY_LABEL_COLORS, None) or (spare.pop(0) if spare else "#b3b3b3")
        look = {"color": color, "pattern": _lookup_lithology_style(known, LITHOLOGY_CUSTOM_PATTERNS, "")}
        while look in out.values():                        # names of one style (CLAY, SHALE): told apart by shade
            look = {**look, "color": _lighter(look["color"])}
        out[name] = look
    return out


def _lighter(color: str) -> str:
    """The colour a quarter of the way to white (from white, a step darker)."""
    rgb = [int(color[i:i + 2], 16) for i in (1, 3, 5)]
    moved = [c + (255 - c) // 4 for c in rgb]
    return "#" + "".join(f"{c:02x}" for c in (moved if moved != rgb else [c - 24 for c in rgb]))


def flags(view) -> list:
    """The interpretation's flags over the view: [{name, label, about, color, share}], share the percent of the samples
    it is set on (0: computed, set nowhere here). The registry's flags, then any other on Petrophys's flag track."""
    from petrophys.visualization.log_viewer import BAD_HOLE_CURVE_NAMES, FLAG_COLORS as THEIRS
    layout = [c for t in _layout(view) if t.track_type == "flags" for c in t.curves]
    drawn = {c.curve_name: c.color for c in layout}
    said = view.reg.curves.get("meanings") or {}
    out, held = [], []
    for name in dict.fromkeys([*(view.reg.curves.get("flags") or []), *drawn, *BAD_HOLE_CURVE_NAMES]):
        if not view.available(name):
            continue
        values = np.asarray(view.values(name), dtype=float)
        if any(np.array_equal(values, v, equal_nan=True) for n, v in held if _hole(n) and _hole(name)):
            continue                                       # one bad-hole flag under two names
        held.append((name, values))
        got = values[np.isfinite(values)]
        about = str(said.get(name) or getattr(view.prep.well.get(name), "description", "") or "")
        out.append({"name": name, "label": FLAG_LABELS.get(name, name), "about": re.sub(r"^flag, ", "", about),
                    "color": FLAG_COLORS.get(name) or THEIRS.get(name) or drawn.get(name) or OTHER_FLAG,
                    "share": round(100.0 * float(np.mean(got > 0)), 1) if got.size else 0.0})
    return out


def absent_flags(view) -> list:
    """The registry's flags this interpretation has no values for: [{name, label, about}], about what the flag is
    computed from and which of those logs the well does not have."""
    reg = view.reg.curves
    listed, said, out = list(reg.get("flags") or []), reg.get("meanings") or {}, []
    if any(view.available(n) for n in listed if _hole(n)):
        listed = [n for n in listed if not _hole(n)]        # one bad-hole flag under another name
    for name in listed:
        if view.available(name):
            continue
        about = re.sub(r"^(screening )?flag, ", "", str(said.get(name) or ""))
        logs = re.findall(r"\b[A-Z][A-Z0-9_]+\b", about.rpartition("a flag from ")[2])
        lacks = [c for c in logs if c not in listed and not view.available(c)]
        out.append({"name": name, "label": FLAG_LABELS.get(name, name),
                    "about": about + (f". This well has no {', '.join(lacks)}" if lacks else "")})
    return out


def _hole(name: str) -> bool:
    from petrophys.visualization.log_viewer import BAD_HOLE_CURVE_NAMES
    return name in BAD_HOLE_CURVE_NAMES


def _layout(view) -> list:
    """The tracks of Petrophys's automatic log layout for the view's samples."""
    from petrophys.visualization import auto_template
    return auto_template(view.interval_well()).tracks


def tracks(view, scale: Callable) -> list:
    """Petrophys's log tracks for what the view's well holds, in its order: [{title, log, width, stacked, curves}], a
    curve {name, scale, color, dash, fill, cross, marker}. `scale(values, (left, right), log)` gives the range drawn:
    the layout's where the values fall on it, else their own; curves the layout draws on one range keep one. The
    depth, lithology and flag tracks are the page's own."""
    out = []
    for t in _layout(view):
        if t.track_type not in ("curves", "cumulative"):
            continue
        specs = [c for c in t.curves if view.available(c.curve_name)]
        log = t.scale == "log"
        if t.cumulative:
            curves = _volumes(view, specs)
        else:
            span = lambda c: (c.left if c.left is not None else t.left, c.right if c.right is not None else t.right)
            pair = {n for c in specs for n in (c.left_crossover, c.right_crossover) if n}     # a crossover means what it
            fixed = {span(c) for c in specs if c.curve_name in pair}                          # does on the layout's scales
            ranges = {s: s if s in fixed else scale(np.concatenate(
                [np.asarray(view.values(c.curve_name), dtype=float) for c in specs if span(c) == s]), s, log)
                for s in map(span, specs)}
            curves = [{"name": c.curve_name, "scale": list(ranges[span(c)]), "color": c.color, "dash": c.line_style,
                       **_shading(c), **({"marker": c.marker} if c.marker else {})} for c in specs]
        if curves:
            out.append({"title": _title(t.display_name), "log": log, "width": float(t.width),
                        "stacked": bool(t.cumulative), "curves": curves})
    return out


def _title(name: str) -> str:
    """Petrophys's track title in sentence case ("DENSITY / NEUTRON": "Density · neutron"), a curve's name as it is."""
    words = str(name).replace(" / ", " · ").strip()
    return words[:1].upper() + words[1:].lower() if re.search(r"[A-Z]{4}", words) else words


def _shading(c) -> dict:
    """What a curve shades: from itself to a track's edge (fill), or to the curve it crosses (cross: where that one
    lies on the side named)."""
    color = c.fill_color or c.color
    if c.fill:
        return {"fill": {"to": c.fill, "color": color, "alpha": c.fill_alpha}}
    for side in ("left", "right"):
        other = getattr(c, f"{side}_crossover")
        if other:
            return {"cross": {"with": other, "side": side, "color": color, "alpha": c.fill_alpha}}
    return {}


def _volumes(view, specs: list) -> list:
    """The mineral volumes side by side, each in the colour and pattern of its rock, closed by the effective porosity
    (as Petrophys's mineral track; a volume that is zero throughout is left out)."""
    from petrophys.visualization.log_viewer import MINERAL_VOLUME_LITHOLOGY_LABELS as ROCKS
    names = [c.curve_name for c in specs]
    if "VILL" in view.prep.well.curves and view.available("VILL") and "VCLAY" in names:
        names = ["VILL" if n == "VCLAY" else n for n in names if n != "VILL"]      # the clay the carbonate solve closes with
    names = [n for n in names if np.nanmax(np.asarray(view.values(n), dtype=float)) > 0]
    looks = {n: next(iter(lithologies([ROCKS[n.upper()]]).values())) if n.upper() in ROCKS else
             {"color": next(c.color for c in specs if c.curve_name == n), "pattern": ""} for n in names}
    out = [{"name": n, "scale": [0, 1], **looks[n], "dash": "-"} for n in names]
    if out and view.available("PHIE"):
        out.append({"name": "PHIE", "scale": [0, 1], "color": "#ffffff", "pattern": "", "dash": "-"})
    return out
