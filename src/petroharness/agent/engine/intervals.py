"""Intervals: where a condition holds, sample by sample, as stretches of depth (`find`), what each one's own values are
(`columns`, `said`), in which order they are read (`ordered`), and a length the caller writes (`length`)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Optional

import numpy as np

from petroharness.agent.engine.base import Formation, ToolError
from petroharness.agent.engine.conditions import restricted
from petroharness.agent.engine.curves import LIMIT_SHARE, curve, kind, same_as
from petroharness.agent.engine.units import metres_in
from petroharness.agent.map import num
from petroharness.well import summary as S
from petroharness.well.words import of as words_of


@dataclass(frozen=True)
class Interval:
    """A stretch where a condition holds: its first and last samples, and in `samples` those where it holds (all of
    them, unless it was joined across short gaps)."""
    first: int
    last: int
    samples: np.ndarray
    top: float
    base: float
    thickness: float              # of its samples, the whole interval's convention: the gross x their share
    span: float                   # of its first to its last sample, gaps included, the same convention
    parts: int                    # the stretches joined in it
    units: tuple                  # the ids of the units it touches, top to base
    outside: str = ""             # "outside any layer" where a sample of it lies in none

    @property
    def n(self) -> int:
        return int(self.samples.size)

    def where(self, short: bool = False) -> str:
        """The units it touches: "L3, L4 and outside any layer"; short: a run of ids as a range ("L38-L370")."""
        names = S.zone_ids(list(self.units)) if short else ", ".join(self.units)
        return " and ".join(x for x in (names, self.outside) if x)


def find(f: Formation, mask: np.ndarray, gap: float = 0.0) -> list:
    """The stretches of consecutive samples where `mask` is set, top to base, uncut by the units' boundaries; two with at
    most `gap` (a thickness) of other samples between them are one."""
    d = f.depth
    idx = np.flatnonzero(mask)
    if not idx.size:
        return []
    per = f.inv.gross / max(d.size, 1)                          # one sample's thickness
    away = np.diff(idx) - 1                                     # the other samples between two that hold
    cuts = np.flatnonzero((away > 0) & (away * per > gap + 1e-9))
    unit_of = np.full(d.size, -1)
    for k, z in enumerate(f.view.zones):
        unit_of[np.asarray(z.indices)] = k
    word = "row" if getattr(f.view, "selection", None) else words_of(f.view).one
    out = []
    for group in np.split(idx, cuts + 1):
        a, b = int(group[0]), int(group[-1])
        touched = unit_of[group]
        units = tuple(f.view.zones[k].zone_id for k in dict.fromkeys(touched.tolist()) if k >= 0)
        out.append(Interval(a, b, group, float(d[a]), float(d[b]), per * group.size, per * (b - a + 1),
                            1 + int((np.diff(group) > 1).sum()), units, f"outside any {word}" if (touched < 0).any() else ""))
    return out


# --- each interval's own values --------------------------------------------------------------------------------------

#: The reservoir properties an interval is read by, each with its statistic (permeability's few high samples carry its
#: mean, and its clip at 0 hides that shape from well.summary.log_shaped), and the flags, where the record holds them;
#: the curves the condition names (and the one the list is ordered by) come before them.
PROPERTIES = {"PHIE": "mean", "SW": "mean", "PERM": "median"}
FLAGS = ("NET_PAY", "BAD_HOLE")


@dataclass(frozen=True)
class Column:
    """One curve of an interval's line: its mean, or its median (permeability; a curve whose values are log-shaped:
    well.summary); for a flag, the thickness where it is set."""
    curve: str
    how: str                      # "mean" | "median" | "set"
    values: np.ndarray
    unit: str = ""
    bound: Optional[np.ndarray] = None       # the samples held at a limit of the curve (FormationView.at_bound)

    @property
    def head(self) -> str:
        return f"{self.curve} {self.how}" + (f" [{self.unit}]" if self.unit else "")

    def value(self, f: Formation, it: Interval) -> float:
        x = self.values[it.samples]
        x = x[np.isfinite(x)]
        if not x.size:
            return float("nan")
        if self.how == "set":
            return it.thickness * float((x > 0.5).sum()) / max(it.n, 1)
        return float(np.median(x) if self.how == "median" else np.mean(x))


def named(f: Formation, condition) -> list:
    """The curves a condition names, in its order."""
    words = [w.upper() for w in re.findall(r"[A-Za-z][A-Za-z0-9_]*", str(condition or ""))]
    return [w for w in dict.fromkeys(words) if w in f.inv.curves]


def columns(f: Formation, mask: np.ndarray, first=()) -> list:
    """The curves each interval's line shows: those in `first`, the reservoir properties (the core-calibrated twin where
    the record holds one) and the flags. A flag set at every sample of `mask` says nothing of one interval: left out,
    as are class codes and a second curve of the same values."""
    from petroharness.agent.inventory import calibrated_twins
    twins = calibrated_twins(f.inv)
    how = {name: stat for c, stat in PROPERTIES.items() for name in (c, twins.get(c, c))}
    wanted = list(first) + [twins.get(c, c) for c in PROPERTIES] + list(FLAGS)
    out = []
    for c in dict.fromkeys(wanted):
        what = kind(f, c).kind if c in f.inv.curves else "classes"
        if what == "classes" or set(same_as(f, c)) & {k.curve for k in out}:
            continue
        x = restricted(f, c, None)                             # a flag not computed somewhere: no value there
        if f.view.is_flag(c) or what == "flag":
            if not (x[mask] > 0.5).all():
                out.append(Column(c, "set", x))
        elif np.isfinite(x).any():
            stat = how.get(c) or ("median" if S.log_shaped(x) else "mean")
            out.append(Column(c, stat, x, f.inv.curves[c].unit or "", f.view.at_bound(c)))
    return out


def said(f: Formation, row, cols: list, it: Interval) -> str:
    """An interval's values, the numbers written into `row` (an engine.Out): "PHIE 0.28, PERM 2048 (at its limit 10000 in
    31% of it), BAD_HOLE none"."""
    u, parts = f.inv.depth_unit, []
    for c in cols:
        x = c.values[it.samples]
        ok = np.isfinite(x)
        if not ok.any():
            parts.append(f"{c.curve} no value")
            continue
        v = c.value(f, it)
        if c.how == "set":
            parts.append(f"{c.curve} {row.v(v)} {u} ({row.pct(100 * float((x[ok] > 0.5).sum()) / it.n)})" if v else f"{c.curve} none")
            continue
        notes = [] if ok.all() else [f"{row.i(ok.sum())} of {row.i(it.n)} samples"]
        held = x[ok & c.bound[it.samples]] if c.bound is not None else x[:0]
        if held.size >= LIMIT_SHARE * it.n and it.n > 1:
            at, count = np.unique(held, return_counts=True)
            k = int(np.argmax(count))
            notes.append(f"at its limit {row.v(at[k])} in {row.pct(100 * count[k] / it.n)} of it")
        parts.append(f"{c.curve} {row.v(v)}" + (f" ({'; '.join(notes)})" if notes else ""))
    return ", ".join(parts)


