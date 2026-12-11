"""The log viewer's data: what it can show of a run's interval or of the whole well (`index`), and the curves between
two depths at the detail the window needs (`window`). The tracks, colours and flags are Petrophys's (ui.logstyle); the
depths, values, lithology and layers are the view's the question was answered on."""

from __future__ import annotations

import math

import numpy as np

from petroharness.ui import logstyle
from petroharness.ui.wellplot import (MAX_POINTS, SCALES, _depth, _family, _round, _scale, _thin, cutoffs_of, lithology_runs,
                                      log_families, made, zone_rows)

EXTENTS = ("interval", "well")


def extent_view(view, extent: str = "interval"):
    """The view the log viewer shows: the question's interval, or the whole prepared well (its zones by the same rule)."""
    if extent not in EXTENTS:
        raise ValueError(f"WHAT: no extent {extent!r}. FIX: use one of {', '.join(EXTENTS)}.")
    if extent == "interval":
        return view
    depth = np.asarray(view.prep.depth, dtype=float) * view.depth_scale
    held = depth[np.isfinite(depth)]
    return view.stretch(float(held.min()), float(held.max()), name="whole well")


def index(view, extent: str = "interval") -> dict:
    """What the log viewer can show of an extent: its depth range and sampling, every curve with a value there (unit,
    what it is, measured or computed, its kind, a scale to start from and whether it reads better on a log scale), the
    tracks it starts with, every flag and the flags it could not compute (ui.logstyle), the lithology runs with each lithology's look, the zones and how
    they were made, and the net-pay cutoffs."""
    v = extent_view(view, extent)
    depth = np.asarray(v.depth, dtype=float)
    flags = logstyle.flags(v)
    runs = lithology_runs(v)
    zones = zone_rows(v)
    base = v.interval.base if v.interval.base is not None else (float(depth[-1]) if depth.size else None)
    return {"extent": extent, "unit": v.report_unit, "top": _depth(float(v.interval.top)), "base": _depth(base),
            "samples": int(depth.size), "step": _round(float(np.median(np.diff(depth))) if depth.size > 1 else 0.0),
            "curves": _curves(view, v, {f["name"] for f in flags}), "tracks": logstyle.tracks(v, _scale),
            "flags": flags, "flags_absent": logstyle.absent_flags(v), "lithology": runs,
            "liths": logstyle.lithologies([*(r["lithology"] for r in runs), *(z["lithology"] for z in zones)]),
            "zones": zones, "made": made(v), "cutoffs": cutoffs_of(v)}


def _curves(view, v, flags: set) -> list:
    """Every curve of the well with a value in the extent `v`, for the viewer's list."""
    reg, prep = view.reg.curves, view.prep
    measured, on_log = set(prep.input_curves), log_families()
    out = []
    for name in sorted(prep.well.curves):
        if name.upper() in ("DEPT", "DEPTH") or not v.available(name):
            continue
        values = np.asarray(v.values(name), dtype=float)
        fam = _family(reg, name)
        log = fam in on_log or name in on_log
        got = prep.well.get(name)
        out.append({"name": name, "unit": prep.unit(name), "about": str(getattr(got, "description", "") or "")[:120],
                    "source": "LAS" if name in measured else "Petrophys", "family": fam,
                    "kind": "flag" if name in flags else _kind(view, name, values), "log": log,
                    "scale": _scale(values, SCALES.get(fam) or SCALES.get(name), log)})
    return out


def _kind(view, name: str, values: np.ndarray) -> str:
    """curve, flag (0 and 1 only, 1 somewhere) or classes (Petrophys keeps category labels with it)."""
    got = view.prep.well.get(name)
    if (getattr(getattr(got, "metadata", None), "custom", None) or {}).get("category_labels"):
        return "classes"
    v = values[np.isfinite(values)]
    return "flag" if v.size and bool(np.all((v == 0) | (v == 1))) and bool(v.any()) else "curve"


def window(view, top: float, base: float, curves: list, points: int = MAX_POINTS, extent: str = "interval") -> dict:
    """The named curves between two depths, at most `points` samples each (every k-th beyond that; a flag keeps a set
    sample of each k): what the viewer draws for the window on screen, in full detail once it is zoomed in."""
    v = extent_view(view, extent)
    depth = np.asarray(v.depth, dtype=float)
    lo, hi = sorted((float(top), float(base)))
    idx = np.flatnonzero((depth >= lo) & (depth <= hi))
    depth = depth[idx]
    k = max(1, math.ceil(idx.size / max(1, int(points))))
    known = set(view.reg.curves.get("flags") or [])
    out = {}
    for name in curves:
        if not v.available(name):
            continue
        whole = np.asarray(v.values(name), dtype=float)
        out[name] = _thin(whole[idx], k, flag=name in known or _kind(view, name, whole) == "flag")
    return {"extent": extent, "top": float(top), "base": float(base), "samples": int(idx.size), "every": k,
            "depth": [round(float(d), 4) for d in depth[::k]], "values": out}       # depths exact: a zoomed window
