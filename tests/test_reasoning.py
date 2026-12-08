"""The reply split from its reasoning (petroharness.reasoning) for the shapes models, chat templates and servers give,
the same whether the reply is streamed or comes whole: each case through the split itself, through LLM.chat with a
whole reply and through LLM.chat with a reply streamed in small pieces (a marker may arrive cut in two)."""

from types import SimpleNamespace as NS

import pytest

from petroharness import reasoning as R
from petroharness.config import HarnessConfig, ModelConfig
from petroharness.llm import LLM, Usage

pytestmark = pytest.mark.usefixtures("plain_settings")       # a model client: no well, no data settings file

A = "Effective porosity is the connected pore volume, 0.21 v/v here."
# (case, reply field, reasoning field, the reasoning's field name, card's reasoning_end, reply, reasoning, shape)
CASES = [
    ("K2-Horizon, high effort: the server's parser splits it", A, "Plan the answer.", "reasoning", "</ifm|think>",
     A, "Plan the answer.", "field"),
    ("K2-Horizon, medium effort, whole: reasoning left in the reply", "The user asks.</ifm|think>" + A, "", "reasoning",
     "</ifm|think>", A, "The user asks.", "in_reply"),
    ("K2-Horizon, medium effort, streamed: all in the reasoning", "", "The user asks.</ifm|think>\n" + A, "reasoning",
     "</ifm|think>", A, "The user asks.", "in_reasoning"),
    ("K2-Horizon, no card marker: the known marker serves", "", "Need two sentences.</ifm|think>" + A, "reasoning",
     None, A, "Need two sentences.", "in_reasoning"),
    ("Qwen3 without a reasoning parser", "<think>\nPlan.\n</think>\n\n" + A, "", "reasoning", None,
     A, "<think>\nPlan.\n", "in_reply"),
    ("Qwen3 with its parser", A, "Plan.", "reasoning_content", None, A, "Plan.", "field"),
    ("DeepSeek-R1 style: the template opened the reasoning", "Plan.\n</think>\n\n" + A, "", "reasoning", None,
     A, "Plan.\n", "in_reply"),
    ("gpt-oss harmony format without a parser",
     "<|channel|>analysis<|message|>Plan.<|end|><|start|>assistant<|channel|>final<|message|>" + A, "", "reasoning", None,
     A, "<|channel|>analysis<|message|>Plan.<|end|><|start|>assistant", "in_reply"),
    ("a model without reasoning (Gemma)", A, "", "reasoning", None, A, "", "plain"),
    ("Ollama's thinking field", A, "Plan.", "thinking", None, A, "Plan.", "field"),
    ("reasoning cut off before it closed", "<think>\nPlan and plan and", "", "reasoning", None,
     "", "<think>\nPlan and plan and", "unclosed"),
    ("reasoning only, never closed: no reply (the caller asks again)", "", "Still thinking", "reasoning", None,
     "", "Still thinking", "field"),
    ("a marker of the card's own", "Plan.[/REASONING]" + A, "", "reasoning", "[/REASONING]", A, "Plan.", "in_reply"),
    ("a reply of its own is never replaced by the reasoning's tail", A, "Thought.</think>Not this.", "reasoning", None,
     A, "Thought.</think>Not this.", "field"),
]
IDS = [c[0] for c in CASES]


@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_split(case):
    _, content, reasoning, _, end, reply, thought, shape = case
    assert R.split(content, reasoning, end) == (reply, thought, shape)


def _message(content, reasoning, name):
    fields = {k: None for k in R.FIELDS}
    return NS(content=content, **(fields | ({name: reasoning} if reasoning else {})))


class _Whole:
    def __init__(self, content, reasoning, name):
        resp = NS(choices=[NS(message=_message(content, reasoning, name), finish_reason="stop")],
                  usage=NS(prompt_tokens=5, completion_tokens=50))
        self.chat = NS(completions=NS(create=lambda **kw: resp))


class _Streamed:
    """The reasoning, then the reply, each in pieces of 4 characters; every other reasoning piece as a client keeps a
    server's own field (model_extra)."""

    def __init__(self, content, reasoning, name):
        def piece(text, kind, i):
            fields = {k: None for k in R.FIELDS}
            if kind == "content":
                return NS(content=text, model_extra={}, **fields)
            if i % 2:
                return NS(content=None, model_extra={name: text}, **fields)
            return NS(content=None, model_extra={}, **(fields | {name: text}))
        chunks = [NS(choices=[NS(delta=piece(reasoning[i:i + 4], "reasoning", i // 4), finish_reason=None)], usage=None)
                  for i in range(0, len(reasoning), 4)]
        chunks += [NS(choices=[NS(delta=piece(content[i:i + 4], "content", 0), finish_reason=None)], usage=None)
                   for i in range(0, len(content), 4)]
        chunks += [NS(choices=[NS(delta=piece("", "content", 0), finish_reason="stop")], usage=None),
                   NS(choices=[], usage=NS(prompt_tokens=5, completion_tokens=50))]
        self.chat = NS(completions=NS(create=lambda **kw: iter(chunks)))


@pytest.mark.parametrize("streamed", [False, True], ids=["whole", "streamed"])
@pytest.mark.parametrize("case", CASES, ids=IDS)
def test_the_reply_is_the_same_streamed_or_whole(case, streamed):
    _, content, reasoning, name, end, reply, thought, shape = case
    llm = LLM(HarnessConfig(model=ModelConfig(reasoning=True, reasoning_end=end)))
    llm.client = (_Streamed if streamed else _Whole)(content, reasoning, name)
    if streamed:
        llm.stream_to = lambda kind, text: None
    u = Usage()
    assert llm.chat("writer", [], u, 100) == reply
    assert llm.last_reasoning == thought
    assert u.log[-1].get("reasoning_split") == (None if shape in ("field", "plain") else shape)   # the log says where


def test_the_cards_marker_is_tried_first_and_every_known_one_after():
    assert R.markers("</end>")[0] == "</end>" and set(R.END_MARKERS) <= set(R.markers("</end>"))
    assert R.markers("</think>").count("</think>") == 1 and R.markers(None) == R.END_MARKERS
    assert R.split("a</think>b</ifm|think>c", "", None).reply == "c"        # the last marker in the text ends it
