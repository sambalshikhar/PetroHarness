"""What the formation's units are called, in every text that names them.

The unit of analysis is the zones in force: the user's zones (a zones file), the formation as one zone (the
"formation" layout), or, when neither is given, the runs of the lithology reading thicker than the zone minimum (a
lithology log, the lithology Petrophys's mineral solver wrote, or shale-volume bands). Zones come from geology; those
runs do not: they are called lithology layers, with ids L1, L2, ..., on every question; the user's zones and the
formation's one zone are zones (Z1, Z2, ...).

    W = words.of(view)        # the view's words (FormationView.unit_words)
    f"{W.one} {z.zone_id}"    # "zone Z3" | "layer L3"
"""
from __future__ import annotations

import re
from dataclasses import dataclass, replace
from functools import lru_cache


@dataclass(frozen=True)
class Words:
    one: str              # a unit: "zone" | "layer"
    many: str             # "zones" | "layers"
    prefix: str           # its id's letter: "Z" | "L"
    kind: str             # what the units are, named once where they are listed: "zones" | "lithology layers"

    @property
    def One(self) -> str:
        return self.one.capitalize()

    @property
    def Many(self) -> str:
        return self.many.capitalize()

    @property
    def between(self) -> str:
        """Where a sample outside every unit lies: "between zones" | "between layers"."""
        return f"between {self.many}"

    @property
    def outside(self) -> str:
        """"outside any zone" | "outside any layer"."""
        return f"outside any {self.one}"

    @property
    def zoned(self) -> str:
        """The units' samples or thickness, as an adjective: "zoned" | "layered"."""
        return "zoned" if self.one == "zone" else "layered"

    def id(self, n: int) -> str:
        return f"{self.prefix}{int(n)}"

    def ids(self, text: str) -> list[str]:
        """The unit ids a text names ("Z3", "L3"), in order, each once."""
        return list(dict.fromkeys(m.group(0) for m in id_re(self.prefix).finditer(text)))

    def number(self, uid: str) -> int:
        """The number of a unit id ("L3" -> 3); -1 for anything else."""
        return int(uid[1:]) if is_id(uid, self.prefix) else -1

    def read(self, readings) -> "Words":
        """The words for a count or a list of readings (formation.readings): "3 of 12 layers", and with one lithology
        of an interbedded layer among them "3 of 14 layers and rock types"."""
        if not any(getattr(r, "of", None) is not None for r in readings):
            return self
        return replace(self, many=f"{self.many} and rock types")


ZONES = Words("zone", "zones", "Z", "zones")
LAYERS = Words("layer", "layers", "L", "lithology layers")


def by_prefix(prefix: str = "Z") -> Words:
    """The words whose ids start with `prefix`."""
    return LAYERS if prefix == LAYERS.prefix else ZONES


def of(view) -> Words:
    """The words of a view (FormationView.unit_words "zone" | "layer"); zones for anything without one."""
    return LAYERS if getattr(view, "unit_words", "zone") == "layer" else ZONES


# What say() leaves as written: the user's own zones, geological zones, the zones argument and tool names
_KEEP = re.compile(r"\b(?:your|the user's|user)\s+zones?\b|\bzones?\s+file\b|\b(?:tool|call|lookup)'s zones\b|"
                   r"\b(?i:flushed|invaded|uninvaded|invasion|transition|flow|contact|"
                   r"pay|water|oil|gas|hydrocarbon|bearing|fault|fracture|damaged)[\s-]+zones?\b|\"zones?\"|\w+_zones?\b|\bzones?_\w+|\{\{?\w+\}?\}")
_SAY = ((re.compile(r"\bZones\b"), "Layers"), (re.compile(r"\bZone\b"), "Layer"), (re.compile(r"\bzones\b"), "layers"),
        (re.compile(r"\bzone\b"), "layer"), (re.compile(r"\bzoned\b"), "layered"),
        (re.compile(r"\bZONES\b"), "LAYERS"), (re.compile(r"\bZONE\b"), "LAYER"),
        (re.compile(r"(?<![A-Za-z0-9_])Z(\d+)(?![A-Za-z0-9_])"), r"L\1"))


def say(text: str, W: Words = ZONES) -> str:
    """A text of the harness's own (a prompt, a tool's description; never data) in the units' words: unchanged for
    zones; for lithology layers, zone -> layer and Z3 -> L3, leaving the user's zones, geological zones (flushed,
    transition, pay ...), the "zones" argument and names with underscores (zone_stats) as written."""
    if W is not LAYERS or not text:
        return text
    kept: list[str] = []

    def hold(m):
        kept.append(m.group(0))
        return f"\x00{len(kept) - 1}\x00"
    out = _KEEP.sub(hold, text)
    for pat, rep in _SAY:
        out = pat.sub(rep, out)
    return re.sub(r"\x00(\d+)\x00", lambda m: kept[int(m.group(1))], out)


@lru_cache(maxsize=None)
def id_re(prefix: str = "Z") -> re.Pattern:
    """A unit id standing alone ("Z3", not "XZ3" or "Z3_A")."""
    return re.compile(rf"(?<![A-Za-z0-9_]){prefix}\d+(?![A-Za-z0-9_])")


def is_id(text: str, prefix: str = "Z") -> bool:
    return bool(re.fullmatch(rf"{prefix}\d+", str(text)))
