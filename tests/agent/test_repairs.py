"""agent.repairs: a repair round's request for the checker's findings, and, for a repair as patches, where the findings
stand and how the reply is placed. The repair node's use of them is tested in test_investigation_end_and_repair.py.

    .venv/bin/python -m pytest tests/agent/test_repairs.py -q
"""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "src")]
from petroharness.agent import components as C, repairs  # noqa: E402
from petroharness.agent.repairs import (Findings, edits_of, kept, passage_block, passages,  # noqa: E402
                                        patch_request, place, place_edits, place_old_new, put, request, where_said)

DRAFT = "## Answer\nNet pay is 987.654 m thick [E1].\n\n## Conclusions\nPay holds 987.654 m."


def test_findings_are_read_from_a_verify_round_and_named_up_to_their_cap():
    rnd = {"round": 0, "unsupported": [str(i) for i in range(20)], "process": ["the step"], "contradictions": [],
           "leaks": ["TODO"]}
    f = Findings.of(rnd)
    assert (f.bad, f.talk, f.contra, f.notes, f.names) == (rnd["unsupported"], ["the step"], [], ["TODO"], [])
    assert f.named("bad") == rnd["unsupported"][:repairs.NAMED["bad"]] and len(f.named("bad")) == 12


def test_the_request_names_each_kind_of_finding_and_asks_for_the_whole_answer():
    assert request(Findings(), DRAFT) == ""
    ask = request(Findings(bad=["987.654"], talk=["the investigation"], names=[("PHIE_X", "PHIE")]), DRAFT)
    assert '987.654 (in "Net pay is 987.654 m thick [E1].")' in ask              # where it first stands
    assert "'the investigation'" in ask and "PHIE_X (the record holds PHIE)" in ask
    assert ask.endswith(C.text("C2", "repair_keep"))                         # the whole answer again
    assert "(in " not in request(Findings(bad=["987.654"]), DRAFT, locate=False)
    assert where_said(DRAFT, "987") == "" and where_said(DRAFT, "987.654") == "Net pay is 987.654 m thick [E1]."


def test_a_patch_request_quotes_every_place_or_asks_for_old_and_new_text():
    ask, spans = patch_request(Findings(bad=["987.654"]), DRAFT)
    assert [DRAFT[a:b] for a, b in spans] == ["Net pay is 987.654 m thick [E1].", "Pay holds 987.654 m."]
    assert "P1: Net pay is 987.654 m thick [E1]." in ask and "(in " not in ask
    ask, spans = patch_request(Findings(contra=["WHAT: the answer cites PHIE_CC."]), DRAFT)
    assert spans == [] and '"old"' in ask and "P1" not in ask                  # nothing to quote: old and new text
    assert patch_request(Findings(), DRAFT) == ("", [])


@pytest.mark.parametrize("edits,placed,text", [
    ([{"old": "Net pay is 987.654 m thick [E1].", "new": "Net pay is set in the listed zones [E1]."}], 1,
     "## Answer\nNet pay is set in the listed zones [E1].\n\n## Conclusions\nPay holds 987.654 m."),
    ([{"old": "Pay holds\n987.654   m.", "new": "Pay holds the listed zones."}], 1,          # spacing read loosely
     "## Answer\nNet pay is 987.654 m thick [E1].\n\n## Conclusions\nPay holds the listed zones."),
    ([{"old": "not in the answer", "new": "x"}, {"old": "", "new": "y"}, "z", {"old": 1, "new": "w"}], 0, DRAFT),
    (None, 0, DRAFT),
])
def test_place_old_new(edits, placed, text):
    got, n, missed = place_old_new(DRAFT, edits)
    assert (got, n) == (text, placed)
    assert missed == (["not in the answer"] if edits and isinstance(edits[0], dict) and edits[0]["old"] == "not in the answer" else [])


