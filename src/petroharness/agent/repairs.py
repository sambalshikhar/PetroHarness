"""A repair round of the writer's checker: what its request names and, for a repair as patches (a round's first ask),
where the findings stand in the draft and how the reply is placed. The checker finds (agent.writer); the graph's repair
node makes the call (agent.graph); the request's texts are C2's (repair_*).

    f = Findings.of(round)                       a verify round's findings
    request(f, draft, worked)                    the request for the whole answer again (C2 repair_keep)
    ask, places = patch_request(f, draft, worked)
                                                 the request for the changed passages only, and the places it quotes
    draft, edits, placed, missed = place(draft, places, reply)
                                                 a patch reply placed
    kept(f, Findings(*check(draft)))             the findings a patch round left in place (the round then goes on as
                                                 a whole-answer repair of the patched draft: graph.repair)
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Sequence

from petroharness.agent import components as C

WHERE_CHARS = 180           # the words around a number the repair request quotes (half on each side)
PASSAGES = 16               # the places a repair as patches quotes at most
NAMED = {"contra": 4, "bad": 12, "talk": 8, "notes": 4, "names": 6}     # the findings of each kind a request names
_DASH = "[-−–]"


@dataclass(frozen=True)
class Findings:
    """One verify round's findings (graph.verify): numbers no result shows (bad), words about the process (talk),
    statements the record contradicts (contra), working notes left in the text (notes), and curve names the record
    does not hold, each with the one it holds (names)."""
    bad: Sequence = ()
    talk: Sequence = ()
    contra: Sequence = ()
    notes: Sequence = ()
    names: Sequence = ()

    @classmethod
    def of(cls, rnd: dict) -> "Findings":
        """The findings of a verify round as the graph records it."""
        return cls(rnd.get("unsupported") or [], rnd.get("process") or [], rnd.get("contradictions") or [],
                   rnd.get("leaks") or [], rnd.get("names") or [])

    def named(self, kind: str) -> list:
        """The findings of one kind a request names (NAMED at most)."""
        return list(getattr(self, kind))[:NAMED[kind]]


# --- where a finding stands --------------------------------------------------------------------------------------------

def _number(raw: str) -> str:
    """A flagged number as a pattern: any dash where it has one, its % sign left out."""
    return _DASH.join(re.escape(p) for p in re.split(_DASH, raw.rstrip("%")))


def _clause(draft: str, start: int, end: int, cut: bool = True) -> tuple:
    """The span of the clause draft[start:end] stands in: its sentence, a table cell or a line; with `cut`, cut to
    WHERE_CHARS around it at spaces when longer (a pointer to where it stands, not a passage to replace)."""
    a = max([draft.rfind(c, 0, start) for c in (". ", "\n", "; ", "|")] + [-1]) + 1
    b = min([i for i in (draft.find(c, end) for c in (". ", "\n", "; ", "|")) if i >= 0] + [len(draft)])
    if not cut:
        return a, b
    if start - a > WHERE_CHARS // 2:                     # a long sentence: the words around it, cut at spaces
        a = draft.find(" ", start - WHERE_CHARS // 2, start) + 1 or a
    if b - end > WHERE_CHARS // 2:
        b = draft.rfind(" ", end, end + WHERE_CHARS // 2) if draft.rfind(" ", end, end + WHERE_CHARS // 2) > 0 else b
    return a, b


def where_said(draft: str, raw: str) -> str:
    """The clause of the draft a flagged number first stands in (its sentence, cut to WHERE_CHARS around it), so the
    repair finds it: a bare "50" was kept twice in an answer that also wrote "50.8 %"."""
    m = re.search(r"(?<![\d.,])" + _number(raw) + r"(?!\d|[.,]\d)", draft or "")      # not inside 50.8 or 20,700
    if m is None:
        return ""
    a, b = _clause(draft, m.start(), m.end())
    return " ".join(draft[a:b].split())


def passages(draft: str, f: Findings) -> list:
    """Where the findings stand in the draft, for a repair as patches: every place a flagged number, a word about the
    process, a working note or a curve name the record does not hold stands (not only the first: a number the repair
    fixed in one sentence and left in another stays flagged), each as the span of its whole clause (a place is
    replaced by the new text: a clause cut short leaves its old end behind the new one), overlapping spans joined, in
    the draft's order, PASSAGES at most. A number is not read inside an evidence id (E11) or a longer number.
    -> [(start, end)]"""
    draft, hits = draft or "", []
    for x in f.named("bad"):
        hits += [m.span() for m in re.finditer(r"(?<![\w.,])" + _number(str(x)) + r"(?!\d|[.,]\d)", draft)]
    for w in f.named("talk"):
        hits += [m.span() for m in re.finditer(re.escape(str(w)), draft)]
    for name, _ in f.named("names"):
        hits += [m.span() for m in re.finditer(r"(?<!\w)" + re.escape(str(name)) + r"(?!\w)", draft)]
    for t in f.named("notes"):
        if (m := re.search(r"\s+".join(re.escape(p) for p in str(t).split()), draft)) and str(t).strip():
            hits.append(m.span())
    spans = []
    for s, e in sorted(hits):
        a, b = _clause(draft, s, e, cut=False)
        while a < s and draft[a].isspace():
            a += 1
        while b > e and draft[b - 1].isspace():
            b -= 1
        if spans and a <= spans[-1][1]:
            spans[-1] = (spans[-1][0], max(b, spans[-1][1]))
        else:
            spans.append((a, b))
    return spans[:PASSAGES]


# --- the request -------------------------------------------------------------------------------------------------------

def request(f: Findings, draft: str = "", worked: dict | None = None, *, tail: str = "", locate: bool = True) -> str:
    """The repair request for the findings ("" when there are none): C2's repair texts; each flagged number with the
    words it stands in (`locate`: where_said; a request for patches quotes every place instead), and the arithmetic of
    numbers the answer states elsewhere that gives it (`worked`: writer.derived); each curve name the record does not
    hold with the one it holds. `tail`: how to reply (default C2 repair_keep: the whole answer again)."""
    asks, worked = [], worked or {}
    if f.contra:
        asks.append(C.text("C2", "repair_contradictions") + " ".join(f.named("contra")))
    if f.bad:
        def how(x):                                 # how to pass: its inputs, or the value of the arithmetic written
            w = worked.get(x)
            if not w:
                return ""
            if w[0] == "wrong":
                return f": {w[1]} is {w[2]}, write {w[2]}"
            return f" = {w[1]}, numbers the answer states elsewhere: keep it and write them beside it"
        located = [(f'{x} (in "{w}")' if locate and (w := where_said(draft, x)) else x) + how(x) for x in f.named("bad")]
        asks.append(C.fill("C2", "repair_numbers", numbers="; ".join(located)))
    if f.talk:
        asks.append(C.fill("C2", "repair_words", words=", ".join(repr(x) for x in f.named("talk"))))
    if f.notes:
        asks.append(C.fill("C2", "repair_leaks", leaks=", ".join(repr(x) for x in f.named("notes"))))
    if f.names:
        asks.append(C.fill("C2", "repair_names", names="; ".join(f"{a} (the record holds {b})" for a, b in f.named("names"))))
    return " ".join(asks) + (tail or C.text("C2", "repair_keep")) if asks else ""


def passage_block(draft: str, spans: list) -> str:
    """The places of a repair as patches, numbered P1.., and how the reply names them ("" when there are none: the
    request then asks for old and new text, C2 repair_patch)."""
    if not spans:
        return ""
    return C.fill("C2", "repair_passages", passages="\n".join(f"P{i}: {draft[a:b]}" for i, (a, b) in enumerate(spans, 1)))


def patch_request(f: Findings, draft: str, worked: dict | None = None) -> tuple:
    """A repair as patches: its request and the places it quotes. Every place the findings stand is quoted, numbered
    (C2 repair_passages); with none to quote (a contradiction only) the reply gives old and new text (C2 repair_patch).
    -> (the request, "" when there are no findings; the places)"""
    spans = passages(draft, f)
    return request(f, draft, worked, locate=False, tail=passage_block(draft, spans) or C.text("C2", "repair_patch")), spans


# --- a patch reply placed ----------------------------------------------------------------------------------------------

SCHEMA = {"type": "object", "required": ["edits"], "properties": {"edits": {"type": "array", "items": {
    "type": "object", "required": ["new"], "properties": {"passage": {"type": "string"}, "old": {"type": "string"},
                                                          "new": {"type": "string"}}}}}}


def edits_of(text: str):
    """The edits of a patch reply: the "edits" list of the JSON object it is (or the one it holds between its first
    "{" and its last "}", as in a fenced block); None when there is none."""
    text = (text or "").strip()
    for cand in (text, text[text.find("{"):text.rfind("}") + 1] if "{" in text else ""):
        try:
            obj = json.loads(cand)
        except (ValueError, TypeError):
            continue
        if isinstance(obj, dict) and isinstance(obj.get("edits"), list):
            return obj["edits"]
    return None


_STOPS = ".;:,!?"


def _label(i: int):
    """The number of quoted place i as a reply may write it at the start of its new text ("P1: ", "**P1:** ")."""
    return re.compile(rf"\s*(?:\*\*)?P{i}(?:\*\*)?\s*:(?:\*\*)?\s*")


def put(draft: str, a: int, b: int, new: str, place: int = 0) -> str:
    """The draft with draft[a:b] replaced by an edit's new text, fitted to where it goes: without the number of the
    place it was quoted as (`place`: "P1: ", which the request's list shows and the answer must not; a passage that
    itself opens with those words, as a P10 percentile can, keeps them), and without a closing stop when the draft
    goes on with the same stop (a quoted clause ends before its sentence's stop; a new text that brings its own wrote
    "..")."""
    new = new.strip()
    if place and (m := _label(place).match(new)) and not _label(place).match(draft[a:b]):
        new = new[m.end():]
    if new and new[-1] in _STOPS and draft[b:b + 1] == new[-1]:
        new = new[:-1]
    return draft[:a] + new + draft[b:]


def place_old_new(draft: str, edits) -> tuple:
    """The draft with each edit's old passage replaced by its new text (put), at the first place it stands: written
    exactly as there, else with its spacing read loosely (line breaks, double spaces). -> (the draft, the edits placed,
    the old passages not found). An edit that is not an {old, new} pair, or whose old passage is empty, is not placed."""
    placed, missed = 0, []
    for e in edits if isinstance(edits, list) else []:
        if not isinstance(e, dict) or not isinstance(e.get("old"), str) or not isinstance(e.get("new"), str):
            continue
        old = e["old"].strip()
        if not old:
            continue
        at = draft.find(old)
        if at >= 0:
            draft, placed = put(draft, at, at + len(old), e["new"]), placed + 1
            continue
        m = re.search(r"\s+".join(re.escape(w) for w in old.split()), draft)
        if m is None:
            missed.append(old[:120])
            continue
        draft, placed = put(draft, m.start(), m.end(), e["new"]), placed + 1
    return draft, placed, missed


def place_edits(draft: str, spans: list, edits) -> tuple:
    """Patch edits placed: each edit naming a quoted place ({"passage": "P2", "new": ...}) replaces that place (spans:
    passages), from the last to the first so the others stay where they are; then each other edit as an old passage and
    its replacement (place_old_new). -> (the draft, the edits placed, what could not be placed)"""
    chosen, rest, missed = {}, [], []
    for e in edits if isinstance(edits, list) else []:
        if isinstance(e, dict) and isinstance(e.get("passage"), str) and isinstance(e.get("new"), str):
            m = re.fullmatch(r"\s*P?\s*(\d+)\s*", e["passage"], re.I)
            if m and 1 <= int(m.group(1)) <= len(spans):
                chosen[int(m.group(1))] = e["new"]
            else:
                missed.append(f"passage {e['passage']}"[:120])
        else:
            rest.append(e)
    for i in sorted(chosen, reverse=True):
        draft = put(draft, *spans[i - 1], chosen[i], place=i)
    draft, n, more = place_old_new(draft, rest)
    return draft, len(chosen) + n, missed + more


def place(draft: str, spans: list, reply: str) -> tuple:
    """A patch reply placed in the draft. -> (the draft, the reply's edits or None when it holds none, the edits placed,
    what could not be placed)"""
    edits = edits_of(reply)
    patched, placed, missed = place_edits(draft, spans, edits)
    return patched, edits, placed, missed


# --- what a patch round left -------------------------------------------------------------------------------------------

def _key(x) -> str:
    return json.dumps(list(x)) if isinstance(x, (list, tuple)) else str(x)


def kept(before: Findings, after: Findings) -> list:
    """The findings a patch round left in place: what the checker finds in the patched draft that it had found in the
    draft the patches were asked to fix, of every kind (most often a number the new text wrote again). -> [str]"""
    out = []
    for kind in ("bad", "talk", "contra", "notes", "names"):
        was = {_key(x) for x in getattr(before, kind)}
        out += [_key(x) for x in getattr(after, kind) if _key(x) in was]
    return out
