"""The switches under test. A switch exists only while an A/B needs it: it defaults off, and once measured it becomes
the default (its branch deleted) or goes. Every trace records the options in force.

tight_numbers stays off because its check on a number tied to a curve or zone flags numbers the results show.
cell_thickness stays off because a thickness of n sample steps does not equal the base minus the top a reader computes
from the depths written beside it. A run that wants the full investigation for every question asks for it
(`--investigate`, `direct=False`): that is a setting of the run, not a switch.

A switch can be on for a question on the user's own well (a LAS file and a question: the page, `petroharness ask`) while
benchmark questions keep it off until it is measured: its `own_well` setting, in force inside `options.own_well()`.

    PETROHARNESS_SET="name=true,other=a+b"     overrides the defaults for one run (either mode)
    options.get()                              the options in force
    with options.own_well(): ...               a question on the user's own well (interval.check, ask, a conversation)
    with options.use(name=True): ...           tests
"""
from __future__ import annotations

import os
import re
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import asdict, dataclass, field, fields, replace

ENV = "PETROHARNESS_SET"


def _switch(on: str, off: str, own_well: bool = False):
    """A switch under test, off by default: what it does on, and what happens off (today). own_well: its setting for a
    question on the user's own well (benchmark questions keep the default, off)."""
    return field(default=False, metadata={"on": on, "off": off, "own_well": own_well})


@dataclass(frozen=True)
class Options:
    """One field per switch under test (bool, or str for a list of names joined by '+'), each off by default; the
    table in docs/reference/EXTENDING.md is generated from these fields."""
    tight_numbers: bool = _switch(
        "a mean is worked out only from three values or more, a small whole number with a unit is checked, and a "
        "number tied to a curve or zone is read only from a line naming one of them",
        "a midpoint of two passes whatever the mean; 'net pay 12 m' is never checked; 'Z3 SW 0.45' passes on any 0.45")
    cell_thickness: bool = _switch(
        "n regularly spaced samples are n steps thick (Petrophys's cells): a zone, a count of samples, the interval",
        "first to last sample: one sample step less than Petrophys's gross for the same interval")
    every_sample: bool = _switch(
        "every sample of the interval is classified: the samples outside the zones take their class from one more run "
        "of each analyzer, over the whole interval, and the sections and class views give them as class shares and "
        "depth runs 'between zones'",
        "the analyzers classify the zones' samples only: a sample outside every zone has no class", own_well=True)
    layer_words: bool = _switch(
        "the units that are runs of the lithology reading (a lithology log, the solved lithology, shale-volume bands) "
        "are lithology layers, L1, L2, ..., in every text; the user's zones and a formation's one zone stay zones",
        "every unit is a zone, Z1, Z2, ..., whatever it comes from", own_well=True)


def parse(text: str, base: "Options | None" = None) -> Options:
    """'name=true' -> Options (over `base`, else the defaults); an unknown name, or a value of the wrong kind,
    raises."""
    kinds = {f.name: f.type for f in fields(Options)}
    kw = {}
    for part in [p.strip() for p in (text or "").split(",") if p.strip()]:
        key, _, value = part.partition("=")
        key, value = key.strip(), value.strip().lower()
        if key not in kinds:
            raise ValueError(f"{ENV}: no option {key!r}; options: {', '.join(sorted(kinds)) or 'none'}")
        if kinds[key] in (str, "str"):                 # a list of names joined by '+'
            if value and not re.fullmatch(r"[a-z_]+(?:\+[a-z_]+)*", value):
                raise ValueError(f"{ENV}: {key} takes names joined by '+', not {value!r}")
            kw[key] = value
            continue
        if value not in ("true", "false", "1", "0", "on", "off"):
            raise ValueError(f"{ENV}: {key} takes true or false, not {value!r}")
        kw[key] = value in ("true", "1", "on")
    return replace(base, **kw) if base is not None else Options(**kw)


_override = None
_OWN_WELL: ContextVar[bool] = ContextVar("petroharness_own_well", default=False)


def defaults(own: bool) -> Options:
    """The options before PETROHARNESS_SET: every switch off, or (own) each at its own_well setting."""
    return Options(**{f.name: f.metadata.get("own_well", False) for f in fields(Options)}) if own else Options()


def get() -> Options:
    return _override if _override is not None else parse(os.environ.get(ENV, ""), defaults(_OWN_WELL.get()))


@contextmanager
def own_well():
    """Inside: a question on the user's own well, each switch at its own_well setting (PETROHARNESS_SET still
    overrides). Benchmark questions run outside it."""
    token = _OWN_WELL.set(True)
    try:
        yield
    finally:
        _OWN_WELL.reset(token)


def as_dict() -> dict:
    return asdict(get())


@contextmanager
def use(**kw):
    global _override
    before, _override = _override, replace(get(), **kw)
    try:
        yield _override
    finally:
        _override = before
