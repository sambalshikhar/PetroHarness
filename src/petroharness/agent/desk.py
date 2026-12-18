"""The desk: the first call of a question on the user's own well (the switch `front_desk`), before the question is
read for the investigation. The model is shown the message, the conversation and the well in a few lines, and says how
to go on:

    work     something the well's logs can tell, however short: the question goes on to the READ call and its route
    ask      it is not clear what to work on: one question back to the user, with choices
    reply    nothing of the well has to be computed (a greeting, what a term means, how this works): a few sentences

"ask" and "reply" end the question there (status "ask_user" or "reply"): its text is the answer, its choices are the
user's to pick, nothing is computed. A question that goes on is read, investigated and answered as without the desk;
a message that answers a question back ("the second one") carries the model's full wording of it (`read_as`), which
every later prompt reads under the message and the reader is shown.

Code holds it to what was said and shown. Work starts on what the user named: "work" whose `names` are no words of the
message or of the conversation is sent back once, and the model decides again. Numbers about the well in what it
writes must be ones it was shown (agent.checks): a text with another is asked for once more, with the number named,
and then goes without what holds it. A reply that cannot be read twice leaves the question to the READ call.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path

from petroharness.agent import components as C
from petroharness.agent.checks import SENTENCE, number_provenance
from petroharness.agent.map import UNITS_SHOWN, num
from petroharness.well.formation import lithology_name, percent
from petroharness.well.words import of as words_of

LAYERS_SHOWN = 10          # zones (or layers) of the interval named in the well's few lines
ASKS_IN_A_ROW = 2          # questions back one after the other; then the likeliest reading is worked on
CHOICES = 4                # choices offered at most
WAYS = ("work", "ask", "reply")
ABOUT = "PETROHARNESS_ABOUT"      # a text file: what a place this runs in adds to what the desk knows about itself
PLACES = ("page", "terminal")     # where a conversation is held: what the desk says about using it
# a choice worded as a question to the user ("Do you want the porosity?") asks nothing of the well when it is picked
TO_USER = re.compile(r"\b(?:would you (?:like|want|prefer)|(?:do|did) you (?:want|need|mean|prefer|measure)|should i\b|(?:are|were) you\b)", re.I)
# a computed curve the overview names, in words
MEASURES = (("VCL", "shale volume"), ("PHIT", "total porosity"), ("PHIE", "effective porosity"), ("SW", "water saturation"),
            ("PERM", "permeability"), ("NET_RES", "net reservoir"), ("NET_PAY", "net pay"))


def schema() -> dict:
    text = lambda n: {"type": "string", "maxLength": n}
    return {"type": "object", "properties": {
        "names": text(300), "then": {"type": "string", "pattern": "^[a-z]{1,12}$"}, "text": text(1200),
        "choices": {"type": "array", "maxItems": CHOICES, "items": {
            "type": "object", "properties": {"label": text(80), "question": text(240)}, "required": ["label", "question"]}},
        "in_full": text(300)},
        "required": ["names", "then", "text", "choices", "in_full"]}


def overview(s) -> str:
    """The well in a few lines, in words a reader new to logs can be answered with: the interval, the rock it holds,
    its first zones or layers, the units of the tops file, and what Petrophys computed here, all from the record."""
    inv = s.f.inv
    u, W = inv.depth_unit, words_of(inv)
    depth = lambda x: num(round(float(x), 1))
    words = lambda name: str(name).replace("_", " ").lower()
    rock = lambda z: words(lithology_name(z)) + (
        f" ({', '.join(words(r.split(' ', 1)[-1]) for r in z.rock_types)})" if getattr(z, "rock_types", ()) else "")   # "L3 SILT"
    lines = [f"Well {inv.well}" + (f", its log from {depth(inv.well_span[0])} to {depth(inv.well_span[1])} {u}" if inv.well_span else ""),
             f"The interval the conversation is on: {inv.formation}, {depth(inv.top)} to {depth(inv.base)} {u} "
             f"({depth(inv.base - inv.top)} {u} thick)"]
    thick: dict = {}
    for z in inv.zones:
        thick[words(lithology_name(z))] = thick.get(words(lithology_name(z)), 0.0) + z.thickness
    if thick and inv.gross:
        lines.append("Its rock, by thickness: " + ", ".join(
            f"{r} {percent(t / inv.gross)}" for r, t in sorted(thick.items(), key=lambda kv: -kv[1])))
    if inv.zones:
        own = f", the user's own from {inv.zones_source}" if getattr(inv, "zones_source", None) else ""
        listed = "; ".join(f"{z.id} {getattr(z, 'name', '') + ' ' if own and getattr(z, 'name', '') else ''}{rock(z)} "
                           f"{depth(z.top)}-{depth(z.base)} {u}" for z in inv.zones[:LAYERS_SHOWN])
        more = f"; and {len(inv.zones) - LAYERS_SHOWN} more" if len(inv.zones) > LAYERS_SHOWN else ""
        lines.append(f"Its {W.many} ({len(inv.zones)}{own}): {listed}{more}")
    if inv.units:
        lines.append("Formations of the well: " + ", ".join(dict.fromkeys(n for n, _, _ in inv.units[:UNITS_SHOWN])))
    have = [words for name, words in MEASURES if name in inv.curves]
    if have:
        lines.append("Computed along the well: " + ", ".join(have))
    if s.scope:
        lines.append(f"The user set the questions on: {', '.join(s.scope)}")
    return "\n".join(lines)


def about(place: str = "", model: str = "") -> str:
    """What this assistant is and does, for the desk to answer from: the harness's own text, and the place it runs in
    (the file PETROHARNESS_ABOUT names, where a deployment gives one; else the page's or the terminal's text)."""
    own = C.fill("C5", "desk_about", model=model or "a chat model").strip()
    path = os.environ.get(ABOUT, "").strip()
    if path:
        try:
            here = Path(path).expanduser().read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise ValueError(f"WHAT: {ABOUT} names {path}, which cannot be read ({getattr(exc, 'strerror', None) or exc}). "
                             "FIX: give the path of a text file, or unset it.") from None
    else:
        here = C.text("C5", f"desk_{place}") if place in PLACES else ""
    return "\n".join(x for x in (own, here.strip()) if x)


def _message(task) -> str:
    return str(task.said or task.question).strip()


def messages(s, place: str = "", model: str = "") -> list:
    last = C.text("C5", "desk_no_more").strip() + "\n\n" if s.asks >= ASKS_IN_A_ROW else ""
    return [{"role": "system", "content": C.fill("C5", "desk", about=about(place, model), terms=C.text("C5", "desk_terms").strip()).strip()},
            {"role": "user", "content": C.fill("C5", "desk_message", well=overview(s), message=_message(s.task),
                                               earlier=(s.earlier or C.text("C5", "desk_first")).strip() + "\n\n",
                                               last=last).strip()}]


def reading(text: str) -> dict | None:
    """The reply as {names, then, text, choices, in_full}; None when it is not the object asked for, names no way to go on, or
    asks or replies without a text."""
    try:
        obj = json.loads(text or "")
    except json.JSONDecodeError:
        return None
    if not isinstance(obj, dict):
        return None
    line = lambda v: " ".join(str(v or "").split())
    then = line(obj.get("then")).lower()
    said = str(obj.get("text") or "").strip()
    if then not in WAYS or (then != "work" and not said):
        return None
    choices, seen = [], set()
    for c in obj.get("choices") if isinstance(obj.get("choices"), list) else []:
        if not isinstance(c, dict) or not line(c.get("question")):
            continue
        label = line(c.get("label")) or line(c["question"])
        one = {"label": label[0].upper() + label[1:], "question": line(c["question"])}
        if one["question"].lower() not in seen and not TO_USER.search(one["question"]):
            seen.add(one["question"].lower())
            choices.append(one)
    return {"names": line(obj.get("names")), "then": then, "text": said if then != "work" else "",
            "choices": choices[:CHOICES] if then != "work" else [], "in_full": line(obj.get("in_full")) if then == "work" else ""}


def _same(a: str, b: str) -> bool:
    """The same words, whatever the case, the spaces and the mark at the end."""
    plain = lambda t: " ".join(t.lower().split()).strip(" ?.!")
    return plain(a) == plain(b)


def named(names: str, said: str) -> bool:
    """Whether what the desk says the user named holds a word they (or the conversation) said."""
    said = said.casefold()
    return any(w in said for w in re.findall(r"\w{2,}", names.casefold()))


def unshown(s, texts, shown: str) -> list:
    """The numbers of `texts` that nothing the desk was shown holds."""
    bad, _ = number_provenance("\n".join(t for t in texts if t), shown, [], s.f.view.reg.checks, (s.task.well,), _message(s.task))
    return list(dict.fromkeys(bad))


def _without(s, got: dict, shown: str) -> dict:
    """The reply without the sentences and the choices that hold a number it was not shown."""
    fine = lambda *texts: not unshown(s, list(texts), shown)
    return {**got, "text": " ".join(x for x in SENTENCE.split(got["text"]) if x.strip() and fine(x)),
            "choices": [c for c in got["choices"] if fine(*c.values())]}


def receive(llm, s, usage, max_tokens: int, trace: dict, place: str = "", model: str = "") -> None:
    """The desk's call: Session.ask_user and ask_choices (a question back or a reply in words, which end the question)
    or the question left to go on, with `read_as` under it where the model worded it in full."""
    s.ask_user, s.ask_status, s.ask_choices = "", "ask_user", []
    if s.scope_chosen:                               # the stretch a question back asked for: that question goes on
        trace["desk"] = {"then": "work", "scope_chosen": True}
        return
    sent = messages(s, place, model)
    shown = "\n".join(m["content"] for m in sent)
    got, how, text, bad, flagged, again, unsaid = None, "ok", "", [], [], "", ""
    for stage in ("desk", "desk_retry"):
        ask = [sent[0], {"role": "user", "content": sent[1]["content"] + ("\n\n" + again if again else "")}]
        text = llm.chat(stage, ask, usage, max_tokens, json_schema=schema())
        got = reading(text)
        bad = unshown(s, [got["text"]] + [x for c in got["choices"] for x in c.values()], shown) if got else []
        flagged += [x for x in bad if x not in flagged]
        if bad:
            again = C.fill("C5", "desk_numbers", numbers=", ".join(bad)).strip()
        elif got and got["then"] == "work" and not s.asks and stage == "desk" and not named(
                got["names"], f"{_message(s.task)}\n{s.earlier}"):      # (an answer to a question back may leave the choice)
            unsaid = got["names"] or "none"
            again = C.fill("C5", "desk_names", names=unsaid).strip()
        elif got:
            break
        how = "retry"
    if got and bad:                                  # still there: what holds them is left out
        got, how = _without(s, got, shown), "cut"
    if got is None or (got["then"] != "work" and not got["text"]):      # not usable: the question goes on as it was asked
        got, how = {"names": "", "then": "work", "text": "", "choices": [], "in_full": ""}, "failed"
    if got["then"] == "ask" and s.asks >= ASKS_IN_A_ROW:
        got = {**got, "then": "work", "text": "", "choices": []}
    if not s.asks or s.picked or _same(got["in_full"], _message(s.task)) or unshown(s, [got["in_full"]], shown):
        got["in_full"] = ""                          # only an answer to a question back needs it: any other message
        #                                              goes on in the user's own words, to the letter
    trace["desk"] = {"reply": (text or "")[:3000], "parse": how, **got, **({"numbers": flagged} if flagged else {}),
                     **({"unsaid": unsaid} if unsaid else {}),
                     **({"asked_before": s.asks} if s.asks else {})}
    if got["then"] == "work":
        s.read_as(got["in_full"])
        return
    s.ask_user, s.ask_choices = got["text"], got["choices"]
    s.ask_status = "ask_user" if got["then"] == "ask" else "reply"
    trace["ask_user"], trace["ask_choices"] = s.ask_user, list(s.ask_choices)
