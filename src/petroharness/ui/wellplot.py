"""The interval's logs for the web UI's plot: the measured logs and Petrophys's interpretation over the interval, track
by track, with the lithology zones and each zone's means.

The curves are chosen by the curve registry's log families (resources/rules/curves.yaml) and Petrophys's output
names, never by one well's own mnemonics. Each track shows a log on its conventional display scale when nine in ten of
its values fall on that scale, else on the range of its own values (P1-P99). A curve is thinned to at most MAX_POINTS
samples for the page (a flag keeps a set sample of every window, so a thin flagged run stays visible).
"""

from __future__ import annotations

import math

import numpy as np

from petroharness.ui import logstyle
from petroharness.well.formation import zone_row

MAX_POINTS = 1500
# (track title, the curves: a registry family's first curve with data ("family:<name>"), every curve of a family with
# data, up to three ("families:<name>"), or a Petrophys output name; the scale)
TRACKS = (
    ("Gamma ray", ("family:gamma ray", "family:caliper"), "linear"),
    ("Resistivity", ("families:resistivity",), "log"),
    ("Density · neutron", ("family:density", "family:neutron"), "linear"),
    ("Sonic", ("family:sonic",), "linear"),
    ("Shale volume", ("VCL",), "linear"),
    ("Porosity", ("PHIE", "PHIT"), "linear"),
    ("Water saturation", ("SW",), "linear"),
    ("Permeability", ("PERM",), "log"),
)
# conventional display scales (left, right): by registry family, or by Petrophys's output name
SCALES = {"gamma ray": (0, 150), "caliper": (6, 16), "resistivity": (0.2, 2000), "density": (1.95, 2.95),
          "neutron": (0.45, -0.15), "sonic": (140, 40), "VCL": (0, 1), "PHIE": (0.5, 0), "PHIT": (0.5, 0),
          "SW": (1, 0), "PERM": (0.01, 10000)}
MEANS = ("VCL", "PHIE", "SW")          # each zone's mean
CUTOFF_STEP = "net_pay"                # the workflow step whose <curve>_cutoff parameters the page draws
MEDIANS = ("PERM",)                    # each zone's median (permeability spans decades)


def _round(x: float) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return float(f"{x:.5g}")


def _depth(x: float) -> float | None:
    """A depth as the page places it: to 0.0001 of the unit (a sample step can be 0.1)."""
    return None if x is None or not math.isfinite(x) else round(float(x), 4)


def _family(reg_curves: dict, name: str) -> str | None:
    for fam, members in (reg_curves.get("families") or {}).items():
        if name in members:
            return fam
    return None


def _scale(values: np.ndarray, conventional: tuple | None, log: bool) -> tuple:
    """(left, right): the conventional scale when nine in ten values fall on it, else the values' P1-P99 (the
    conventional direction kept)."""
    v = values[np.isfinite(values)]
    if log:
        v = v[v > 0]
    if not v.size:
        return conventional or ((0.1, 1000) if log else (0, 1))
    if conventional:
        lo, hi = sorted(conventional)
        if np.mean((v >= lo) & (v <= hi)) >= 0.9:
            return conventional
    lo, hi = (float(x) for x in np.percentile(v, [1, 99]))
    if hi <= lo:
        lo, hi = (lo / 2, lo * 2) if log else (lo - 0.5, hi + 0.5)
    reverse = bool(conventional) and conventional[0] > conventional[1]
    return (_round(hi), _round(lo)) if reverse else (_round(lo), _round(hi))


def _thin(values: np.ndarray, k: int, flag: bool = False) -> list:
    if k > 1:
        if flag:                                   # the window's set sample, so a thin run stays visible
            n = values.size
            starts = np.arange(0, n, k)
            values = np.array([np.nanmax(values[s:s + k]) if np.isfinite(values[s:s + k]).any() else np.nan
                               for s in starts])
        else:
            values = values[::k]
    return [_round(float(x)) for x in values]