# --- the order a list is read in ----------------------------------------------------------------------------------------

_THICKNESS = ("thickness", "thick", "thickest", "thinnest", "length", "longest", "size")
_DEPTH = ("depth", "top", "base", "shallowest", "deepest")
_UP = ("asc", "ascending", "low", "lowest", "least", "small", "smallest", "thin", "thinnest", "shallow", "shallowest", "top",
       "increasing", "up")
_DOWN = ("desc", "descending", "high", "highest", "most", "large", "largest", "thick", "thickest", "deep", "deepest", "base",
         "bottom", "decreasing", "down")


@dataclass(frozen=True)
class Order:
    """What a list of intervals is ordered by: "thickness", "depth" or a curve, rising or falling."""
    by: str = "thickness"
    rising: bool = False

    @property
    def said(self) -> str:
        if self.by == "thickness":
            return "thinnest first" if self.rising else "thickest first"
        if self.by == "depth":
            return "top to base" if self.rising else "base to top"
        return f"by {self.by}, {'lowest' if self.rising else 'highest'} first"


def _quoted(v) -> str:
    """What a call gave, as a refusal names it, cut short."""
    said = repr(v)
    return said if len(said) <= 60 else said[:60] + "..."


def _direction(text) -> Optional[bool]:
    """True for rising ("asc", "low to high", "top to base"), False for falling, None where the words name neither."""
    words = re.findall(r"[a-z]+", str(text or "").lower())
    return next((w in _UP for w in words if w in _UP or w in _DOWN), None)


