"""The desk (petroharness.agent.desk): the first call of a question on the user's own well says how to go on: work, ask
the user back, or reply in words. A scripted model on a sample well: which calls are made, what the user gets, what the
later prompts read, and that a question that goes on is worked on exactly as without the desk.

    .venv/bin/python -m pytest tests/agent/test_desk.py -q
"""
import json

import pytest

from petroharness import options
from petroharness.agent import components as C
from petroharness.agent import desk
from petroharness.session import Conversation
from petroharness.session import earlier as E

from _support.model import DONE, ScriptedModel
from _wells import SAMPLES, sample

pytestmark = pytest.mark.data

QUESTION = "What is the mean porosity?"
READ = {"topics": ["porosity"], "named": ["porosity"], "depth": "direct", "scope": []}
LOOK = {"focus": "porosity", "edits": [], "next": [{"stats": {"curves": ["PHIE"]}}], "done": False}
ANSWER = "The porosity is read from the log.\n"
CHOICES = [{"label": "Porosity", "question": "What is the porosity of the interval?"},
           {"label": "Rock", "question": "What rock is the interval made of?"}]


def said(then, text="", choices=(), names="", in_full=""):
    return {"names": names, "then": then, "text": text, "choices": list(choices), "in_full": in_full}


WORK = said("work", names="porosity")
ASK = said("ask", "This is an interval of one well. What would you like to know about it?", CHOICES)
REPLY = said("reply", "Porosity is the share of the rock that is pore space.", CHOICES[:1])


def model(*replies) -> ScriptedModel:
    """The desk's replies in turn, then work; READ reads a direct question, its look opens one result."""
    return ScriptedModel({"desk*": list(replies), "read*": READ, "step_1": LOOK, "step_*": DONE}, default=ANSWER, then=WORK)


@pytest.fixture(autouse=True)
def _no_settings(monkeypatch):
    if not (SAMPLES / "tuhua-7.las").exists():
        pytest.skip("no sample wells")
    for key in ("PETROHARNESS_DATA", "PETROHARNESS_SKILLS", "PETROHARNESS_SET", desk.ABOUT):
        monkeypatch.delenv(key, raising=False)


@pytest.fixture(scope="module")
def cache(tmp_path_factory):
    """One folder of interpreted wells for the module: the sample well is interpreted once."""
    return tmp_path_factory.mktemp("wells")


def conversation(folder, cache, llm, **kw) -> Conversation:
    folder.mkdir()
    (folder / ".cache").symlink_to(cache, target_is_directory=True)
    given = {"formation": "McKee", "tops": sample("formations_tuhua-7.csv"), "figures": False, "max_steps": 4} | kw
    return Conversation.start(sample("tuhua-7"), folder, llm_factory=lambda cfg: llm, **given)


# --- the three ways --------------------------------------------------------------------------------------------------

def test_a_message_that_names_nothing_is_asked_back_and_nothing_is_computed(tmp_path, cache):
    llm = model(ASK)
    turn = conversation(tmp_path / "s", cache, llm).ask("what is this about?")
    assert llm.stages() == ["desk"]                                    # one short call, then the user's turn
    assert (turn.status, turn.answer, turn.choices) == ("ask_user", ASK["text"], CHOICES) and turn.ok
    assert turn.trace["desk"]["then"] == "ask" and turn.trace["ask_choices"] == CHOICES and "read" not in turn.trace
    assert not turn.trace.get("opened") and turn.trace["options"]["front_desk"] is True
    assert "question back, nothing computed" in (turn.folder / "answer.md").read_text()


def test_a_message_that_needs_no_computing_is_answered_in_words(tmp_path, cache):
    llm = model(REPLY)
    turn = conversation(tmp_path / "s", cache, llm).ask("what is porosity?")
    assert llm.stages() == ["desk"] and turn.status == "reply" and turn.ok
    assert turn.answer == REPLY["text"] and turn.choices == CHOICES[:1]
    assert "a reply in words, nothing computed" in (turn.folder / "answer.md").read_text()


