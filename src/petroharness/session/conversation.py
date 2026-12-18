"""A conversation on one interval of one well (the package docstring). The well is prepared once; every question runs
the question graph on the same session, so the ledger and its ids go on and a later question reads what earlier ones
opened. Each question runs through the session graph (petroharness.session.graph). The session folder:

    log.jsonl              the events: session_start, setup, record, question, result, display, figure, turn_end,
                           settings, session_resume (session/log.py)
    blobs/                 the texts the events name (results as shown, answers), each once, by SHA-256
    overview.png           the interval's log display by Petrophys, drawn when the conversation starts
    turns/NN/answer.md     question NN's answer with its header
    turns/NN/trace.json    its full trace
    turns/NN/tape.jsonl    its model requests and replies (petroharness.tape)
    .cache/                the interpreted well (a conversation started from a LAS file)

Two ways in. `Conversation.start` takes a LAS file and an interval, as petroharness.ask does, and `ask` takes each
question as text. `Conversation.on_tasks` runs prepared tasks (petroharness.tasks.Task, the batch runner's unit) with
`ask_task`: the questions of one well and interval from a question file, under the data settings in force.

Resuming rebuilds the session from the log: the well is prepared again (from the cache) and every recorded result is
opened again in order, which must give the same ids and texts (a difference is logged with the resume event).

Changing a setting (`adopt`, docs/SESSIONS.md): the user's interpretation settings from the next question on. The well
is interpreted again under them, the ledger goes on, and what was opened before is marked as resting on the earlier
settings; the change is a settings event in the log, replayed in its place when the conversation is resumed.
"""
from __future__ import annotations

import contextlib
import hashlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from petroharness import ask as A
from petroharness import interval as I
from petroharness.session.earlier import block, picked
from petroharness.session.log import SessionLog

# what a conversation on a LAS file is started with, kept in the log so it can be resumed (the model endpoint is not:
# it can change)
INPUTS = I.Inputs.keys() + ("model", "model_card", "max_steps", "figures", "direct")


@dataclass
class Turn:
    """One answered question of a conversation."""
    number: int
    question: str
    answer: str
    status: str                   # ok, unresolved_numbers, ask_user (a question back), reply or outside (in words,
    #                               nothing computed), stopped (by its user: no answer), error: ...
    trace: dict
    folder: Path                  # turns/NN (answer.md, trace.json, tape.jsonl, figures/)
    figures: list = field(default_factory=list)   # the figures drawn for it (petroharness.figures): caption, file
    basis: list = field(default_factory=list)     # the steps and parameters it rests on (petroharness.basis)

    @property
    def ok(self) -> bool:
        return not unanswered(self.status)

    @property
    def choices(self) -> list:
        """What the user may pick next, each {label, question, scope?}: the answers to a question put back, or the
        questions a reply in words offers."""
        return [c for c in self.trace.get("ask_choices") or [] if isinstance(c, dict) and c.get("question")]

    @property
    def stopped(self) -> bool:
        return self.status == "stopped"


def unanswered(status) -> bool:
    """A question with no answer to go on from: one that failed, or one its user stopped."""
    return str(status or "").startswith("error") or status == "stopped"


def _recorded(folder: Path, started: dict) -> dict:
    """The switches a saved conversation's questions were answered under: its start's record, else (one started by a
    version before that was kept) its first question's trace; a switch neither names is off."""
    if started.get("options") is not None:
        return started["options"]
    for path in sorted((Path(folder) / "turns").glob("*/trace.json")):
        try:
            return json.loads(path.read_text(encoding="utf-8")).get("options") or {}
        except (OSError, ValueError):
            continue
    return {}


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode()).hexdigest()