def made(view) -> dict:
    """How the interval was interpreted and zoned, as the page says it under the plot: Petrophys's run (its dynamic
    workflow with the settings given, a context profile, an interpreter or an engine) and the steps its workflow ran;
    where the lithology came from (the LAS's own lithology log; Petrophys's mineral solver, with its step record:
    method, domain, input curves, decisions, samples solved; or shale-volume bands, with the shale-volume step's
    method); and the zone rule (layout, minimum thickness in the reporting unit, the user's zones;
    "words": "layer" where the units are lithology layers, and "lithology_words": "layer" for
    what the runs of the lithology reading are called, also under the user's zones; "interbedded": the thinner beds
    between two lithology layers are a layer too)."""
    prep = view.prep
    adj = prep.policy_adjustments or {}
    opts = adj.get("interpret") or {}
    if "engine" in adj:
        run = {"kind": "engine", "name": str(adj["engine"])[:120]}
    elif "interpreter" in adj:
        run = {"kind": "interpreter", "name": str(adj["interpreter"])[:120]}
    elif opts.get("context_profile"):
        run = {"kind": "context profile", "name": str(opts["context_profile"])}
    else:
        run = {"kind": "dynamic workflow"}
    steps = [name for name, e in (prep.steps or {}).items() if (e or {}).get("stage", "workflow") == "workflow"]
    if view.lithology_curve:
        lith = {"source": "lithology log", "curve": view.lithology_curve, "codes": len(view.code_table or {})}
    elif view.solver_curve:
        lith = {"source": "mineral solver", **view.solver_record}
    elif view.vcl_bands:
        lith = {"source": "shale-volume bands", "bands": list(view.vcl_bands),
                "method": str(((prep.steps or {}).get("vclay") or {}).get("method") or "")}
    else:
        lith = {"source": "none"}
    zones = view.policy.get("zones") or {}
    rule = {"layout": view.zone_layout, "user": bool(view.user_zones), "file": view.zones_source,
            "min_thickness": _round(float(zones.get("min_thickness_m", 0.0)) / (view.m_per_unit or 1.0)),
            **({"words": "layer"} if getattr(view, "unit_words", "zone") == "layer" else {}),
            **({"lithology_words": "layer"} if getattr(view, "lithology_words", "zone") == "layer" else {}),
            **({"interbedded": True} if getattr(view, "interbedded", False) else {})}
    return {"run": run, "steps": steps, "lithology": lith, "zone_rule": rule}


def log_families() -> set:
    """The log families and curves the page draws on a logarithmic scale."""
    return {m.split(":")[-1] for _, members, scale in TRACKS if scale == "log" for m in members}


def lithology_runs(view) -> list:
    """The lithology column: each run of one lithology, its limits half a sample step past its first and last sample."""
    from petroharness.well.formation import label_beds
    if view.labels is None:
        return []
    depth = np.asarray(view.depth, dtype=float)
    half = float(np.median(np.diff(depth))) / 2 if depth.size > 1 else 0.0
    return [{"lithology": lab, "top": _depth(depth[idx[0]] - half), "base": _depth(depth[idx[-1]] + half)}
            for lab, idx in label_beds(np.asarray(view.labels, dtype=object))]


def zone_rows(view) -> list:
    """The zones as the page lists them: the record's row (formation.zone_row: an interbedded layer with its
    lithologies' shares), thickness and samples, and the name of a zone of the user's."""
    out = []
    for z in view.zones:
        row = zone_row(z) | {"top": _depth(z.top), "base": _depth(z.base), "thickness": _depth(z.thickness),
                             "samples": len(z.indices)}
        out.append(row | ({"name": z.name} if view.user_zones else {}))     # its name is the user's, it has no lithology
    return out


def cutoffs_of(view) -> dict:
    """The net-pay step's cutoffs, by the curve each names (vcl_cutoff: VCL), as the step record holds them."""
    params = ((view.prep.steps or {}).get(CUTOFF_STEP) or {}).get("parameters") or {}
    named = {k[:-len("_cutoff")].upper(): v for k, v in params.items() if k.endswith("_cutoff")}
    return {c: float(v) for c, v in named.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool) and view.available(c)}


