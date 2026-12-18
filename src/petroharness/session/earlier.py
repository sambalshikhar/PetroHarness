"""EARLIER IN THIS SESSION: the earlier questions of a conversation as a later question's prompts show them. Built by
code from each question's record (its text, the opening of its answer, its settled claims with the results they
cite, or for a short answer the results it was read from), never written by a model, so a replayed conversation
builds the same prompts. The results themselves stay in the ledger: the block names their ids."""
from __future__ import annotations

import re
from pathlib import Path

from petroharness.agent import components as C
from petroharness.well.words import by_prefix

EARLIER_CHARS = 6000       # the block at most; the newest questions whole, older ones short, the oldest counted
OPENING_CHARS = 600        # an answer's opening as shown
QUESTION_CHARS = 300
CLAIM_CHARS = 240
ZONES_THEN = 24            # the zones of before a re-zoning, each listed with where its depths lie now; the rest counted


def _line(text: str) -> str:
    return re.sub(r"\s+", " ", str(text or "")).strip()


def opening(answer: str, limit: int = OPENING_CHARS) -> str:
    """The answer's first paragraph of prose (headings, tables and rules skipped), cut at a sentence end."""
    for para in re.split(r"\n\s*\n", str(answer or "")):
        lines = [ln for ln in para.splitlines() if ln.strip() and not re.match(r"\s*(#|\||-{3,}|\*{3,}|_{3,})", ln)]
        text = _line(" ".join(lines)).replace("**", "").strip("*_ ")      # bold anywhere ("**Bottom line:** The")
        if len(text) < 40:                             # a title line or a label
            continue
        if len(text) <= limit:
            return text
        cut = text[:limit]
        end = max(cut.rfind(". "), cut.rfind("; "))
        return (cut[:end + 1] if end > limit // 3 else cut.rsplit(" ", 1)[0]) + " ..."
    return ""


def asked(turns: list) -> int:
    """How many of the last questions in a row were put back to the user."""
    n = 0
    for rec in reversed(turns):
        if rec.get("status") != "ask_user":
            break
        n += 1
    return n


def picked(turns: list, message: str) -> dict | None:
    """The choice offered with the last question that a message picks: its number, its label, or its question (not for
    a choice of stretch, whose question is the one the user had asked); None when the message is the user's own."""
    plain = lambda text: _line(text).strip(".) ").lower()
    for i, c in enumerate((turns[-1].get("choices") if turns else None) or [], 1):
        if plain(message) in [str(i), plain(c["label"])] + ([] if c.get("scope") else [plain(c["question"])]):
            return c
    return None


def entry(rec: dict, full: bool = True) -> str:
    """One earlier question: its text, how its answer opened and (full) what was found, with the result ids."""
    lines = [f"Question {rec['turn']}: {_line(rec['question'])[:QUESTION_CHARS]}"]
    if rec.get("status") == "stopped":                    # its user stopped it: what it opened is listed in OPENED
        lines.append("  (not answered: the user stopped it)")
        return "\n".join(lines)
    if str(rec.get("status", "")).startswith("error"):
        lines.append("  (not answered: the run failed)")
        return "\n".join(lines)
    if rec.get("said"):                                   # nothing was computed: asked back, or answered in words
        back = rec.get("status") == "ask_user"
        lines.append(f"  You {'asked the user back' if back else 'replied in words'} (nothing was computed): {_line(rec['said'])}")
        if rec.get("choices"):
            lines.append("  The choices you gave: " + "; ".join(f"{i}. {_line(c['label'])}" for i, c in enumerate(rec["choices"], 1)))
        return "\n".join(lines)
    if rec.get("read_as"):                                # an answer to a question back, in full
        lines.append(f"  (read as: {_line(rec['read_as'])[:QUESTION_CHARS]})")
    if rec.get("opening"):
        lines.append(f"  Answered: {rec['opening']}")
    if full:
        for c in rec.get("claims") or []:
            ids = ", ".join(c.get("ev") or [])
            lines.append(f"  - {_line(c['text'])[:CLAIM_CHARS]} ({c.get('grade', '')}{'; ' + ids if ids else ''})")
        if not rec.get("claims") and rec.get("read_from"):     # a short answer: the results it was read from
            lines.append(f"  (read from {', '.join(rec['read_from'])})")
    return "\n".join(lines)


def rezoned(then: list, now: list, unit: str = "", step: float = 0.0) -> str:
    """After a change that cut the zones anew: the zones as they were ([{zone, lithology, top, base}], as the log
    holds them), each with where its depths lie in the zones now. Depths only: no result is read, nothing is compared.
    step: the sample spacing (two zones one step apart leave no sample between them)."""
    from petroharness.agent.map import num
    u = f" {unit}" if unit else ""
    span = lambda a, b: f"{num(a)}-{num(b)}{u}"
    W = by_prefix(str((now or then or [{}])[0].get("zone", "Z"))[:1])     # zones, or lithology layers (well.words)
    lines = [f"The {W.many} were cut anew: {len(then)} before, {len(now)} now. A {W.one} id in a result or an answer from "
             f"before names the {W.one} as it was then, and the same id may name another stretch now:"]
    for z in then[:ZONES_THEN]:
        top, base = float(z["top"]), float(z["base"])
        hits = sorted(((max(top, float(n["top"])), min(base, float(n["base"])), n) for n in now
                       if max(top, float(n["top"])) <= min(base, float(n["base"]))), key=lambda h: h[0])
        if not hits:
            where = W.outside
        elif len(hits) == 1 and (float(hits[0][2]["top"]), float(hits[0][2]["base"])) == (top, base):
            where = f"{hits[0][2]['zone']} {hits[0][2]['lithology']} (the same depths)"
        elif len(hits) == 1 and (hits[0][0], hits[0][1]) == (top, base):
            n = hits[0][2]
            where = f"inside {n['zone']} {n['lithology']} ({span(n['top'], n['base'])})"
        else:
            gap = 1.5 * step if step else 0.0          # more than a sample step between two pieces: samples left out
            whole = (hits[0][0] - top <= 1e-9 and base - hits[-1][1] <= 1e-9
                     and all(b[0] - a[1] <= gap + 1e-9 for a, b in zip(hits, hits[1:])))
            where = (", ".join(f"{n['zone']} {n['lithology']} over {span(a, b)}" for a, b, n in hits)
                     + ("" if whole else f"; the rest {W.outside}"))
        lines.append(f"  then {z['zone']} {z['lithology']} {span(top, base)}: now {where}")
    if len(then) > ZONES_THEN:
        lines.append(f"  ({len(then) - ZONES_THEN} more {W.many} of then, to {span(then[-1]['top'], then[-1]['base'])}: a "
                     f"result opened before states each {W.one}'s depths)")
    return "\n".join(lines)


def changed(change: dict, turns: list) -> str:
    """A settings change of the conversation (its settings event) as the block names it, before the question it
    took effect at: what changed, who asked, and the results that rest on the earlier settings."""
    from petroharness.well.settings import describe
    n = change["turn"]
    who = change.get("by") or "user"
    if change.get("kind") == "scope":                  # the user's scope (agent.read.apply_scope)
        return (f"Scope set before question {n} (by the {who}): "
                + (f"{', '.join(change['scope'])}, every lookup's default stretch until the {who} changes it; a "
                   "question that names other stretches is computed on those." if change["scope"]
                   else f"none: every lookup computes on the interval the session opened on"
                   + (f", {change['interval']}" if change.get("interval") else "") + ", whatever an earlier question's "
                   "scope was."))
    if change.get("kind") == "frame":
        return (f"Frame set before question {n} (by the {who}): "
                + ("every lookup reports by the lithology layers (L1..)." if change["frame"] == "lithology"
                   else "every lookup reports by the zones in force."))
    ids = [x for r in turns if r["turn"] < n for x in r.get("opened") or []]
    cut = ("\n" + rezoned(change["then"], change["now"], change.get("unit") or "", change.get("step") or 0.0)
           if change.get("then") and change.get("now") else "")       # the change cut the zones anew
    if change.get("kind") == "zones":                  # the user's zones file: the view made again, no new interpretation
        rest = (f" Results {ids[0]} to {ids[-1]} were read under the earlier zones; read again, a result says so."
                if len(ids) > 1 else f" Result {ids[0]} was read under the earlier zones." if ids else "")
        said = (f"your zones from {Path(change['zones']).name} frame the interval (Z ids); the lithology layers keep L ids"
                if change.get("zones") else "your zones taken away; the lithology layers frame the interval again")
        return f"Zones changed before question {n} (by the {who}): {said}.{rest}{cut}"
    rest = (f" Results {ids[0]} to {ids[-1]} and the answers before rest on the earlier settings; read again, a result "
            "says so." if len(ids) > 1 else f" Result {ids[0]} rests on the earlier settings." if ids else "")
    return (f"Settings changed before question {n} (by the {change.get('by') or 'user'}): {describe(change['changes'])}. "
            f"The well was interpreted again with them.{rest}{cut}")


def block(turns: list, budget: int = EARLIER_CHARS, changes: list | None = None) -> str:
    """The block for the next question ("" before any question): the newest questions with their findings while the
    budget lasts, older ones by question and opening, the oldest as a count. `changes`: the conversation's settings
    changes (its settings events), each named before the question it took effect at; none, no line."""
    if not turns:
        return ""
    head = C.text("C3", "earlier_head")
    used, kept = len(head), {}
    for rec in reversed(turns):                        # the newest first: whole, then short
        for full in (True, False):
            text = entry(rec, full)
            if used + len(text) + 1 <= budget:
                kept[rec["turn"]], used = text, used + len(text) + 1
                break
        else:
            break
    out = [head]
    left = [r["turn"] for r in turns if r["turn"] not in kept]
    if left:
        out.append(f"Questions {left[0]} to {left[-1]}: {len(left)} earlier questions not shown here (find reads their "
                   "results)")
    for r in turns:
        out += [changed(c, turns) for c in changes or [] if c["turn"] == r["turn"]]
        if r["turn"] in kept:
            out.append(kept[r["turn"]])
    last = turns[-1]["turn"]
    out += [changed(c, turns) for c in changes or [] if c["turn"] > last]
    return "\n".join(out)