def test_a_question_goes_on_to_the_letter_as_it_does_without_the_desk(tmp_path, cache):
    """The desk adds one call before a question about the well and changes none of the calls after it."""
    sent = {}
    for on in (True, False):
        llm = model(said("work", names="porosity", in_full="What is the mean total porosity of McKee?"))
        with options.use(front_desk=on, **{k: True for k in ("every_sample", "interbedded", "interval_values", "short_overview")}):
            turn = conversation(tmp_path / f"s{on}", cache, llm).ask(QUESTION)
        assert turn.status == "ok" and turn.answer.startswith(ANSWER.strip())
        sent[on] = [(c["stage"], c["messages"], c["schema"]) for c in llm.sent]
    assert [s for s, *_ in sent[True]][:2] == ["desk", "read"] and sent[True][1:] == sent[False]


def test_the_desk_is_for_the_users_own_well_and_not_where_every_question_is_investigated(tmp_path, cache):
    assert options.Options().front_desk is False                       # a benchmark question: the measured path
    with options.own_well():
        assert options.get().front_desk is True
    with options.own_well({"every_sample": True}):                     # a conversation saved before the desk was there
        assert options.get().front_desk is False
    llm = model(ASK)
    llm.replies["read*"] = {"topics": ["porosity"], "named": [], "scope": []}
    conversation(tmp_path / "s", cache, llm, direct=False).ask("what is this about?")
    assert "desk" not in llm.stages() and llm.stages()[0] == "read"    # --investigate


# --- the reply, read and checked -------------------------------------------------------------------------------------

@pytest.mark.parametrize("text", ["", "not json", "[]", "{}", json.dumps(said("perhaps", "x")), json.dumps(said("ask")),
                                  json.dumps(said("reply", "  "))])
def test_a_reply_that_says_no_way_to_go_on_is_not_a_reading(text):
    assert desk.reading(text) is None


def test_a_reading_keeps_what_its_way_uses():
    got = desk.reading(json.dumps(said("Work", "left over", CHOICES, names="the  porosity", in_full="What is\nit?")))
    assert got == {"names": "the porosity", "then": "work", "text": "", "choices": [], "in_full": "What is it?"}
    twice = desk.reading(json.dumps(said("ask", "Which?", CHOICES + CHOICES, in_full="no")))
    assert twice["choices"] == CHOICES and twice["in_full"] == ""
    lower = desk.reading(json.dumps(said("ask", "Which?", [{"label": "net pay", "question": "How much net pay?"}])))
    assert lower["choices"][0]["label"] == "Net pay"
    none = desk.reading(json.dumps({"names": "", "then": "ask", "text": "Which?", "choices": [{"label": "a"}, "b"], "in_full": ""}))
    assert none["choices"] == []


def test_a_choice_that_asks_the_user_something_is_left_out():
    """Picked, it would send the user's own question back to them ("What would you like to know?")."""
    to_user = ["What would you like to know about the interval?", "Do you want the porosity?", "Which layer should I look at?",
               "Were you comparing two layers?"]
    kept = ["How did you compute the porosity?", "Can you describe the interval?", "What is the porosity?"]
    got = desk.reading(json.dumps(said("ask", "Which?", [{"label": q, "question": q} for q in to_user[:2] + kept[:2]])))
    assert [c["question"] for c in got["choices"]] == kept[:2]
    assert all(desk.TO_USER.search(q) for q in to_user) and not any(desk.TO_USER.search(q) for q in kept)


def test_a_number_the_desk_was_not_shown_is_asked_for_again_then_left_out(tmp_path, cache):
    """Every number about the well is one the desk was shown: a text with another is sent back with the number named;
    still there, the sentences and choices that hold it go."""
    bad = said("ask", "The porosity is 0.4321 here. What would you like to know?",
               [{"label": "Z", "question": "Why is the porosity 0.4321?"}, *CHOICES])
    llm = model(bad, ASK)
    turn = conversation(tmp_path / "a", cache, llm).ask("hm")
    assert llm.stages() == ["desk", "desk_retry"] and "not shown above: 0.4321" in llm.prompt("desk_retry")
    assert turn.answer == ASK["text"] and turn.trace["desk"]["parse"] == "retry" and turn.trace["desk"]["numbers"] == ["0.4321"]
    llm = model(bad, bad)
    turn = conversation(tmp_path / "b", cache, llm).ask("hm")
    assert turn.answer == "What would you like to know?" and turn.choices == CHOICES and turn.trace["desk"]["parse"] == "cut"
    llm = model(*[said("reply", "It is 0.4321.")] * 2)                 # nothing left of it: the question goes on
    turn = conversation(tmp_path / "c", cache, llm).ask("hm")
    assert llm.stages()[:3] == ["desk", "desk_retry", "read"] and turn.status == "ok" and turn.trace["desk"]["parse"] == "failed"