@pytest.mark.parametrize("reply,edits", [
    ('{"edits": [{"old": "a", "new": "b"}]}', [{"old": "a", "new": "b"}]),
    ('Here:\n```json\n{"edits": [{"old": "a", "new": "b"}]}\n```', [{"old": "a", "new": "b"}]),
    ('{"edits": "a"}', None), ("no json", None), ("", None),
])
def test_edits_of(reply, edits):
    assert edits_of(reply) == edits


def test_passages_quote_every_place_a_finding_stands():
    spans = passages(DRAFT, Findings(bad=["987.654"]))
    assert [DRAFT[a:b] for a, b in spans] == ["Net pay is 987.654 m thick [E1].", "Pay holds 987.654 m."]
    text = "Zone Z1 [E11] holds 11 samples; the investigation found 11 more. Z2 has none."
    got = [text[a:b] for a, b in passages(text, Findings(bad=["11"], talk=["the investigation"]))]
    assert got == ["Zone Z1 [E11] holds 11 samples", "the investigation found 11 more"]      # not inside E11
    assert [text[a:b] for a, b in passages(text, Findings(bad=["11", "found"]))] == got[:1] + ["the investigation found 11 more"]
    assert passages(text, Findings(names=[("PHIE_X", "PHIE")])) == [] and passages("", Findings(bad=["1"])) == []
    long = "Lead. " + "word " * 60 + "SW is 0.987 here " + "word " * 60 + "end. Next."
    (a, b), = passages(long, Findings(bad=["0.987"]))
    assert long[a:b] == long[6:-7]                     # its whole clause: a new text replaces it, so none is left behind
    assert where_said(long, "0.987") != long[6:-7] and "SW is 0.987 here" in where_said(long, "0.987")   # a pointer


def test_a_patch_to_a_long_clause_leaves_none_of_the_old_clause_behind():
    """A place cut short invited the new text to finish the sentence, and the old end stayed after it ("... 87.5661 and
    100.6097 API. and 100.6097 API (n 30, 18, 20).")."""
    draft = ("## Answer\nBy the map's depth ranges, the Ness Fm (2841-2865 m) contains Z1-Z3, with GR means 47.6636, "
             "87.5661 and 100.6097 API (n 30, 18, 20).\n\n## Conclusions\nok.")
    spans = passages(draft, Findings(talk=["the map"]))
    new = "The Ness Fm tops-file range (2841-2865 m) contains Z1-Z3, with GR means 47.6636, 87.5661 and 100.6097 API."
    got, n, miss = place_edits(draft, spans, [{"passage": "P1", "new": new}])
    assert n == 1 and not miss and got == f"## Answer\n{new}\n\n## Conclusions\nok."


def test_passages_join_overlapping_places_and_keep_at_most_sixteen():
    text = "SW 0.31 and PHIE 0.27 [E2]. " + " ".join(f"Row {i} holds {100 + i}." for i in range(30))
    assert [text[a:b] for a, b in passages(text, Findings(bad=["0.31", "0.27"]))] == ["SW 0.31 and PHIE 0.27 [E2]"]
    many = Findings(bad=[str(100 + i) for i in range(30)])
    assert len(passages(text, many)) == min(repairs.PASSAGES, repairs.NAMED["bad"])          # the request's 12 first
    assert len(passages(text, Findings(bad=[str(100 + i) for i in range(12)], talk=[f"Row {i} " for i in range(12, 20)]))) == repairs.PASSAGES


@pytest.mark.parametrize("edits,placed,missed,text", [
    ([{"passage": "P2", "new": "Pay holds the listed zones."}, {"passage": "P1", "new": "Net pay is set [E1]."}], 2, [],
     "## Answer\nNet pay is set [E1].\n\n## Conclusions\nPay holds the listed zones."),
    ([{"passage": "2", "new": "Pay holds the zones."}, {"passage": "P9", "new": "x"}, {"old": "## Answer", "new": "## A"}],
     2, ["passage P9"], "## A\nNet pay is 987.654 m thick [E1].\n\n## Conclusions\nPay holds the zones."),
    ([{"passage": "P1"}, "z"], 0, [], DRAFT),
])
def test_place_edits_by_the_quoted_place_then_as_old_and_new(edits, placed, missed, text):
    got, n, miss = place_edits(DRAFT, passages(DRAFT, Findings(bad=["987.654"])), edits)
    assert (got, n, miss) == (text, placed, missed)