class Conversation:
    def __init__(self, folder: Path, key: str, *, prepared: I.Prepared | None = None, inputs: dict | None = None,
                 llm_factory: Callable | None = None, writer: str = "open", fmt: str = "profile",
                 max_steps: int | None = None, figures: bool = False, depth: bool = True):
        self.folder, self.key, self.p, self.inputs = Path(folder), key, prepared, dict(inputs or {})
        self.llm_factory, self.writer, self.fmt, self.max_steps = llm_factory, writer, fmt, max_steps
        # whether the model first says if a question is direct (the direct route, docs/GRAPH.md); False: every
        # question gets the investigation (--investigate, direct=False)
        self.depth = bool(depth)
        self.figures = figures            # draw an answer's figures (petroharness.figures); never for a benchmark run
        self.log = SessionLog(self.folder)
        # the well's record as last kept in the log (evidence.record.snapshot; a new one is logged when it changes)
        self.record_sha = (self.log.events("record") or [{}])[-1].get("sha256")
        self.setup = None                 # what this process answers under (core.setup), set by the first question
        self.turns: list = []             # one record per question asked (the log's turn_end events)
        self.live = None                  # the session the questions run on (petroharness.agent.state.Session)
        self.on_view = None               # called with the interval's view when the well is interpreted (the UI's plot)
        self._scope = None                # the user's /scope and /frame, waiting for the next question (Task.scope, .frame)
        self._frame = None
        self.place = ""                   # where it is held, "page" or "terminal": what the desk says of using it (agent.desk)

    # --- opening ------------------------------------------------------------------------------------------------------
    @classmethod
    def start(cls, las, folder, *, formation: str | None = None, tops=None, top: float | None = None,
              base: float | None = None, depth_unit: str | None = None, lithology_curve: str | None = None,
              formation_lithology: str | None = None, profile: str | None = None, settings=None,
              skills: str | None = None, model_url: str | None = None, model: str | None = None,
              model_card: str | None = None, max_steps: int | None = None, llm_factory: Callable | None = None,
              on_view: Callable | None = None, figures: bool = True, direct: bool = True,
              interpretation: dict | None = None, field_notes=None, zones=None,
              zones_sheet: str | None = None) -> Conversation:
        """A new conversation about one interval of a LAS file, kept in `folder` (the arguments are ask()'s). The
        interval is checked and the well interpreted here, before any question. `figures`: draw each answer's
        figures (one more model call per answer chooses them). `direct`: the model first says whether a question is
        direct (a short route and a short answer) or needs an investigation; False: always an investigation.
        `field_notes`: a field notes file (petroharness.well.notes): its settings are in force from the start under
        `interpretation`'s, its notes reach the model with every question; the log keeps what the file held."""
        folder = cls._new(folder)
        las = Path(las).expanduser().resolve()
        if not las.is_file():
            raise FileNotFoundError(f"WHAT: no LAS file at {las}. FIX: give the path of the well's LAS file.")
        read = I.Inputs(field_notes=field_notes, interpretation=interpretation).loaded()
        notes, interpretation = read.field_notes, read.interpretation
        given = {"formation": formation, "tops": tops, "top": top, "base": base, "depth_unit": depth_unit,
                 "lithology_curve": lithology_curve, "formation_lithology": formation_lithology, "profile": profile,
                 "settings": settings, "skills": skills, "model": model, "model_card": model_card,
                 "max_steps": max_steps, "figures": figures, "direct": direct,
                 **({"zones": str(Path(zones).expanduser().resolve())} if zones else {}),
                 **({"zones_sheet": zones_sheet} if zones_sheet else {}),
                 **({"interpretation": dict(interpretation)} if interpretation else {}),
                 **({"field_notes": notes} if notes else {})}
        inputs = {k: (str(v) if isinstance(v, Path) else v) for k, v in given.items()}
        c = cls._open(folder, las, inputs, model_url, llm_factory, on_view)
        c.p.switches = c._options()                   # the conversation's, whatever a later version's defaults are
        from petroharness.cli import COMMIT
        from petroharness.well.prepare import library_identity
        c.log.append("session_start", mode="las", las=str(las),
                     las_sha256=hashlib.sha256(las.read_bytes()).hexdigest(), inputs=inputs, interval=c.p.used,
                     lithology=c.p.litho,
                     zones=c._zone_rows(), options=c._options(), model=A._model_label(c.key),
                     petrophys=library_identity(), harness=COMMIT)
        return c

    @classmethod
    def on_tasks(cls, folder, key: str, *, llm_factory: Callable | None = None, writer: str = "open",
                 fmt: str = "profile", max_steps: int | None = None, figures: bool = False,
                 direct: bool = True) -> Conversation:
        """A new conversation whose questions are prepared tasks of one well and interval (`ask_task`), run under the
        data settings in force (the batch runner's: PETROHARNESS_DATA). `key`: the model registry key. `direct`:
        start()'s."""
        from petroharness.cli import COMMIT
        from petroharness.well.prepare import library_identity
        c = cls(cls._new(folder), key, llm_factory=llm_factory, writer=writer, fmt=fmt, max_steps=max_steps,
                figures=figures, depth=direct)
        c.log.append("session_start", mode="tasks", model=key, writer=writer, fmt=fmt, max_steps=max_steps,
                     figures=figures, direct=bool(direct),
                     petrophys=library_identity(), harness=COMMIT)
        return c

    @staticmethod
    def _new(folder) -> Path:
        folder = Path(folder).expanduser().resolve()
        if (folder / "log.jsonl").exists():
            raise ValueError(f"WHAT: a conversation already lives in {folder}. FIX: resume it (Conversation.resume, "
                             "petroharness chat --resume), or give another folder.")
        return folder

    @classmethod
    def resume(cls, folder, *, model_url: str | None = None, key: str | None = None,
               llm_factory: Callable | None = None, on_view: Callable | None = None,
               direct: bool | None = None) -> Conversation:
        """The conversation kept in `folder`, ready for its next question: the well prepared again and the ledger
        rebuilt from the log. `key`: the model registry key of a conversation on tasks (default: the one it started
        with). `direct`: start()'s, for the questions from here on (default: as the conversation was started)."""
        folder = Path(folder).expanduser().resolve()
        started = SessionLog(folder).events("session_start") if (folder / "log.jsonl").exists() else []
        if not started:
            raise ValueError(f"WHAT: no conversation in {folder}. FIX: give the folder a conversation was started in, "
                             "or start one (Conversation.start, petroharness chat --las ...).")
        s0 = started[0]
        if s0.get("mode") == "tasks":
            c = cls(folder, key or s0["model"], llm_factory=llm_factory, writer=s0.get("writer", "open"),
                    fmt=s0.get("fmt", "profile"), max_steps=s0.get("max_steps"), figures=bool(s0.get("figures")),
                    depth=bool(s0.get("direct", True)))
            if direct is not None:
                c.depth = bool(direct)
        else:
            c = cls._open(folder, Path(s0["las"]), s0["inputs"], model_url, llm_factory, on_view, _recorded(folder, s0))
            if direct is not None:
                c.depth = bool(direct)
        c.turns = [{k: v for k, v in e.items() if k not in ("seq", "time", "type")} for e in c.log.events("turn_end")]
        differences = c._rebuild()
        c.log.append("session_resume", questions=len(c.turns), results=len(c.live.ledger.items) if c.live else 0,
                     differences=differences)
        return c

    @staticmethod
    def _prepared(las: Path, key: str, folder: Path, inputs: dict, on_view, switches: dict | None = None) -> I.Prepared:
        """The well interpreted and the interval checked under `inputs` (the conversation's, settings included) and
        its switches (None: a new conversation's)."""
        p = I.prepare(las, key, I.Inputs.of(inputs), cache=folder / ".cache", switches=switches)
        I.check(p, I.task_for(p, "(the interval)")[0], on_view)
        return p

    @classmethod
    def _open(cls, folder: Path, las: Path, inputs: dict, model_url, llm_factory, on_view,
              switches: dict | None = None) -> Conversation:
        key = A._model_key(model_url, llm_factory, inputs.get("model"), inputs.get("model_card"))
        p = cls._prepared(las, key, folder, inputs, on_view, switches)
        c = cls(folder, key, prepared=p, inputs=inputs, llm_factory=llm_factory, max_steps=inputs.get("max_steps"),
                figures=bool(inputs.get("figures", True)), depth=bool(inputs.get("direct", True)))
        c.on_view = on_view
        return c

    # --- settings -----------------------------------------------------------------------------------------------------
    @property
    def settings(self) -> dict:
        """The interpretation settings in force: the field notes' and start()'s `interpretation`, as changed since
        with adopt."""
        return dict(self.inputs.get("interpretation") or {})

    def sources(self) -> dict:
        """{setting in force: "field notes" | "user"}: where each setting in force comes from."""
        from petroharness.well.notes import sources
        changed = {x["key"] for e in self.changes() for x in e["changes"]}
        return sources(self.settings, self.inputs.get("field_notes"), changed)

    def set_scope(self, scope, by: str = "user", chosen: bool = False) -> list:
        """The stretches the user sets for the next questions (/scope): a list of units, depth ranges, the user's zones or
        "the whole well" (agent.selection), [] for the interval. It reaches the next question's start (Task.scope), is
        checked there as a selection (one that cannot be used is said to the model and left out), stays in force
        while the questions restate it, and is logged with who asked and the question it takes effect at."""
        items = [str(x).strip() for x in (scope or []) if str(x).strip()]
        if items and self.live is not None and getattr(self.live.f.view, "reach", "focus") == "well":
            from petroharness.agent import selection
            from petroharness.agent.engine import ToolError
            from petroharness.agent.read import scope_items
            try:                                      # checked on the well as it is now (zones may change before use)
                selection.resolve(self.live.f, scope_items(self.live.f, items), force=True)
            except ToolError as e:
                raise ValueError(f"WHAT: scope {', '.join(items)}: {e}. FIX: name a unit of the tops file, one of "
                                 "your zones, a depth range TOP-BASE or the whole well.") from e
        if items and self.live is not None and getattr(self.live.f.view, "reach", "focus") != "well":
            raise ValueError("WHAT: this conversation answers for its interval only (its data settings set reach "
                             "\"focus\"). FIX: start it without that setting to ask about other stretches.")
        self._scope = items
        self._scope_chosen = bool(chosen and items)   # the user's answer to a question back: the next question's stretch
        interval = ""                                 # a scope cleared names what is in force: the interval itself
        if not items and self.live is not None:
            from petroharness.agent.selection import interval_name
            interval = interval_name(self.live.f)
        self.log.append("scope", len(self.turns) + 1, scope=items, by=by, **({"interval": interval} if interval else {}),
                        **({"chosen": True} if self._scope_chosen else {}))
        return items

    def set_frame(self, frame: str | None, by: str = "user") -> str | None:
        """The frame of the next questions (/frame): "lithology" (every lookup reports by the lithology layers under the
        user's zones) or None (the zones in force); logged as set_scope is."""
        frame = None if str(frame or "").strip().lower() in ("", "zones", "none") else str(frame).strip().lower()
        if frame not in (None, "lithology"):
            raise ValueError(f"WHAT: frame {frame!r}. FIX: /frame lithology, or /frame zones (the zones in force).")
        self._frame = frame or "zones"
        self.log.append("frame", len(self.turns) + 1, frame=frame, by=by)
        return frame

    def adopt_zones(self, zones, sheet: str | None = None, by: str = "user") -> str:
        """The user's zones from the next question on (/zones FILE; None: back to the lithology layers): the well's view
        made again under them (no new interpretation), the live session moved to it as a settings change moves it, the
        change logged and named to the model."""
        if self.p is None:
            raise ValueError("WHAT: this conversation runs prepared tasks. FIX: change zones in a conversation started "
                             "from a LAS file.")
        n = len(self.turns) + 1
        path = str(Path(zones).expanduser().resolve()) if zones else None
        before = dict(self.inputs)
        then = self._zone_rows()
        try:
            said = self._zones(path, sheet, n)
        except Exception:
            self.inputs = before                      # a file that cannot be used leaves the zones in force
            raise
        now = self._zone_rows()
        self.log.append("zones", n, zones=path, sheet=sheet if path else None, by=by,
                        **({"zones_before": then, "zones_now": now} if then != now else {}))
        return said

    def _zones(self, path: str | None, sheet: str | None, n: int) -> str:
        """The zones from question n: the inputs changed, the interval prepared again (the file read and checked
        there), the live session moved to it."""
        if path:
            self.inputs["zones"] = path
            self.inputs.pop("zones_sheet", None)
            if sheet:
                self.inputs["zones_sheet"] = sheet
        else:
            self.inputs.pop("zones", None)
            self.inputs.pop("zones_sheet", None)
        then = self._zone_rows()
        self.p = self._prepared(self.p.las, self.key, self.folder, self.inputs, self.on_view, self.p.switches)
        said = f"your zones from {Path(path).name}" if path else "the lithology layers (your zones taken away)"
        if self.live is not None:
            from petroharness.agent import graph
            task, _ = I.task_for(self.p, "(the interval)", n)
            with self._settings():
                self.live.rewell(task, graph.task_config(task, self.key, 1), f"the zones changed before question {n} "
                                 f"({said})", self._rezoned(then))
        return said

    def changes(self) -> list:
        """The settings changes so far (the log's settings events): each with the question it took effect at."""
        return [{k: e[k] for k in ("turn", "changes", "by") if k in e} for e in self.log.events("settings")]

    def adopt(self, changes: dict, by: str = "user") -> list:
        """Adopt interpretation settings from the next question on (docs/SESSIONS.md, "Changing a setting"):
        `changes` maps a setting (as start()'s `interpretation` names them, petroharness.well.settings) to its new
        value, None taking it back to its default. The well is interpreted again under the settings now in force (a
        new generation of its curves); the ledger goes on and its ids continue; every result opened before says, read
        again, that it rests on the earlier settings, and the same call asked again is computed anew; the change is
        logged with who asked and the question it takes effect at, and the next questions' prompts name it. -> the
        changes made ([{key, from, to}]; [] when the settings asked for are those in force: nothing is logged)."""
        from petroharness.well import settings as T
        if self.p is None:
            raise ValueError("WHAT: this conversation runs prepared tasks, under the data settings in force. FIX: "
                             "change settings in a conversation started from a LAS file.")
        after = T.merged(self.settings, changes)
        made = T.diff(self.settings, after)
        if not made:
            return []
        wrong = T.validate(after)
        if wrong:
            raise ValueError("WHAT: interpretation settings that cannot be used: "
                             + "; ".join(f"{k}: {v}" for k, v in wrong.items()) + ". FIX: correct or reset them.")
        if self.inputs.get("profile") and T.split(after)[0]:
            raise ValueError("WHAT: Petrophys settings in a conversation with a context profile. WHY: a profile fixes "
                             "its own settings. FIX: change only the zone rule, or start a conversation without a "
                             "profile.")
        n = len(self.turns) + 1
        then = self._zone_rows()
        self._apply(after, n, made)
        now = self._zone_rows()
        self.log.append("settings", n, changes=made, by=by, interpretation=after, interval=self.p.used, zones=now,
                        **({"zones_before": then} if then != now else {}))    # the change cut the zones anew
        return made

    def _zone_rows(self) -> list:
        """The zones in force, as the log records them (formation.zone_row)."""
        from petroharness.well.formation import zone_row
        return [zone_row(z) for z in self.p.view.zones]

    def _options(self) -> dict:
        """The switches its questions run under (petroharness.options), as a record keeps them."""
        from petroharness import options
        with self._settings():
            return options.as_dict()

    def _apply(self, after: dict, n: int, made: list) -> None:
        """The settings `after` in force from question n: the well interpreted again, the live session moved to it."""
        from petroharness.well.settings import describe
        if after:
            self.inputs["interpretation"] = dict(after)
        else:
            self.inputs.pop("interpretation", None)
        then = self._zone_rows()
        self.p = self._prepared(self.p.las, self.key, self.folder, self.inputs, self.on_view, self.p.switches)
        if self.live is not None:
            from petroharness.agent import graph
            task, _ = I.task_for(self.p, "(the interval)", n)
            with self._settings():
                self.live.rewell(task, graph.task_config(task, self.key, 1),
                                 f"the settings change before question {n} ({describe(made)})", self._rezoned(then))

    def _rezoned(self, then: list) -> bool:
        """Whether a change just made cut the zones anew (`then`: the zones before it): the live session then keeps,
        for each result opened before, the zones it was opened under (Ledger.rewell)."""
        return then != self._zone_rows()

    def overview(self) -> Path | None:
        """The interval's log display by Petrophys (petroharness.figures.overview), drawn once per conversation into
        the session folder; None where figures are off or it could not be drawn (said in the log)."""
        from petroharness import figures as F
        path = self.folder / F.OVERVIEW
        if not self.figures or self.p is None or getattr(self.p, "view", None) is None:
            return None
        if path.is_file():
            return path
        try:
            with self._settings():
                png = F.overview(self.p.view, str(self.p.used.get("name") or ""))
            path.write_bytes(png)
            self.log.append("display", 0, name="overview", file=F.OVERVIEW, function=F.FUNCTIONS[F.VIEWER], bytes=len(png))
            return path
        except Exception as exc:                          # noqa: BLE001 - a display never costs the conversation
            self.log.append("display", 0, name="overview", error=f"{type(exc).__name__}: {str(exc)[:300]}")
            return None

    def _settings(self):
        """What every question runs under: on the user's own well its data settings and the switches' own-well
        settings (interval.own_well); over prepared tasks the ones in force."""
        return I.own_well(self.p) if self.p is not None else contextlib.nullcontext()

    def _rebuild(self) -> list:
        """The live session from the log: each recorded result opened again, in order -> the differences found (an id
        or a text that is not the recorded one), [] when the ledger is as it was."""
        from petroharness.agent import graph
        from petroharness.agent.state import Session
        from petroharness.tasks import Task
        results, tasks, bad = {}, {}, []
        for e in self.log.events("result"):
            results.setdefault(e["turn"], []).append(e)
        for e in self.log.events("question"):
            tasks[e["turn"]] = Task(**e["task"])
        changes = self.log.events("settings")
        zoned = self.log.events("zones")
        for rec in self.turns:
            for e in [e for e in changes if e["turn"] == rec["turn"]]:     # a settings change, where it was made
                self._apply(e.get("interpretation") or {}, e["turn"], e["changes"])
            for e in [e for e in zoned if e["turn"] == rec["turn"]]:       # a zones change, where it was made
                self._zones(e.get("zones"), e.get("sheet"), e["turn"])
            with self._settings():
                task = tasks[rec["turn"]]
                if self.live is None:
                    if rec["turn"] not in results and str(rec.get("status") or "").startswith("error"):
                        continue                          # a question that failed, it may be before the well was read
                    self.live = Session.build(task, graph.task_config(task, self.key, 1))
                else:
                    self.live.next_turn(task, "")
                self.live.read_as(rec.get("read_as") or "")
                for e in results.get(rec["turn"], []):
                    try:
                        if e["tool"] == "calc":
                            item, _ = self.live.ledger.calc(e["args"]["expression"], f"{self.live.map}\n{task.question}")
                        else:
                            item, _ = self.live.ledger.open(e["tool"], e["args"])
                    except Exception as exc:              # noqa: BLE001 - a result that no longer opens is reported
                        bad.append({"id": e["id"], "what": f"not opened again: {type(exc).__name__}: {str(exc)[:200]}"})
                        continue
                    if item.id != e["id"]:
                        bad.append({"id": e["id"], "what": f"opened again as {item.id}"})
                    elif _sha(item.text) != e["sha256"]:
                        bad.append({"id": e["id"], "what": "its text differs from the recorded one"})
        last = self.turns[-1]["turn"] if self.turns else 0
        for e in [e for e in changes if e["turn"] > last]:                 # made after the last question
            self._apply(e.get("interpretation") or {}, e["turn"], e["changes"])
        for e in [e for e in zoned if e["turn"] > last]:
            self._zones(e.get("zones"), e.get("sheet"), e["turn"])
        for kind in ("scope", "frame"):                                    # set for the next question, not yet used
            later = [e for e in self.log.events(kind) if e["turn"] > last]
            if later:
                setattr(self, f"_{kind}", later[-1]["scope"] if kind == "scope" else (later[-1]["frame"] or "zones"))
        return bad

    # --- asking -------------------------------------------------------------------------------------------------------
    def earlier(self) -> str:
        """EARLIER IN THIS SESSION as the next question's prompts will show it ("" before the first question)."""
        def cut(e: dict, now: str) -> dict:           # a change that cut the zones anew: the zones then, and now
            if not (self.p is not None and e.get("zones_before") and e.get(now)):
                return {}
            return {"then": e["zones_before"], "now": e[now], "unit": self.p.view.depth_unit, "step": self.p.view.step}
        made = [{**c, **cut(e, "zones")} for c, e in zip(self.changes(), self.log.events("settings"))]
        made += [{**{k: e.get(k) for k in ("turn", "by", "scope", "frame", "zones", "interval")}, "kind": kind,
                  **(cut(e, "zones_now") if kind == "zones" else {})}
                 for kind in ("zones", "scope", "frame") for e in self.log.events(kind)]
        return block(self.turns, changes=sorted(made, key=lambda e: e["turn"]))

    def ask(self, question: str) -> Turn:
        """The next question of a conversation on a LAS file -> its Turn. The first question is answered as
        petroharness.ask answers it; a later one runs on the same session with the earlier questions in view. When the
        last question offered choices, a choice's number or label asks that choice."""
        if self.p is None:
            raise ValueError("WHAT: this conversation runs prepared tasks. FIX: use ask_task(task).")
        question = str(question or "").strip()
        if not question:
            raise ValueError("WHAT: the question is empty. FIX: give the question to answer.")
        choice = picked(self.turns, question)         # a choice offered with the last question, by its number or label
        if choice:
            question = choice["question"]
            if choice.get("scope") and self._scope is None:
                self.set_scope(choice["scope"], chosen=True)
        task, sent = I.task_for(self.p, question, len(self.turns) + 1)
        pending = {k: v for k, v in (("scope", self._scope), ("frame", self._frame)) if v is not None}
        if pending.get("scope") and getattr(self, "_scope_chosen", False):
            pending["scope_chosen"] = True            # chosen in answer to a question back: this question's stretch
        if pending:                                   # the user's /scope or /frame: from this question on
            task = task.model_copy(update=pending)
            self._scope = self._frame = None
            self._scope_chosen = False
        return self._run(task, question, sent)

    def ask_task(self, task) -> Turn:
        """The next question as a prepared task (the same well and interval as the conversation's first)."""
        return self._run(task, task.question, task.question)

    def _run(self, task, question: str, sent: str) -> Turn:
        """One question through the session graph (petroharness.session.graph: open -> turn -> project -> figures ->
        commit; docs/GRAPH.md, "The session graph")."""
        from petroharness.session import graph
        return graph.run(self, task, question, sent)

    def _figures(self, task, question: str, answer: str, cited: list, tdir: Path, trace: dict | None = None) -> dict:
        """The answer's figures, after it is final (petroharness.figures.attach): one model call chooses among the
        plots of the cited results, code draws them into turns/NN/figures. The answer's text is not touched. trace: the
        question's, where the call's attribution is recorded with the others (trace["calls"])."""
        from petroharness import figures as F
        from petroharness.agent import components as C
        from petroharness.agent import graph
        from petroharness.llm import Usage
        usage = Usage()
        try:
            with self._settings():
                llm = self._factory(tdir)(graph.task_config(task, self.key, 1))
                if trace is not None:
                    C.recording(llm, trace)
                graph._light(llm, True)               # choosing among listed plots needs little reasoning
                try:
                    rec = F.attach(self.live, question, answer, cited, llm, usage, tdir / "figures")
                finally:
                    graph._light(llm, False)          # a client shared with the next question: normal thinking again
        except Exception as exc:                          # noqa: BLE001 - figures never cost the answer
            rec = {"candidates": [], "chosen": [], "figures": [], "errors": [f"{type(exc).__name__}: {str(exc)[:300]}"]}
        rec["usage"] = usage.log
        return rec

    def _factory(self, tdir: Path) -> Callable:
        """The model client of one question: the caller's (or the endpoint's), with its requests and replies taped."""
        base = self.llm_factory

        def make(cfg):
            from petroharness import tape
            from petroharness.llm import LLM
            llm = (base or LLM)(cfg)
            if hasattr(getattr(getattr(llm, "client", None), "chat", None), "completions"):
                tape.record(llm, tdir / "tape.jsonl")
            return llm
        return make
