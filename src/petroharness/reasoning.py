"""Where a model's reasoning ends and its reply begins: the one place a reply is split from its reasoning (llm.LLM.chat,
for every call, streamed or not).

Models, chat templates and servers hand the two back in different shapes, and one model gives different shapes by how
it is served, whether the reply is streamed and how hard it thinks. The shapes (SHAPES), each seen on a served model:
  field         the reply in the reply field, the reasoning in a field of its own (FIELDS): a server's reasoning
                parser that knows the template's markers (K2-Horizon-7B at high effort, streamed or not)
  in_reply      the reasoning in the reply field, closed by an end marker, the reply after it: a server without a
                reasoning parser, or one whose parser does not know a reduced-thinking marker (K2-Horizon-7B at medium
                and low effort, not streamed)
  in_reasoning  the reply field empty and everything in the reasoning field, the reply after the end marker: a
                streaming parser that opened the reasoning and never saw it close (K2-Horizon-7B at medium and low
                effort, streamed; measured 2026-12-08, gaps/uiux/effort_split_probe.py)
  unclosed      reasoning opened in the reply field and never closed (cut off at the token limit): no reply, so the
                caller asks again as after an empty reply
  plain         no reasoning anywhere: the reply as it came
The end markers: the model card's `reasoning_end` first, then those chat templates commonly use (END_MARKERS); where
several appear, the last one in the text ends the reasoning. A model whose template uses another marker declares it in
its card. A reply field that holds text after the reasoning field is never replaced by the reasoning's tail.
"""

from __future__ import annotations

import re
from typing import NamedTuple, Optional

# the fields a server puts the reasoning in: vLLM and SGLang `reasoning` (and `reasoning_content` before), llama.cpp's
# server `reasoning_content`, Ollama's `thinking`
FIELDS = ("reasoning", "reasoning_content", "thinking")
# the markers that end a reasoning in the templates of common open models: <think>...</think> (Qwen3, DeepSeek-R1,
# QwQ and many more), <thinking>...</thinking>, K2-Horizon's <ifm|think>...</ifm|think>, and the harmony format's
# final channel (gpt-oss), whose reply follows the marker
END_MARKERS = ("</think>", "</thinking>", "</ifm|think>", "<|channel|>final<|message|>")
# a reasoning opened in the reply field: these at its very start (K2-Horizon's reduced-thinking openers included)
_OPENED = re.compile(r"\s*(?:<think>|<thinking>|<ifm\|think(?:_fast|_faster)?>|<\|channel\|>analysis)")

SHAPES = ("field", "in_reply", "in_reasoning", "unclosed", "plain")


class Split(NamedTuple):
    reply: str
    reasoning: str
    shape: str        # one of SHAPES


def field_of(obj) -> str:
    """The reasoning a message or a streamed delta carries, in whichever of FIELDS its server uses, also when the
    client keeps the server's field as an extra (model_extra)."""
    extra = getattr(obj, "model_extra", None) or {}
    for name in FIELDS:
        text = getattr(obj, name, None) or extra.get(name)
        if isinstance(text, str) and text:
            return text
    return ""


def markers(card_end: Optional[str] = None) -> tuple:
    """The end markers in the order they are tried: the card's, then END_MARKERS."""
    return ((card_end,) if card_end else ()) + tuple(m for m in END_MARKERS if m != card_end)


def _cut(text: str, ends: tuple) -> Optional[tuple]:
    """(before, after) the last end marker in the text, or None without one."""
    at, end = max(((text.rfind(e), e) for e in ends), key=lambda x: x[0], default=(-1, ""))
    return (text[:at], text[at + len(end):]) if at >= 0 else None


def split(content: Optional[str], reasoning: Optional[str] = "", card_end: Optional[str] = None) -> Split:
    """The reply and the reasoning of one completion, from its reply field (`content`) and its reasoning field."""
    content, reasoning, ends = content or "", reasoning or "", markers(card_end)
    if (cut := _cut(content, ends)) is not None:
        return Split(cut[1].lstrip(), (reasoning + "\n" if reasoning else "") + cut[0], "in_reply")
    if not content.strip() and (cut := _cut(reasoning, ends)) is not None:
        return Split(cut[1].lstrip(), cut[0], "in_reasoning")
    if _OPENED.match(content):
        return Split("", (reasoning + "\n" if reasoning else "") + content, "unclosed")
    return Split(content, reasoning, "field" if reasoning else "plain")