def test_place_reads_the_reply_and_places_its_edits():
    spans = passages(DRAFT, Findings(bad=["987.654"]))
    reply = '{"edits": [{"passage": "P2", "new": "Pay holds the listed zones."}]}'
    assert place(DRAFT, spans, reply) == (DRAFT.replace("Pay holds 987.654 m.", "Pay holds the listed zones."),
                                          [{"passage": "P2", "new": "Pay holds the listed zones."}], 1, [])
    assert place(DRAFT, spans, "no json") == (DRAFT, None, 0, [])


@pytest.mark.parametrize("text,a,b,new,place,got", [
    ("A; B is 1. C", 3, 9, "P1: B is 2", 1, "A; B is 2. C"),                     # the place's number left out
    ("A; B is 1. C", 3, 9, "**P1:** B is 2", 1, "A; B is 2. C"),
    ("A; B is 1. C", 3, 9, "P2: B is 2", 1, "A; P2: B is 2. C"),                 # only the place's own number
    ("A; B is 1. C", 3, 9, "P1: B is 2", 0, "A; P1: B is 2. C"),                 # an old/new edit names no place
    ("P10: 0.12 here. C", 0, 14, "P10: 0.13 here", 10, "P10: 0.13 here. C"),     # a P10 percentile stays
    ("A; B is 1. C", 3, 9, "B is 2.", 1, "A; B is 2. C"),                        # the sentence's stop, once
    ("A; B is 1; C", 3, 9, "B is 2;", 1, "A; B is 2; C"),
    ("A; B is 1. C", 3, 9, "B is 2;", 1, "A; B is 2;. C"),                       # a different stop is the model's
    ("A; B is 1\nC", 3, 9, "B is 2.", 1, "A; B is 2.\nC"),
])
def test_put_fits_the_new_text_to_its_place(text, a, b, new, place, got):
    assert text[a:b] in ("B is 1", "P10: 0.12 here") and put(text, a, b, new, place) == got


def test_a_reply_that_numbers_its_new_text_or_closes_it_with_a_stop_is_placed_clean():
    text = "Zone Z1 holds 987.654 m. Z2 holds none."
    spans = passages(text, Findings(bad=["987.654"]))
    assert [text[a:b] for a, b in spans] == ["Zone Z1 holds 987.654 m"]
    got, n, _ = place_edits(text, spans, [{"passage": "P1", "new": "P1: Zone Z1 holds the listed zones."}])
    assert (got, n) == ("Zone Z1 holds the listed zones. Z2 holds none.", 1)


def test_kept_names_what_the_checker_finds_again_after_a_patch_round():
    before = Findings(bad=["0.8654", "15.5676"], talk=["the investigation"], names=[("PHIE_X", "PHIE")])
    assert kept(before, Findings()) == []
    assert kept(before, Findings(bad=["0.8654", "0.11"])) == ["0.8654"]                    # 0.11 is new: not kept
    assert kept(before, Findings(talk=["the investigation"], names=[["PHIE_X", "PHIE"]])) == [
        "the investigation", '["PHIE_X", "PHIE"]']                                         # a pair read either way


def test_the_passage_block_numbers_the_places():
    block = passage_block(DRAFT, passages(DRAFT, Findings(bad=["987.654"])))
    assert "P1: Net pay is 987.654 m thick [E1].\nP2: Pay holds 987.654 m." in block and passage_block(DRAFT, []) == ""
    assert block.rstrip().endswith("The rest of the answer stays as it is.") and '"passage": "P1"' in block