def payload(view) -> dict:
    """The interval's plot: depths (the reporting unit), the tracks with their curves and scales, the flags, the
    lithology column (each run of one lithology) with each lithology's look, the zones with their means (an interbedded
    layer's for each of its rock types: "rocks"), and the net-pay step's cutoffs."""
    reg = view.reg.curves
    families = reg.get("families") or {}
    prep = view.prep
    depth = np.asarray(view.depth, dtype=float)
    n = depth.size
    k = max(1, math.ceil(n / MAX_POINTS))
    measured = set(prep.input_curves)

    def has(c):
        return bool(c) and view.available(c)

    def curve(c: str, log: bool) -> dict:
        values = np.asarray(view.values(c), dtype=float)
        fam = _family(reg, c)
        got = prep.well.get(c)
        return {"name": c, "unit": prep.unit(c), "about": str(getattr(got, "description", "") or "")[:120],
                "source": "LAS" if c in measured else "Petrophys",
                "scale": _scale(values, SCALES.get(fam) or SCALES.get(c), log), "values": _thin(values, k)}

    tracks = []
    for title, members, scale in TRACKS:
        names = []
        for m in members:
            if m.startswith("family:"):
                names += [next((c for c in families.get(m[7:], []) if has(c)), None)]
            elif m.startswith("families:"):
                names += [c for c in families.get(m[9:], []) if has(c)][:3]
            else:
                names.append(m)
        names = [c for c in dict.fromkeys(names) if has(c)]
        if names:
            tracks.append({"title": title, "log": scale == "log", "curves": [curve(c, scale == "log") for c in names]})
    flags = [f | {"values": _thin(np.asarray(view.values(f["name"]), dtype=float), k, flag=True)}
             for f in logstyle.flags(view)]
    step = float(np.median(np.diff(depth))) if n > 1 else 0.0
    runs, zones = lithology_runs(view), zone_rows(view)
    for z, row in zip(view.zones, zones):
        row["stats"] = _zone_stats(view, z, flags)
        if z.rock_types:                                 # an interbedded layer: its flags, and its values by rock type
            row["stats"] = {c: v for c, v in row["stats"].items() if c not in (*MEANS, *MEDIANS)}
            row["rocks"] = [{"lithology": r.lithology, "share": _round(100 * r.n_samples / z.n_samples), "samples": r.n_samples,
                             "thickness": _depth(r.thickness), "stats": _zone_stats(view, r, flags)} for r in z.rock_types]
    base = view.interval.base if view.interval.base is not None else (float(depth[-1]) if n else None)
    return {"unit": view.report_unit, "top": _depth(float(view.interval.top)), "base": _depth(base),
            "samples": int(n), "step": _round(step * k), "depth": [_depth(float(d)) for d in depth[::k]], "tracks": tracks, "flags": flags,
            "lithology": runs, "lithology_curve": view.lithology_curve,
            "liths": logstyle.lithologies([*(r["lithology"] for r in runs), *(z["lithology"] for z in zones)]),
            "zone_bands": list(view.vcl_bands) if view.vcl_bands else None, "made": made(view),
            "zones": zones, "means": list(MEANS), "medians": list(MEDIANS), "cutoffs": cutoffs_of(view), "cutoff_step": CUTOFF_STEP}


def _zone_stats(view, z, flags: list) -> dict:
    """A zone's (or a reading's: formation.readings) means (a median for permeability) and the percent of its samples
    each flag is set on."""
    stats = {}
    for c in (*MEANS, *MEDIANS, *(f["name"] for f in flags)):
        v = view.zone_values(z, c) if view.available(c) else None
        v = v[np.isfinite(v)] if v is not None else np.array([])
        if v.size:
            stats[c] = _round(float(np.mean(v) if c in MEANS else np.median(v) if c in MEDIANS else 100.0 * np.mean(v > 0)))
    return stats