def order(f: Formation, sort=None, direction=None) -> Order:
    """The order a call asks for: `sort` is "thickness" (the default), "depth" or a curve's name, also with its direction
    ("SW low to high", "-PERM"); `direction` the same words on their own."""
    rising = _direction(direction)
    if direction is not None and rising is None:
        raise ToolError(f"order {_quoted(direction)} names no direction; give \"high to low\" or \"low to high\"")
    text = str(sort if sort is not None else "thickness").strip()
    first, _, rest = text.lstrip("-+").strip().partition(" ")
    if rising is None:
        rising = _direction(rest) if rest else (False if text.startswith("-") else None)
    word = first.lower()
    if word in _THICKNESS:
        return Order("thickness", word == "thinnest" if rising is None else rising)
    if word in _DEPTH:
        return Order("depth", word != "deepest" if rising is None else rising)
    try:
        name = curve(f, first[:60])
    except ToolError as e:
        raise ToolError(f"sort {_quoted(text)} is neither \"thickness\", \"depth\" nor one curve ({e})") from None
    if kind(f, name).kind == "classes":
        raise ToolError(f"sort {name}: its values are class codes, which have no order; sort by \"thickness\", \"depth\" or a "
                        "measured or computed curve")
    return Order(name, bool(rising))


def ordered(f: Formation, found: list, by: Order, cols: list) -> list:
    """The intervals in that order: one whose curve has no value last, equal ones top to base. (A flag set at every sample
    has no column of its own: its thickness is the interval's.)"""
    col = next((c for c in cols if c.curve == by.by), None)
    sign = 1.0 if by.rising else -1.0

    def key(it: Interval) -> tuple:
        v = it.top if by.by == "depth" else it.thickness if col is None else col.value(f, it)
        return (0, sign * round(v, 9), it.top) if np.isfinite(v) else (1, 0.0, it.top)
    return sorted(found, key=key)


# --- a length as the caller writes it ------------------------------------------------------------------------------------

_LENGTH = re.compile(r"^\s*([-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)\s*([A-Za-z]*)\.?\s*$")


def length(f: Formation, name: str, v) -> Optional[float]:
    """A thickness argument in the reporting unit: a number, or a number with its unit ("5 m", "16 ft"), converted."""
    if v is None:
        return None
    m = _LENGTH.match(str(v)) if not isinstance(v, bool) else None
    factor = metres_in(m.group(2)) if m else None
    u = f.inv.depth_unit
    if m is None or (m.group(2) and factor is None):
        raise ToolError(f"{name} must be a thickness such as 5 (in {u}), \"5 m\" or \"16 ft\", not {_quoted(v)}")
    x = float(m.group(1)) * (factor / f.view.m_per_unit if m.group(2) else 1.0)
    if not np.isfinite(x) or x < 0:
        raise ToolError(f"{name} must be a thickness of at least 0, not {_quoted(v)}")
    return float(num(x)) if m.group(2) else x