def test_work_on_something_the_user_did_not_name_is_decided_again(tmp_path, cache):
    """What the desk fills in from the well's lines is not the user's: "work" naming no word of the message is sent back
    once; the second decision stands, whichever it is."""
    guess = said("work", names="McKee, its rock")
    llm = model(guess, ASK)
    turn = conversation(tmp_path / "a", cache, llm).ask("go on then")
    assert llm.stages() == ["desk", "desk_retry"] and "names (McKee, its rock) that are not words of the message" in llm.prompt("desk_retry")
    assert turn.status == "ask_user" and (turn.trace["desk"]["parse"], turn.trace["desk"]["unsaid"]) == ("retry", "McKee, its rock")
    llm = model(said("work"), said("work", names="summarise"))
    turn = conversation(tmp_path / "b", cache, llm).ask("summarise this")
    assert llm.stages()[:3] == ["desk", "desk_retry", "read"] and turn.status == "ok" and turn.trace["desk"]["unsaid"] == "none"


def test_what_is_named_is_read_in_the_message_or_the_conversation():
    assert desk.named("Porosity", "how about the POROSITY?") and desk.named("porosity; sw", "the sw please")
    assert desk.named("孔隙度", "这里的孔隙度是多少") and not desk.named("", "porosity") and not desk.named("the rock", "¿qué es esto?")


def test_a_reply_that_cannot_be_read_twice_leaves_the_question_to_the_investigation(tmp_path, cache):
    llm = model("garbled", "garbled")
    turn = conversation(tmp_path / "s", cache, llm).ask(QUESTION)
    assert llm.stages()[:3] == ["desk", "desk_retry", "read"] and turn.status == "ok"
    assert turn.trace["desk"]["parse"] == "failed" and turn.trace["desk"]["then"] == "work"


# --- what the desk is shown ------------------------------------------------------------------------------------------

def test_the_desk_is_shown_the_well_in_a_few_lines_and_what_the_harness_is(tmp_path, cache):
    llm = model(ASK)
    c = conversation(tmp_path / "s", cache, llm)
    c.place = "page"
    c.ask("hello there")
    system, user = llm.first("desk")
    inv = c.live.f.inv
    assert "THE MESSAGE\nhello there" in user and f"Well {inv.well}" in user
    assert C.text("C5", "desk_first").strip() in user
    assert f"McKee, {round(inv.top, 1):g} to {round(inv.base, 1):g} m" in user and "Manganui" in user    # the file's units
    assert "effective porosity" in user and "PHIE" not in user and "_GROUP_" not in user     # in words
    assert len(user) < 5000 and desk.overview(c.live) in user
    assert C.text("C5", "desk_terms").strip() in system and C.text("C5", "desk_page").strip() in system
    assert C.text("C5", "desk_terminal").strip() not in system and "{" not in system
    assert "K2-Horizon-7B" in system                                  # the model answering, by its name


def test_a_place_that_runs_the_harness_says_what_it_adds(tmp_path, monkeypatch):
    f = tmp_path / "about.txt"
    f.write_text("- This page offers sample wells only.\n")
    monkeypatch.setenv(desk.ABOUT, str(f))
    got = desk.about("page", "M")
    assert got.endswith("- This page offers sample wells only.") and C.text("C5", "desk_page").strip() not in got
    monkeypatch.setenv(desk.ABOUT, str(tmp_path / "none.txt"))
    with pytest.raises(ValueError, match="WHAT: PETROHARNESS_ABOUT names .* FIX:"):
        desk.about()


def test_the_operators_notes_are_not_the_users_message(tmp_path, cache):
    """What the harness says under the question (a lithology the operator gave) is for the investigation: the desk reads
    the user's own words, and a question back offers them again as they were."""
    llm = model(ASK)
    c = conversation(tmp_path / "s", cache, llm, formation_lithology="sandstone")
    c.ask("what is this about?")
    assert llm.prompt("desk").split("THE MESSAGE\n", 1)[1].startswith("what is this about?\n\nReply with")


