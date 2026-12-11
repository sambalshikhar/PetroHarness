"""Numbers written in another unit than the record's: the factor between two units, and a text's quantities in the units
of this well's curves and depths ("1 darcy = 1000 mD", "5 m = 16.4042 ft")."""
from __future__ import annotations

import re
from typing import Optional

from petroharness import options
from petroharness.agent.map import num
from petroharness.agent.engine.base import Formation
from petroharness.well.tops import depth_unit_name

METRES = {"m": 1.0, "ft": 0.3048}

# Permeability's other units, in mD: Petrophys's unit table has no row for them.
IN_MILLIDARCY = {"d": 1000.0, "darcy": 1000.0, "darcys": 1000.0, "darcies": 1000.0, "millidarcy": 1.0, "millidarcys": 1.0,
                 "millidarcies": 1.0}

# A quantity in a question: a number and the word after it ("5 m", "5-metre", "2,500 to 2,600 ft"), or darcy in words.
# Not one: a number inside a name ("7/2-1 A"), a D written to its number ("3D"), the word "in", and a letter that names
# the next number ("a=1 m=2", "a 1 m 2").
_N = r"(?:\d{1,3}(?:,\d{3})+|\d{1,9})(?:\.\d{1,9})?|\.\d{1,9}"
_QUANTITY = re.compile(rf"(?<![\w./-])(?:(?P<first>{_N})\s*(?:-|–|to|and)\s*)?(?P<num>{_N})(?:\s*-\s*|\s*)(?P<unit>[A-Za-z][A-Za-z0-9/.]*)"
                       r"(?![\w/.]|\s*[=:]|\s+\d)|(?<![\w-])(?P<word>darcy|darcys|darcies)\b", re.I)


def metres_in(unit: str) -> Optional[float]:
    """Metres in one unit of length as written ("m", "feet"); None for a word that names none. A depth header's F is feet
    (tops.DEPTH_UNITS); after a number in a text it is Fahrenheit."""
    return None if unit.strip(" .").upper() == "F" else METRES.get(depth_unit_name(unit))


def conversion(unit: str, target: str) -> Optional[float]:
    """The factor from a written unit to a curve's or a depth's (Petrophys's conversion_factor; under the
    interval_values switch also lengths and darcies in words); None where there is none."""
    from petrophys.preprocessing.standardization.unit_converter import conversion_factor
    factor = conversion_factor(unit, target) if target else None
    if factor is not None or not options.get().interval_values:
        return factor
    if metres_in(unit) and metres_in(target):
        return metres_in(unit) / metres_in(target)
    return IN_MILLIDARCY.get(unit.strip(" .").lower()) if target.strip().lower() in ("md", "millidarcy") else None


def in_record(f: Formation, unit: str) -> tuple:
    """(factor, unit) from a written unit to the one this well's record has that quantity in: its depth unit for metres
    and feet, else the unit of the curves it converts to; (None, "") for a word that is no unit here, and for two that
    could be read in two ways: a percent (a share as often as a value in v/v) and centimetres (a bed as often as the
    hole's size, in inches)."""
    metres = metres_in(unit)
    if metres is not None:
        return metres / metres_in(f.inv.depth_unit), f.inv.depth_unit
    if unit.lower() in ("percent", "pct"):
        return None, ""
    units = dict.fromkeys(c.unit for c in f.inv.curves.values() if c.unit and c.unit.lower() != "in")
    found = [(k, u) for u in units for k in [conversion(unit, u)] if k is not None]
    return min(found, key=lambda x: x[0] != 1.0, default=(None, ""))          # a curve in that very unit first


def restated(f: Formation, text: str) -> list:
    """The quantities of a text written in another unit than this well's record has them in, each with its value in the
    record's: "1 darcy = 1000 mD". Those already in the record's unit are left out."""
    out = []
    for m in _QUANTITY.finditer(str(text or "")):
        unit = m["unit"].rstrip(".") if m["unit"] else "darcy"
        if unit.lower() == "in" or (unit.lower() == "d" and not re.search(r"\sD$", m[0].rstrip("."))):
            continue
        factor, own = in_record(f, unit)
        if factor is None or abs(factor - 1.0) < 1e-9:
            continue
        numbers = [m["first"], m["num"]] if m["first"] else [m["num"] or "1"]
        value = lambda n: num(float(n.replace(",", "")) * factor)
        out.append(f"{'-'.join(numbers)} {unit} = {'-'.join(map(value, numbers))} {own}")
    return list(dict.fromkeys(out))
