"""The component texts as a question on lithology layers reads them (well.words.say): what the prompts of such a
question are compared with. Same calls as petroharness.agent.components: text, prompt, fill; say for a text of any
other origin (the brief, a guide, the index)."""
from __future__ import annotations

from petroharness.agent import components as C
from petroharness.well import words


def say(value):
    """A text, or every text in a dict or list, in the layers' words."""
    if isinstance(value, str):
        return words.say(value, words.LAYERS)
    if isinstance(value, dict):
        return {k: say(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(say(v) for v in value)
    return value


def text(*a, **kw):
    return say(C.text(*a, **kw))


def prompt(*a, **kw):
    return say(C.prompt(*a, **kw))


def fill(*a, **kw):
    return say(C.fill(*a, **kw))