# --- in a conversation -----------------------------------------------------------------------------------------------

def test_the_next_message_is_read_with_the_question_that_was_put_back(tmp_path, cache):
    """The choices given are shown to the next call; an answer to them goes on with its full wording under it, in every
    later prompt and in the record."""
    full = "What rock is McKee made of?"
    llm = model(ASK, said("work", names="Rock", in_full=full))
    c = conversation(tmp_path / "s", cache, llm)
    c.ask("what is this about?")
    n = len(llm.sent)
    turn = c.ask("the second one please")
    later = llm.sent[n:]
    assert later[0]["stage"] == "desk" and turn.status == "ok"
    assert "You asked the user back (nothing was computed): This is an interval" in later[0]["messages"][-1]["content"]
    assert "The choices you gave: 1. Porosity; 2. Rock" in later[0]["messages"][-1]["content"]
    for call in later[1:]:
        assert f"the second one please\n\n(Read with the conversation, this asks: {full})" in call["messages"][-1]["content"], call["stage"]
    assert c.turns[-1]["read_as"] == full and c.turns[-1]["question"] == "the second one please"
    assert f"(read as: {full})" in E.entry(c.turns[-1])


@pytest.mark.parametrize("typed", ["2", "2.", "rock", "What rock is the interval made of?"])
def test_a_choice_is_picked_by_its_number_its_label_or_its_question(tmp_path, cache, typed):
    llm = model(ASK, said("work", names="rock", in_full="Something else?"))
    c = conversation(tmp_path / "s", cache, llm)
    c.ask("hm")
    turn = c.ask(typed)
    assert turn.question == CHOICES[1]["question"] and turn.status == "ok"
    assert "Read with the conversation" not in llm.last("read")         # a full question: as it stands


def test_a_choice_of_stretch_sets_it(tmp_path, cache):
    """A name the tops file lists twice: the question back offers each listing; its number asks the same question on
    that stretch, with no second look at the message."""
    llm = model(WORK)
    c = conversation(tmp_path / "s", cache, llm)
    back = c.ask("What is the mean gamma ray of the Manganui?")
    assert back.status == "ask_user" and len(back.choices) == 3 and back.trace["desk"]["then"] == "work"
    n = len(llm.sent)
    turn = c.ask("1")
    assert turn.question == "What is the mean gamma ray of the Manganui?" and turn.trace["scope_chosen"] == back.choices[0]["scope"]
    assert llm.sent[n]["stage"] == "read" and turn.trace["desk"] == {"then": "work", "scope_chosen": True}


def test_the_user_is_not_asked_a_third_time_in_a_row(tmp_path, cache):
    llm = model(ASK, ASK, ASK)
    c = conversation(tmp_path / "s", cache, llm)
    for message in ("hm", "well"):
        assert c.ask(message).status == "ask_user"
    assert C.text("C5", "desk_no_more").strip() not in llm.last("desk")
    turn = c.ask("you choose")
    assert C.text("C5", "desk_no_more").strip() in llm.last("desk") and turn.status == "ok"
    assert turn.trace["desk"]["then"] == "work" and turn.trace["desk"]["asked_before"] == 2
    assert E.asked(c.turns) == 0                                       # an answer ends the row


def test_a_resumed_conversation_goes_on_from_the_question_that_was_put_back(tmp_path, cache):
    llm = model(ASK)
    c = conversation(tmp_path / "s", cache, llm)
    c.ask("hm")
    llm2 = model(said("work", names="Rock", in_full="What rock is it?"))
    again = Conversation.resume(tmp_path / "s", key=c.key, llm_factory=lambda cfg: llm2)
    assert again.turns[-1]["choices"] == CHOICES and E.asked(again.turns) == 1
    turn = again.ask("the rock")
    assert "this asks: What rock is it?" in llm2.last("read") and turn.status == "ok"


def test_the_terminal_prints_the_choices_with_their_numbers(tmp_path, cache, capsys):
    from petroharness.session import chat
    c = conversation(tmp_path / "s", cache, model(ASK))
    chat._say(c.ask("hm"))
    out = capsys.readouterr()
    assert out.out == f"{ASK['text']}\n  1. Porosity\n  2. Rock\n" and "a question back, nothing computed" in out.err
