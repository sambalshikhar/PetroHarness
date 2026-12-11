"""Formation intervals (from the tops) and their lithology zones."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field, replace
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Callable, Optional

import numpy as np
import pandas as pd

if TYPE_CHECKING:
    from petroharness.config import DataPaths

MISSING_LITHOLOGY = "NO_LITHOLOGY_DATA"
# Policy keyword (lithology.codes) for the library's built-in lithology code table, which the nomenclature workbook in
# the data paths overrides code by code. Any other value names a YAML file mapping code -> label.
LIBRARY_CODE_TABLE = "library"
# A LAS curve whose mnemonic or description says this is a lithology (or facies) log: how the lithology log is found
# when the user names none (data.lithology_curve).
LITHOLOGY_LOG = re.compile(r"LITH|FACIES", re.IGNORECASE)


def normalize_top_name(name: str) -> str:
    """'Example Fm. Top' -> 'EXAMPLE FM. TOP'."""
    return re.sub(r"\s+", " ", str(name).strip().upper())


def normalize_well(name: str) -> str:
    """'12/3-4' and '12_3-4' -> '12_3-4'."""
    return str(name).strip().replace("/", "_")


@dataclass(frozen=True)
class Interval:
    formation: str
    top: float
    base: Optional[float]          # next top of any rank; None = to the end of the log
    closed: bool = False           # base included: a formation's stated base depth, not the next top

    def contains(self, depth: np.ndarray) -> np.ndarray:
        """The samples in the interval. A depth within a unit conversion's last digits of a limit counts as on it (a
        top given in feet on a log in metres lands a float error off the sample it names once it is converted)."""
        near = lambda x: 1e-9 * max(1.0, abs(x))
        mask = depth >= self.top - near(self.top)
        if self.base is not None:
            tol = near(self.base)
            mask &= (depth <= self.base + tol) if self.closed else (depth < self.base - tol)
        return mask


@lru_cache(maxsize=4)
def _tops_table(tops_csv: str, columns: tuple, name_pattern: Optional[str] = None) -> pd.DataFrame:
    try:
        df = pd.read_csv(tops_csv)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, UnicodeDecodeError) as exc:
        said = " ".join(str(exc).split()).replace("Error tokenizing data. C error: ", "")
        raise ValueError(f"WHAT: the settings' tops table {Path(tops_csv).name} cannot be read as a table ({said}). "
                         "FIX: give every row the same columns, with a header line naming them (data.tops_columns "
                         "says which are the well, the name and the top).") from exc
    df = df.rename(columns={src: dst for dst, src in columns})
    df["well"] = df["well"].map(normalize_well)
    df["name"] = df["name"].map(normalize_top_name)
    if name_pattern:
        rx = re.compile(name_pattern)
        df = df[df["name"].map(lambda s: bool(rx.search(s)))]
    df = df.dropna(subset=["top"])
    return df[["well", "name", "top"]]


class FormationNotFound(LookupError):
    pass


def resolve_interval(well: str, formation: str, tops_csv: Path, columns: dict[str, str],
                     name_pattern: Optional[str] = None) -> Interval:
    """The named top down to the next deeper top of any rank (the benchmark's interval convention).

    `columns` maps well/name/top to the table's column names and `name_pattern` selects the top names that count
    (None keeps every top): the data paths' `tops_columns` and `top_name_pattern` (see `interval_from_tops`). Depths
    are returned as the table states them; the table records no unit (see DataPaths.tops_depth_unit)."""
    table = _tops_table(str(tops_csv), tuple(columns.items()), name_pattern)
    rows = table[table["well"] == normalize_well(well)]
    if rows.empty:
        raise FormationNotFound(f"no tops for well {well!r} in {tops_csv}")
    name = normalize_top_name(formation)
    hit = rows[rows["name"] == name]
    if hit.empty:
        known = ", ".join(sorted(rows["name"].unique()))
        raise FormationNotFound(f"top {formation!r} not found for well {well!r}; known tops: {known}")
    if len(hit) > 1:                                 # as the tops-file reader reads a name listed twice
        at = ", ".join(f"{float(t):g}" for t in sorted(hit["top"]))
        raise ValueError(f"WHAT: the settings' tops table {Path(tops_csv).name} lists {name} {len(hit)} times for well "
                         f"{well!r} (tops at {at}). WHY: a name listed more than once is not one stretch. FIX: give the "
                         "interval by its depths (--top and --base), or give each listing its own name in the table.")
    top = float(hit["top"].min())
    deeper = sorted(t for t in rows["top"].unique() if t > top)
    return Interval(formation=name, top=top, base=float(deeper[0]) if deeper else None)


def interval_from_tops(well: str, formation: str, data: "DataPaths") -> Interval:
    """`resolve_interval` with the tops table, column names and top-name pattern of the data paths (DataPaths)."""
    return resolve_interval(well, formation, data.tops_csv, data.tops_columns, data.top_name_pattern)


def cell_span(top: float, base: float, n: int) -> float:
    """The thickness of n samples from top to base (the first and last sample's depths): base - top, or under the
    cell_thickness switch n steps of regular sampling, as Petrophys counts thickness (each sample its own cell)."""
    from petroharness import options
    span = base - top
    return span * n / (n - 1) if n > 1 and options.get().cell_thickness else span


INTERBEDDED = "INTERBEDDED"        # the lithology of a layer whose beds are of two lithologies or more
ROCK_SHARE = 0.10                  # the least share of an interbedded layer's samples a lithology has to be read on its own


@dataclass(frozen=True)
class Bed:
    """A run of one lithology in an interbedded layer: its first and last sample's depths and its samples."""
    lithology: str
    top: float
    base: float
    n_samples: int


@dataclass
class Zone:
    zone_id: str          # e.g. "Z3"
    name: str             # e.g. "CROSSBEDDED SAND_GROUP_2" (lithology + run number)
    lithology: str
    top: float            # first sample depth
    base: float           # last sample depth
    n_samples: int
    indices: np.ndarray = field(repr=False)
    stated: str = ""      # the formation's lithology as its tops state it, where the lithology log reads another
    beds: tuple = ()      # an interbedded layer's beds (Bed), top to base; none for a run thicker than the minimum
    step: float = 0.0     # the sampling step, set on an interbedded layer: one sample is one step thick, not zero
    of: Optional["Zone"] = None    # the interbedded layer this is one lithology of (rock_types); None: a zone itself

    @property
    def thickness(self) -> float:
        """First to last sample; under cell_thickness, Petrophys's rule: each sample its own cell (n samples, n steps).
        One lithology of an interbedded layer: its share of the layer's."""
        if self.of is not None:
            return self.of.thickness * self.n_samples / max(self.of.n_samples, 1)
        return cell_span(self.top, self.base, self.n_samples) if self.n_samples > 1 else self.step

    @property
    def layer(self) -> "Zone":
        """The zone itself, or the interbedded layer it is one lithology of."""
        return self if self.of is None else self.of

    @property
    def shares(self) -> list:
        """An interbedded layer's lithologies, each with the share of its samples (0-1), the largest first; none for a
        run of one lithology."""
        held = Counter()
        for b in self.beds:
            held[b.lithology] += b.n_samples
        return [(lith, n / self.n_samples) for lith, n in held.most_common()]

    @property
    def rock_types(self) -> list:
        """An interbedded layer's lithologies as zones of their own, the largest first: each one's samples under the
        layer's id and its name ("L3 SILT"), for what is read off a layer's mean (readings). Those of ROCK_SHARE of
        the layer's samples or more, at least the largest; none for a zone of one lithology."""
        if len({b.lithology for b in self.beds} - {MISSING_LITHOLOGY}) < 2:
            return []
        rock = np.repeat(np.asarray([b.lithology for b in self.beds], dtype=object), [b.n_samples for b in self.beds])
        read = [lith for lith, share in self.shares if share >= ROCK_SHARE] or [self.shares[0][0]]
        return [replace(self, zone_id=f"{self.zone_id} {lith}", lithology=lith, indices=np.asarray(self.indices)[rock == lith],
                        n_samples=int((rock == lith).sum()), beds=(), of=self) for lith in read]

    def restricted(self, keep: np.ndarray, indices: np.ndarray, depth: np.ndarray) -> "Zone":
        """The zone on some of its samples: `keep` over its samples, `indices` and `depth` those of the ones kept (one
        at least); an interbedded layer keeps the beds that hold one of them."""
        beds, at = [], 0
        for b, on in zip(self.beds, np.split(np.asarray(keep, dtype=bool), np.cumsum([b.n_samples for b in self.beds])[:-1])):
            n = int(on.sum())
            if n:
                beds.append(Bed(b.lithology, round(float(depth[at]), 4), round(float(depth[at + n - 1]), 4), n))
            at += n
        return replace(self, indices=indices, n_samples=int(np.size(indices)), top=round(float(depth[0]), 4),
                       base=round(float(depth[-1]), 4), beds=tuple(beds))


def readings(zones) -> list:
    """What a value is averaged over, zone by zone: each zone, and of an interbedded layer each of its lithologies
    (Zone.rock_types). A mean over two rocks describes neither; counts, thicknesses and a flag's share add up over a
    layer's samples and stay the layer's."""
    return [r for z in zones for r in (z.rock_types or [z])]


def lithology_name(z, mix: bool = False) -> str:
    """A zone's lithology as a text names it. mix: an interbedded layer's with its shares, "INTERBEDDED (SILT 65%,
    SAND 35%)"."""
    if z.lithology.upper() == MISSING_LITHOLOGY:
        return "no lithology data"
    return f"{z.lithology} ({shares_text(z)})" if mix and z.lithology == INTERBEDDED else z.lithology


def reading_name(z) -> str:
    """What a value is read over, as a row names it: a zone by its id and lithology ("L2 SAND"), one lithology of an
    interbedded layer by its name and the layer's ("L3 SILT (in INTERBEDDED)")."""
    return f"{z.zone_id} {lithology_name(z)}" if z.of is None else f"{z.zone_id} (in {lithology_name(z.of)})"


def percent(share: float) -> str:
    """A share (0-1) in whole percent: "65%", and one that rounds to nothing "<1%"."""
    return "<1%" if 0 < share < 0.005 else f"{100 * share:.0f}%"


def shares_text(z) -> str:
    """The shares of an interbedded layer's lithologies, the largest first: "SILT 65%, SAND 35%"."""
    return ", ".join(f"{lith} {percent(s)}" for lith, s in z.shares)


def zone_row(z) -> dict:
    """A zone as a record holds it (a trace, a conversation's log, the page): {zone, lithology, top, base}, and for an
    interbedded layer its lithologies' shares in percent."""
    row = {"zone": z.zone_id, "lithology": z.lithology, "top": z.top, "base": z.base}
    return row | ({"shares": {lith: round(100 * s, 1) for lith, s in z.shares}} if z.beds else {})


@lru_cache(maxsize=4)
def lithology_names(nomenclature_xlsx: Optional[str] = None, code_column: Optional[str] = None,
                    label_column: Optional[str] = None) -> dict[int, str]:
    """Code -> label. The field nomenclature workbook wins (its `code_column` holds the numeric code, `label_column`
    the label: DataPaths.lithology_columns); the library's built-in table fills any code the workbook lacks."""
    from petrophys.evaluation.diagnostics.lithology_analysis import GROUND_TRUTH_NAMES

    names = {int(k): str(v) for k, v in GROUND_TRUTH_NAMES.items()}
    if nomenclature_xlsx and Path(nomenclature_xlsx).exists():
        sheet = pd.read_excel(nomenclature_xlsx)
        missing = [c for c in (code_column, label_column) if c is None or c not in sheet.columns]
        if missing:
            raise ValueError(f"WHAT: the lithology workbook {Path(nomenclature_xlsx).name} has no column(s) {missing} "
                             f"(it has {list(map(str, sheet.columns))}). WHY: its codes and labels decode the lithology "
                             "log. FIX: set data.lithology_columns (code, label) to the workbook's column names.")
        for code, label in zip(sheet[code_column], sheet[label_column]):
            if pd.notna(code) and pd.notna(label):
                names[int(round(float(code)))] = str(label).strip()
    return {k: re.sub(r"\s+", " ", v.upper()) for k, v in names.items()}


def lithology_table(data: "DataPaths") -> dict[int, str]:
    """The library's built-in code table overridden by the data paths' nomenclature workbook (DataPaths)."""
    workbook = data.lithology_nomenclature
    return lithology_names(str(workbook) if workbook else None, data.lithology_columns.code,
                           data.lithology_columns.label)


def decode_lithology(codes: Optional[np.ndarray], n: int, names: Optional[dict[int, str]] = None) -> np.ndarray:
    """Lithology codes -> upper-case display labels from a code table (default: the library's built-in table;
    the harness passes `lithology_table(data)` or the policy's YAML table)."""
    if codes is None:
        return np.asarray([MISSING_LITHOLOGY] * n, dtype=object)
    names = names or lithology_names()
    out = []
    for value in np.asarray(codes, dtype=float):
        label = names.get(int(round(value))) if np.isfinite(value) and value >= 0 else None
        out.append(label or MISSING_LITHOLOGY)
    return np.asarray(out, dtype=object)


def label_beds(labels: np.ndarray) -> list[tuple[str, np.ndarray]]:
    """The contiguous runs of one label, in order: (label, its sample indices)."""
    if labels.size == 0:
        return []
    cuts = np.flatnonzero(labels[1:] != labels[:-1]) + 1
    return [(str(labels[idx[0]]), idx) for idx in np.split(np.arange(labels.size), cuts)]


def segment_zones(depth: np.ndarray, labels: np.ndarray, min_zone_thickness_m: float = 2.0,
                  interbedded: bool = False) -> list[Zone]:
    """The contiguous label runs strictly thicker than the minimum, a zone each. The thinner runs between two of them
    lie in no zone, or (interbedded) together are one: an interbedded layer (interbedded_zone)."""
    counters: dict[str, int] = {}
    zones: list[Zone] = []
    thin: list = []                  # the thin runs since the last zone: (name, label, indices)

    def add(zone: Zone) -> None:
        zones.append(replace(zone, zone_id=f"Z{len(zones) + 1}"))

    def close() -> None:
        if interbedded and thin:
            k = 1 + sum(z.lithology == INTERBEDDED for z in zones)
            add(interbedded_zone(depth, thin, f"{INTERBEDDED}_GROUP_{k}"))
        thin.clear()

    for lith, idx in label_beds(labels):
        counters[lith] = counters.get(lith, 0) + 1
        name = f"{lith}_GROUP_{counters[lith]}"
        top, base = float(depth[idx[0]]), float(depth[idx[-1]])
        if not (base - top > min_zone_thickness_m):
            thin.append((name, lith, idx))
            continue
        close()
        add(Zone(zone_id="", name=name, lithology=lith, top=round(top, 4), base=round(base, 4), n_samples=int(idx.size),
                 indices=idx))
    close()
    return zones


def interbedded_zone(depth: np.ndarray, runs: list, name: str) -> Zone:
    """The thin runs between two lithology zones (or at an end of the interval) as one layer that keeps its beds. Beds
    of two lithologies or more: INTERBEDDED. Beds of one (a thin bed on its own, or one broken by samples the reading
    has no lithology for): that lithology; none at all: MISSING_LITHOLOGY."""
    idx = np.concatenate([i for _, _, i in runs])
    rocks = list(dict.fromkeys(lith for _, lith, _ in runs if lith != MISSING_LITHOLOGY))
    lith = INTERBEDDED if len(rocks) > 1 else rocks[0] if rocks else MISSING_LITHOLOGY
    d = np.asarray(depth, dtype=float)
    own = next((n for n, b, _ in runs if b == lith), name)          # a thin run's own name (SHALE_GROUP_3)
    return Zone(zone_id="", name=own, lithology=lith, top=round(float(d[idx[0]]), 4),
                base=round(float(d[idx[-1]]), 4), n_samples=int(idx.size), indices=idx,
                beds=tuple(Bed(b, round(float(d[i[0]]), 4), round(float(d[i[-1]]), 4), int(i.size)) for _, b, i in runs),
                step=round(float(np.median(np.abs(np.diff(d)))), 4) if d.size > 1 else 0.0)


def formation_zone(depth: np.ndarray, labels: np.ndarray, stated: str = None) -> list[Zone]:
    """data.zone_layout "formation": the whole interval as one zone, every sample in it, labelled by the majority
    lithology of the samples that have one (the lithology log is read sample by sample, as every curve is), else by
    the formation's lithology the data states (its tops), else MISSING_LITHOLOGY. A stated lithology the log does not
    read is kept on the zone (Zone.stated), so both readings reach the answer."""
    if depth.size == 0:
        return []
    known = [str(x) for x in labels if str(x) != MISSING_LITHOLOGY]
    said = str(stated).strip().upper() if stated and str(stated).strip() else ""
    if known:
        values, counts = np.unique(np.asarray(known, dtype=object), return_counts=True)
        lith = str(values[int(np.argmax(counts))])
    else:
        lith = said or MISSING_LITHOLOGY
    idx = np.arange(depth.size)
    return [Zone(zone_id="Z1", name=f"{lith}_GROUP_1", lithology=lith, top=round(float(depth[0]), 4),
                 base=round(float(depth[-1]), 4), n_samples=int(idx.size), indices=idx,
                 stated=said if said and said != lith.upper() else "")]


def lithology_candidates(named) -> list[str]:
    """The lithology-log mnemonics the user names (data.lithology_curve): one, a list (wells that name the log
    differently), or none."""
    names = [] if named is None else [named] if isinstance(named, str) else list(named)
    bad = [c for c in names if not isinstance(c, str) or not c.strip()]
    if bad:
        raise ValueError(f"WHAT: data.lithology_curve has entries {bad!r} that are not curve mnemonics. WHY: the "
                         "lithology log is chosen by mnemonic. FIX: give one mnemonic, a list of them, or null.")
    return names


def find_lithology_curve(curve: Callable[[str], Optional[np.ndarray]], las_curves: list[str],
                         describe: Callable[[str], str] = lambda c: "", named=None) -> Optional[str]:
    """The well's lithology log. Named (data.lithology_curve): the first of those mnemonics the well has with data.
    Not named: the LAS's own curve (las_curves: never one the workflow computed) whose mnemonic or description says it
    is a lithology or facies log (LITHOLOGY_LOG) and whose values are integer codes. None: no lithology log, and the
    zones come from the lithology Petrophys's mineral solver wrote (solver_lithology), else from shale-volume bands.
    Two such curves and none named is an error that names them.
    `curve` returns a curve's data by mnemonic (None when the well lacks it); `describe` its LAS description."""
    def has(name):
        data = curve(name)
        return data is not None and bool(np.isfinite(np.asarray(data, dtype=float)).any())

    names = lithology_candidates(named)
    if names:
        return next((c for c in names if has(c)), None)
    found = []
    for name in las_curves:
        if not (LITHOLOGY_LOG.search(name) or LITHOLOGY_LOG.search(describe(name) or "")) or not has(name):
            continue
        x = np.asarray(curve(name), dtype=float)
        x = x[np.isfinite(x) & (x >= 0)]
        if x.size and np.allclose(x, np.round(x)):
            found.append(name)
    if len(found) > 1:
        raise ValueError(f"WHAT: this LAS has several lithology logs ({', '.join(found)}). WHY: the zones come from "
                         "one. FIX: name it in data.lithology_curve.")
    return found[0] if found else None


def solver_lithology(steps: dict, well) -> Optional[dict]:
    """The lithology Petrophys's workflow solved when the well had no lithology log: its lithology step's code curve
    (the output that carries Petrophys's category labels: the mineral solver's dominant mineral per sample) with its
    code table (code -> upper-case label; Petrophys's "unknown", a sample the solver could not call, is no
    lithology), and how the step made it as its record says (method, domain, input curves, decisions, samples
    solved). None: the step wrote no such curve, or it has no value."""
    step = (steps or {}).get("lithology") or {}
    params = step.get("parameters") or {}
    if not params.get("lithology_curve_written"):
        return None
    for name in step.get("outputs") or []:
        c = well.get(name) if well is not None else None
        labels = ((getattr(getattr(c, "metadata", None), "custom", None) or {}).get("category_labels")
                  if c is not None else None)
        if not labels or not np.isfinite(np.asarray(c.data, dtype=float)).any():
            continue
        from petroharness.well.prepare import lithology_domain
        table = {int(k): (MISSING_LITHOLOGY if str(v).strip().lower() == "unknown" else str(v).upper())
                 for k, v in labels.items()}
        net_pay = ((steps or {}).get("net_pay") or {}).get("parameters") or {}
        return {"curve": name, "table": table, "method": str(step.get("method") or ""),
                "domain": str(params.get("lithology_domain") or lithology_domain(net_pay)),
                "inputs": [str(x) for x in step.get("inputs") or []],
                "decisions": [str(x) for x in step.get("decisions") or []],
                "solved": params.get("multi_mineral_solved_samples"), "samples": params.get("multi_mineral_total_samples")}
    return None


def vcl_band_labels(vcl: np.ndarray, bands=(0.3, 0.6)) -> np.ndarray:
    """Fallback labels when a well has neither a lithology log nor a solved lithology: shale-volume bands."""
    lo, hi = bands
    out = np.full(vcl.shape, MISSING_LITHOLOGY, dtype=object)
    ok = np.isfinite(vcl)
    out[ok & (vcl < lo)] = "CLEAN (VCL BAND)"
    out[ok & (vcl >= lo) & (vcl < hi)] = "SHALY (VCL BAND)"
    out[ok & (vcl >= hi)] = "SHALE-PRONE (VCL BAND)"
    return out
