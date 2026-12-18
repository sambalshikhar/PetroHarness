"""Questions asked through the web UI's API end to end, with a stand-in model on a sample well (data): the three
interval forms; the live events (each model call, the results the model read); the saved run (inputs, events,
answer, trace), its rating and the record its replay plays; the queue. And what the UI must not do: change a prompt,
or show a result other than the one the model read.

    PETROHARNESS_SAMPLE_LAS=<folder of tuhua-7.las> python -m pytest tests/ui -q
"""
import json
import sys
import threading
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_ui_server import serve
from ui_stub import StubModel

from petroharness.ui import server as U

from _wells import SAMPLES  # noqa: E402  (Petrophys's sample files; PETROHARNESS_SAMPLE_LAS for a folder of them)
LAS, TOPS = SAMPLES / "tuhua-7.las", SAMPLES / "formations_tuhua-7.csv"
QUESTION = "How does porosity vary in this interval, and how shaly is it?"
WINDOW = {"mode": "depths", "top": 600, "base": 700, "unit": "m", "name": "test window"}

pytestmark = pytest.mark.data


@pytest.fixture(scope="module")
def env():
    if not LAS.exists() or not TOPS.exists():
        pytest.skip(f"no sample wells at {SAMPLES} (PETROHARNESS_SAMPLE_LAS)")
    mp = pytest.MonkeyPatch()
    for key in ("PETROHARNESS_DATA", "PETROHARNESS_SKILLS"):     # the settings are built from the LAS
        mp.delenv(key, raising=False)
    yield
    mp.undo()


@pytest.fixture(scope="module")
def ui(env, tmp_path_factory):
    app = U.App(tmp_path_factory.mktemp("ui") / "runs", workers=3, model_factory=lambda cfg: StubModel(cfg))
    srv, client = serve(app)
    yield app, client
    srv.shutdown()
    srv.server_close()


def wait(client, run_id, timeout=600):
    """Poll as the page does; the events gathered and the last view."""
    events, since, t0 = [], 0, time.time()
    while time.time() - t0 < timeout:
        status, view = client.json(f"/api/job/{run_id}?since={since}")
        assert status == 200, view
        events += view["events"]
        since = view["n_events"]
        if view["status"] not in ("queued", "running"):
            return events, view
        time.sleep(0.3)
    raise AssertionError(f"{run_id} did not finish in {timeout} s")


def ask(client, interval):
    status, got = client.json("/api/ask", {"las": str(LAS), "question": QUESTION, "interval": interval})
    assert status == 200, got
    events, view = wait(client, got["id"])
    assert view["status"] == "done", view.get("error")
    return got, events, view


@pytest.mark.parametrize("form", ["tops", "depths", "whole"])
def test_the_three_interval_forms(ui, form):
    app, c = ui
    interval = {"tops": {"mode": "tops", "tops": str(TOPS), "formation": "mount messenger"}, "depths": WINDOW,
                "whole": {"mode": "whole"}}[form]
    got, events, view = ask(c, interval)
    res = view["result"]
    iv = res["interval"]
    if form == "tops":
        assert (iv["name"], iv["top"], iv["base"], iv["unit"]) == ("Mount Messenger", 590.55, 873.8616, "m")
        assert iv["from"] == "tops file formations_tuhua-7.csv, base: stated base"
        assert view["label"] == "mount messenger"
    elif form == "depths":
        assert iv["name"] == "test window" and iv["unit"] == "m" and 600 <= iv["top"] < 601 and 699 < iv["base"] <= 700
        assert iv["from"] == "depths given"
    else:
        assert iv["name"] == "whole well" and iv["from"] == "the whole log (no formation or depths given)"
        assert view["label"] == "whole well"
    assert iv["samples"] > 100
    # the answer: the repaired draft with the zone table in place
    assert "Porosity is read zone by zone in the table." in view["answer"] and "{{ZONE_TABLE}}" not in view["answer"]
    assert res["read"]["topics"] == ["porosity", "shale_clay"] and res["claims"] and res["opened"]
    assert res["skills"]["library"] == "researched" and res["status"] == "ok" and res["usage"]["calls"] >= 6
    assert res["steps"][0]["edits"][0] == {"op": "add", "point": 1, "grade": "hypothesis", "text": "Porosity varies by zone"}
    assert res["steps"][0]["actions"] and res["points"][0].startswith("How porous is the interval")
    # the live events: each model call as it happened, the results the model read
    phases = [e["name"] for e in events if e["kind"] == "phase"]
    assert phases == ["queued", "started", "interpreting", "finished"]
    calls = [(e["type"], e.get("number")) for e in events if e["kind"] == "call"]
    assert calls[:2] == [("desk", None), ("read", None)] and ("step", 1) in calls and ("step", 2) in calls
    assert ("settle", None) in calls and ("writer", None) in calls and ("repair", 1) in calls
    replies = {e["n"]: e for e in events if e["kind"] == "reply"}
    assert len(replies) == len(calls) and all("seconds" in r for r in replies.values())
    step1 = next(e for e in events if e["kind"] == "reply" and e["stage"] == "step_1")
    assert step1["focus"] == "porosity and shale by zone" and "guide porosity" in step1["next"]
    repair = next(e for e in events if e["kind"] == "call" and e["type"] == "repair")
    assert "0.987654" in repair["findings"]
    shown = {i["id"] for e in events if e["kind"] == "results" for i in e["items"]}
    assert {o["id"] for o in res["opened"]} <= shown                    # every opened result reached the page
    # the interval's logs, once Petrophys has read the well and before the first model call
    kinds = [e["kind"] for e in events]
    assert kinds.count("well") == 1 and kinds.index("well") < kinds.index("call")
    well = next(e for e in events if e["kind"] == "well")
    assert "error" not in well and well["samples"] == iv["samples"] and well["unit"] == iv["unit"]
    assert [(z["zone"], z["lithology"]) for z in well["zones"]] == [(z["zone"], z["lithology"]) for z in res["zones"]]
    plotted = {c["name"]: c for t in well["tracks"] for c in t["curves"]}
    assert {"VCL", "PHIE", "SW", "PERM"} <= set(plotted) and plotted["PHIE"]["source"] == "Petrophys"
    assert all(len(c["values"]) == len(well["depth"]) for c in plotted.values())
    assert well["depth"] == sorted(well["depth"]) and well["lithology"]
    ts = [e["t"] for e in events]
    assert ts == sorted(ts)
    # saved: the run's record, answer.md and trace.json (petroharness.ask's files)
    folder = app.store.root / got["id"]
    rec = json.loads((folder / "run.json").read_text())
    assert rec["status"] == "done" and rec["answer"] == view["answer"] and rec["events"] == events
    assert rec["inputs"]["interval"] == interval and rec["result"]["interval"] == iv
    trace = json.loads((folder / "trace.json").read_text())
    assert trace["ask"]["interval"] == iv and trace["answer"] == view["answer"]
    assert (folder / "answer.md").read_text().startswith("# tuhua-7: ")
    assert (folder / ".cache").is_symlink()                             # interpreted wells shared between runs


def test_interpretation_settings_preview_and_run(ui):
    """The settings panel's endpoints: the settings and their defaults; a preview of the interval under a zone rule
    (a smaller minimum keeps at least as many zones); a question asked with settings runs under them and records them;
    settings that cannot be used are refused before the queue."""
    app, c = ui
    status, schema = c.json("/api/settings")
    assert status == 200 and schema["groups"][0]["key"] == "zones"
    inputs = {"las": str(LAS), "interval": {"mode": "tops", "tops": str(TOPS), "formation": "Mount Messenger"}}
    status, base = c.json("/api/preview", inputs)
    assert status == 200 and base["zones"] and base["unit"] in ("m", "ft"), base
    assert base["used"]["a"]["step"] == "saturation"                       # what Petrophys took on this well
    status, finer = c.json("/api/preview", {**inputs, "interpretation": {"zone_min_thickness_m": 0.3}})
    assert status == 200 and len(finer["zones"]) >= len(base["zones"]) and finer["min_thickness"] < base["min_thickness"]
    status, bad = c.json("/api/preview", {**inputs, "interpretation": {"sw_model": "nope"}})
    assert status == 400 and "sw_model" in bad["error"]
    status, got = c.json("/api/ask", {**inputs, "question": QUESTION, "interpretation": {"zone_min_thickness_m": 0.3}})
    assert status == 200, got
    _, view = wait(c, got["id"])
    assert view["status"] == "done", view.get("error")
    assert view["inputs"]["interpretation"] == {"zone_min_thickness_m": 0.3}
    assert len(view["result"]["zones"]) == len(finer["zones"])
    status, bad = c.json("/api/ask", {**inputs, "question": QUESTION, "interpretation": {"zone_vcl_bands": [0.7, 0.2]}})
    assert status == 400 and "zone_vcl_bands" in bad["error"]


def test_a_run_is_listed_rated_and_replayable(ui):
    app, c = ui
    got, events, view = ask(c, WINDOW)
    run_id = got["id"]
    status, listed = c.json("/api/runs")
    assert status == 200 and run_id in [r["id"] for r in listed]
    status, rating = c.json(f"/api/rate/{run_id}", {"verdict": "partly", "note": "zone 2 is right"})
    assert status == 200 and rating["verdict"] == "partly"
    status, rec = c.json(f"/api/run/{run_id}")
    assert status == 200 and rec["rating"]["note"] == "zone 2 is right"
    assert next(r for r in c.json("/api/runs")[1] if r["id"] == run_id)["verdict"] == "partly"
    status, bad = c.json(f"/api/rate/{run_id}", {"verdict": "great"})
    assert status == 400 and "verdict" in bad["error"]
    # the replay (#replay=<id>&speed=N) plays the saved record's events: all of them, in order, then its answer
    app.jobs.pop(run_id)                                                 # as after a restart: read from the folder
    status, saved = c.json(f"/api/run/{run_id}")
    assert saved["events"] == events and saved["answer"] == view["answer"] and saved["result"] == view["result"]
    last = saved["events"][-1]
    assert (last["kind"], last["name"], last["status"]) == ("phase", "finished", "done")
    status, job = c.json(f"/api/job/{run_id}?since=3")
    assert job["events"] == events[3:] and job["n_events"] == len(events)
    for name, ctype in (("answer.md", "text/markdown"), ("trace.json", "application/json")):
        status, kind, body = c.get(f"/api/run/{run_id}/{name}")
        assert status == 200 and kind.startswith(ctype) and body


def test_the_log_viewer_reads_a_run(ui):
    """The log viewer's two reads of a run (/logview, /logdata): every curve with a value, told apart as measured (in
    the LAS) or computed by Petrophys; the tracks to start with; a depth window thinned to the points asked for, and in
    full detail once it is narrow; the whole well beside the interval."""
    app, c = ui
    got, events, view = ask(c, WINDOW)
    rid = got["id"]
    status, idx = c.json(f"/api/run/{rid}/logview")
    assert status == 200, idx
    assert idx["extent"] == "interval" and idx["unit"] == "m" and 600 <= idx["top"] < 601 and 699 < idx["base"] <= 700
    names = {x["name"]: x for x in idx["curves"]}
    assert {x["source"] for x in idx["curves"]} == {"LAS", "Petrophys"}            # both kinds, each marked
    assert names["VCL"]["source"] == "Petrophys" and names["VCL"]["kind"] == "curve" and len(names["VCL"]["scale"]) == 2
    assert names["NET_PAY"]["kind"] == "flag" and "DEPT" not in names
    assert any(t["log"] for t in idx["tracks"]) and all(c["name"] in names for t in idx["tracks"] for c in t["curves"])
    flags = {f["name"]: f for f in idx["flags"]}                                   # every flag, in plain words, with its colour
    assert flags["NET_PAY"]["label"] == "Net pay" and flags["NET_PAY"]["color"].startswith("#") and 0 <= flags["NET_PAY"]["share"] <= 100
    assert {r["lithology"] for r in idx["lithology"]} <= set(idx["liths"])          # every lithology with its look
    half = idx["step"] / 2 + 1e-3                                                    # one's own well: every sample in a layer
    for above, below in zip(idx["zones"], idx["zones"][1:]):
        assert below["top"] - above["base"] <= 2 * half, (above, below)
    assert all(z["samples"] > 0 and z["thickness"] > 0 for z in idx["zones"])
    assert idx["zones"] and idx["lithology"] and idx["made"]["lithology"]["source"]
    measured = next(x["name"] for x in idx["curves"] if x["source"] == "LAS" and x["kind"] == "curve")
    status, coarse = c.json(f"/api/run/{rid}/logdata?top={idx['top']}&base={idx['base']}&points=50&curves={measured},VCL,NET_PAY,NO_SUCH")
    assert status == 200 and coarse["samples"] == idx["samples"] and coarse["every"] > 1
    assert len(coarse["depth"]) <= 51 and set(coarse["values"]) == {measured, "VCL", "NET_PAY"}        # an unknown name left out
    assert all(len(v) == len(coarse["depth"]) for v in coarse["values"].values())
    status, fine = c.json(f"/api/run/{rid}/logdata?top=650&base=652&points=1500&curves=VCL")
    assert status == 200 and fine["every"] == 1 and len(fine["depth"]) == fine["samples"] > 5            # every sample
    assert all(650 <= d <= 652 for d in fine["depth"]) and fine["depth"] == sorted(fine["depth"])
    status, well = c.json(f"/api/run/{rid}/logview?extent=well")
    assert status == 200 and well["top"] < idx["top"] and well["base"] > idx["base"] and well["samples"] > idx["samples"]
    assert c.json(f"/api/run/{rid}/logdata?top=x&base=1")[0] == 400 and c.json(f"/api/run/{rid}/logview?extent=moon")[0] == 400


def test_the_users_zones_reach_the_plot_and_the_log_viewer(ui, tmp_path):
    """A question asked with a zones file: the plot's zones are the user's, each with its name beside its id, and the
    plot says they are the user's and from which file; the log viewer of the run is framed by the same zones (it once
    drew the lithology zones under the same ids)."""
    app, c = ui
    zones = tmp_path / "layers.csv"
    zones.write_text("zone,top,bottom\nUpper,610,640\nLower,650,690\n")
    status, got = c.json("/api/ask", {"las": str(LAS), "question": QUESTION, "interval": WINDOW, "zones": str(zones)})
    assert status == 200, got
    events, view = wait(c, got["id"])
    assert view["status"] == "done", view.get("error")
    well = next(e for e in events if e["kind"] == "well")
    assert [(z["zone"], z["name"]) for z in well["zones"]] == [("Z1", "Upper"), ("Z2", "Lower")]
    assert well["made"]["zone_rule"]["user"] is True and well["made"]["zone_rule"]["file"] == "layers.csv"
    assert {r["lithology"] for r in well["lithology"]}.isdisjoint({"Upper", "Lower"})      # the lithology column: the well's own
    status, idx = c.json(f"/api/run/{got['id']}/logview")
    assert status == 200, idx
    assert [(z["zone"], z["name"]) for z in idx["zones"]] == [("Z1", "Upper"), ("Z2", "Lower")]
    assert idx["made"]["zone_rule"]["user"] is True
    _, plain, _ = ask(c, WINDOW)                                                           # without a zones file: no names
    plain_well = next(e for e in plain if e["kind"] == "well")
    assert all("name" not in z for z in plain_well["zones"]) and not plain_well["made"]["zone_rule"]["user"]


def test_the_queue(env, tmp_path):
    gate = threading.Event()
    app = U.App(tmp_path / "runs", workers=1, model_factory=lambda cfg: StubModel(cfg, gate=gate))
    srv, c = serve(app)
    try:
        ids = [c.json("/api/ask", {"las": str(LAS), "question": QUESTION, "interval": WINDOW})[1]["id"] for _ in range(2)]
        t0 = time.time()
        while not any(e["kind"] == "call" for e in app.jobs[ids[0]].events) and time.time() - t0 < 300:
            time.sleep(0.2)
        first, second = c.json(f"/api/job/{ids[0]}")[1], c.json(f"/api/job/{ids[1]}")[1]
        assert first["status"] == "running" and second["status"] == "queued" and second["queue_position"] == 1
        assert c.json("/api/config")[1]["queued"] == 1 and c.json("/api/config")[1]["running"] == 1
        gate.set()
        for run_id in ids:
            assert wait(c, run_id)[1]["status"] == "done"
    finally:
        gate.set()
        srv.shutdown()
        srv.server_close()


def test_a_question_is_stopped_from_the_page_and_its_conversation_goes_on(env, tmp_path):
    """The composer's Stop: POST /api/stop/<id>. A question still waiting is taken off the queue. One running is told
    to stop: the call in flight is left and no other is made, and the run ends "stopped", with no answer and no
    error, as a question of its conversation. The next question follows it and is shown that it was not answered."""
    gate, log = threading.Event(), []
    app = U.App(tmp_path / "runs", workers=1, model_factory=lambda cfg: StubModel(cfg, gate=gate, log=log))
    srv, c = serve(app)
    try:
        ids = [c.json("/api/ask", {"las": str(LAS), "question": QUESTION, "interval": WINDOW})[1]["id"] for _ in range(2)]
        t0 = time.time()
        while not any(e["kind"] == "call" for e in app.jobs[ids[0]].events) and time.time() - t0 < 300:
            time.sleep(0.2)
        assert c.json(f"/api/stop/{ids[1]}", {}) == (200, {"id": ids[1], "status": "stopped"})     # waiting: off the queue
        second = c.json(f"/api/job/{ids[1]}")[1]
        assert second["status"] == "stopped" and not second["error"] and c.json("/api/config")[1]["queued"] == 0
        assert c.json(f"/api/stop/{ids[0]}", {}) == (200, {"id": ids[0], "status": "stopping"})    # running: told to stop
        assert c.json(f"/api/job/{ids[0]}")[1]["status"] == "running"
        gate.set()                                               # the call in flight comes back; the next is not made
        events, first = wait(c, ids[0])
        assert first["status"] == "stopped" and first["answer"] == "" and not first["error"]
        assert [e["name"] for e in events if e["kind"] == "phase"][-2:] == ["stopping", "finished"]
        assert [e["stage"] for e in events if e["kind"] == "call"] == ["desk"]         # no step was asked
        assert first["conversation"]["turn"] == 1 and first["conversation"]["thread"][0]["status"] == "stopped"
        assert first["result"]["status"] == "stopped" and not first["result"].get("traceback")
        session = app.store.folder(ids[0]) / "session"
        ends = [json.loads(x) for x in (session / "log.jsonl").read_text().splitlines() if '"turn_end"' in x]
        assert [e["status"] for e in ends] == ["stopped"]
        listed = {r["id"]: r["status"] for r in c.json("/api/runs")[1]}
        assert listed[ids[0]] == "stopped" and listed[ids[1]] == "stopped"
        # a stopped question that entered its conversation is followed by the next one
        n = len(log)
        status, got = c.json("/api/ask", {"follow": ids[0], "question": "And how shaly is the lower part?"})
        assert status == 200, got
        _, view = wait(c, got["id"])
        assert view["status"] == "done" and view["conversation"]["turn"] == 2, view.get("error")
        shown = [x for x in log[n:] if x["stage"] == "step_1"][0]["messages"][-1]["content"]
        assert f"Question 1: {QUESTION}\n  (not answered: the user stopped it)" in shown
        # one that never entered a conversation is not; a finished run is not stopped; an unknown run is not found
        assert c.json("/api/ask", {"follow": ids[1], "question": "And then?"})[0] == 400
        status, said = c.json(f"/api/stop/{ids[0]}", {})
        assert status == 400 and "not running" in said["error"]
        assert c.json("/api/stop/20990101-000000-nosuch", {})[0] == 404
    finally:
        gate.set()
        srv.shutdown()
        srv.server_close()


def _ask_window(llm_factory):
    from petroharness.ask import ask
    return ask(LAS, QUESTION, top=600, base=700, depth_unit="m", formation="test window", llm_factory=llm_factory)


def test_the_ui_changes_no_prompt(env):
    """The same question with the harness's client as it is and wrapped as the UI wraps it: every request the model
    gets is the same (stage, messages, token cap, schema), and so is the answer."""
    from petroharness.ui.progress import Observed
    from petroharness.ask import ask
    from petroharness.ui.wellplot import payload
    plain, observed, events, plots = [], [], [], []
    a = _ask_window(lambda cfg: StubModel(cfg, log=plain))
    b = ask(LAS, QUESTION, top=600, base=700, depth_unit="m", formation="test window",
            llm_factory=lambda cfg: Observed(StubModel(cfg, log=observed), events.append),
            on_view=lambda view: plots.append(payload(view)))
    assert len(plots) == 1 and plots[0]["tracks"]                       # the plot, built from the view, changes nothing
    assert {c["stage"] for c in plain} >= {"read", "step_1", "step_2", "settle", "writer", "repair_1"}
    assert plain == observed
    assert a.answer == b.answer and a.status == b.status == "ok"
    assert [e for e in events if e["kind"] == "call"]


def test_the_results_shown_are_the_ledger_items(env, monkeypatch):
    """Each opened result the page shows is the ledger's item as the model read it: its whole text, or its digest
    when the model only ever saw that."""
    from petroharness.agent import state as ST
    from petroharness.ui.progress import Observed
    sessions, clients = [], []
    build = ST.Session.build

    def capture(task, cfg):
        s = build(task, cfg)
        sessions.append(s)
        return s
    monkeypatch.setattr(ST.Session, "build", staticmethod(capture))

    def factory(cfg):
        clients.append(Observed(StubModel(cfg), lambda e: None))
        return clients[-1]
    assert _ask_window(factory).status == "ok"
    ledger, got = sessions[0].ledger, clients[0].results
    assert len(ledger.items) >= 5 and {e.tool for e in ledger.items} >= {"stats", "profile", "runs", "compare", "section"}
    assert set(got) == {e.id for e in ledger.items}
    for e in ledger.items:
        text, digest = got[e.id]
        want = e.text if not digest else ledger.digest(e)[len(e.id) + 3:]
        assert text == want, e.id
    assert sum(not d for _, d in got.values()) >= len(got) - 2           # nearly all were seen whole


# --- a conversation: follow-up questions and figures --------------------------------------------------------------------

class FigureStub(StubModel):
    """The stand-in model, choosing the first candidate figure when asked."""

    def reply(self, stage, messages):
        return '{"figures": ["F1"]}' if stage == "figures" else super().reply(stage, messages)


def test_a_follow_up_is_the_next_question_of_the_runs_conversation(env, tmp_path):
    log = []
    app = U.App(tmp_path / "runs", workers=2, model_factory=lambda cfg: FigureStub(cfg, log=log))
    srv, c = serve(app)
    try:
        first, _, view1 = ask(c, WINDOW)
        assert view1["conversation"]["turn"] == 1 and view1["conversation"]["root"] == first["id"]
        n1 = len(log)
        status, got = c.json("/api/ask", {"follow": first["id"], "question": "And how shaly is the lower part?"})
        assert status == 200, got
        _, view2 = wait(c, got["id"])
        assert view2["status"] == "done", view2.get("error")
        conv = view2["conversation"]
        assert conv["root"] == first["id"] and conv["turn"] == 2
        assert [(q["turn"], q["run"]) for q in conv["thread"]] == [(1, first["id"]), (2, got["id"])]
        assert view2["inputs"]["las"] == view1["inputs"]["las"] and view2["inputs"]["interval"] == WINDOW   # the same interval
        later = [x for x in log[n1:] if x["stage"] == "step_1"][0]["messages"][-1]["content"]
        assert "EARLIER IN THIS SESSION" in later and f"Question 1: {QUESTION}" in later   # the earlier question is in view
        session = app.store.folder(first["id"]) / "session"
        kinds = [json.loads(line)["type"] for line in (session / "log.jsonl").read_text().splitlines()]
        assert kinds.count("turn_end") == 2 and kinds.count("session_resume") == 1
        assert not (app.store.folder(got["id"]) / "session").exists()          # one conversation, kept by its first run
        listed = {r["id"]: r["turn"] for r in c.json("/api/runs")[1]}
        assert listed[first["id"]] == 1 and listed[got["id"]] == 2
        # the figures the model chose are drawn into the run and served
        figs = view1["result"]["figures"]
        assert len(figs) == 1 and figs[0]["file"].startswith("figure_1_") and figs[0]["caption"].startswith("Figure 1. ")
        trace = json.loads((app.store.folder(first["id"]) / "trace.json").read_text(encoding="utf-8"))
        calls = [x for x in trace["calls"] if x["stage"].startswith("figures")]   # the figures call is attributed too
        assert len(calls) == 1 and {sg[0] for m in calls[0]["messages"] for sg in m["segments"]} >= {"C9"}
        status, kind, body = c.get(f"/api/run/{first['id']}/figures/{figs[0]['file']}")
        assert status == 200 and kind == "image/png" and body.startswith(b"\x89PNG")
        assert c.json(f"/api/run/{first['id']}/figures/..%2Frun.json")[0] == 404        # only a figure's own name
        assert c.json(f"/api/run/{first['id']}/figures/figure_9_none.png")[0] == 404
        # the interval's log display by Petrophys: drawn once for the conversation, served for each of its runs
        assert (session / "overview.png").read_bytes().startswith(b"\x89PNG") and kinds.count("display") == 1
        for run_id, events in ((first["id"], view1["events"]), (got["id"], view2["events"])):
            status, kind, body = c.get(f"/api/run/{run_id}/figures/overview.png")
            assert status == 200 and kind == "image/png" and body.startswith(b"\x89PNG")
        assert [e["file"] for e in c.json(f"/api/job/{first['id']}?since=0")[1]["events"] if e["kind"] == "display"] == ["overview.png"]
        # the methods and parameters each answer rests on: read from the record by code, shown under the answer
        for view in (view1, view2):
            rests = view["result"]["basis"]
            assert isinstance(rests, list)
            assert all({"step", "method", "curves", "inputs", "parameters", "why"} <= set(r) for r in rests)
        # each run's audit trail, written from its conversation's session folder
        for run_id, n in ((first["id"], 1), (got["id"], 2)):
            status, kind, body = c.get(f"/api/run/{run_id}/audit")
            assert status == 200 and kind.startswith("text/markdown") and f"# Audit trail: question {n}" in body.decode()
            assert "## Steps Petrophys ran" in body.decode() and "- LAS file: " in body.decode()
        assert c.json("/api/run/20200101-000000-abcdef/audit")[0] == 404
        # each answer's lineage for the page's computation graph: the trail of that question (EvidenceGraph.trail)
        for run_id, n in ((first["id"], 1), (got["id"], 2)):
            status, line = c.json(f"/api/run/{run_id}/lineage")
            assert status == 200 and line["question"]["n"] == n
            assert {"claims", "numbers", "results", "curves", "steps", "las"} <= set(line)
            assert all({"step", "method", "parameters", "reads"} <= set(s) for s in line["steps"])
            assert all({"name", "source", "step", "named"} <= set(x) for x in line["curves"])
        assert c.json("/api/run/20200101-000000-abcdef/lineage")[0] == 404
        # the conversation as it stands, from any of its runs: every question in order, with its answer and figures
        for run_id in (first["id"], got["id"]):
            status, conv = c.json(f"/api/run/{run_id}/conversation")
            assert status == 200 and conv["root"] == first["id"]
            assert [(t["turn"], t["id"], t["status"]) for t in conv["turns"]] == [(1, first["id"], "done"), (2, got["id"], "done")]
            assert conv["turns"][0]["question"] == QUESTION and conv["turns"][0]["answer"] == view1["answer"]
            assert conv["turns"][0]["figures"] == [{"file": figs[0]["file"], "caption": figs[0]["caption"]}]
        assert c.json("/api/run/20200101-000000-abcdef/conversation")[0] == 404
        # a follow-up that changes the settings from it on: adopted before the question, said in its result, logged
        status, got3 = c.json("/api/ask", {"follow": got["id"], "question": "And with m at 1.8?",
                                           "interpretation": {"m": 1.8}})
        assert status == 200, got3
        _, view3 = wait(c, got3["id"])
        assert view3["status"] == "done", view3.get("error")
        assert view3["result"]["settings_changes"]["changed"] == [{"key": "m", "from": None, "to": 1.8}]
        assert view3["inputs"]["interpretation"] == {"m": 1.8} and view3["conversation"]["turn"] == 3
        events = [json.loads(x) for x in (session / "log.jsonl").read_text().splitlines() if x.strip()]
        assert [e["turn"] for e in events if e["type"] == "settings"] == [3]
        status, got4 = c.json("/api/ask", {"follow": got3["id"], "question": "And the clay volume?"})
        _, view4 = wait(c, got4["id"])
        assert view4["status"] == "done" and view4["inputs"]["interpretation"] == {"m": 1.8}   # in force, unchanged
        assert not (view4["result"].get("settings_changes") or {}).get("changed")
        turns = c.json(f"/api/run/{got4['id']}/conversation")[1]["turns"]
        assert [t["settings_changed"] for t in turns] == [[], [], [{"key": "m", "from": None, "to": 1.8}], []]
        status, bad = c.json("/api/ask", {"follow": got4["id"], "question": "Then?", "interpretation": {"m": -1}})
        assert status == 400 and "cannot be used" in bad["error"]
        # what cannot be followed
        status, bad = c.json("/api/ask", {"follow": first["id"], "question": "  "})
        assert status == 400 and "question is empty" in bad["error"]
        status, bad = c.json("/api/ask", {"follow": "20200101-000000-abcdef", "question": "And then?"})
        assert status == 404
    finally:
        srv.shutdown()
        srv.server_close()


def test_a_question_back_and_the_users_choice(ui):
    """A question that names a unit the tops file lists twice is asked back (status ask_user) with a choice per
    listing; the choice, sent as a follow-up with its stretch, is answered on that stretch, marked as the user's choice
    (READ's own reading of the question does not replace it); the run list and the conversation say which run asked."""
    _, c = ui
    status, got = c.json("/api/ask", {"las": str(LAS), "question": "What is the mean gamma ray of the Manganui?",
                                       "interval": {"mode": "tops", "tops": str(TOPS), "formation": "McKee"}})
    assert status == 200, got
    _, view = wait(c, got["id"])
    assert view["status"] == "done" and view["result"]["status"] == "ask_user", view.get("error")   # the run finished: it asks
    ask = view["result"]["ask"]
    assert "Manganui" in ask["text"] and len(ask["choices"]) == 3 and not ask["outside"]
    first, every = ask["choices"][0], ask["choices"][-1]
    assert len(first["scope"]) == 1 and len(every["scope"]) == 2
    status, nxt = c.json("/api/ask", {"follow": got["id"], "question": first["question"], "scope": first["scope"]})
    assert status == 200, nxt
    _, view2 = wait(c, nxt["id"])
    assert view2["status"] == "done", view2.get("error")
    scope = view2["result"]["scope"]
    assert scope["by"] == "your choice" and scope["used"] == [f"Manganui ({first['scope'][0]})"]   # named as the file names it
    listed = {r["id"]: r for r in c.json("/api/runs")[1]}
    assert listed[got["id"]]["outcome"] == "ask_user" and listed[nxt["id"]]["outcome"] == "ok"
    turns = c.json(f"/api/run/{nxt['id']}/conversation")[1]["turns"]
    assert [(t["turn"], t["outcome"]) for t in turns] == [(1, "ask_user"), (2, "ok")], turns
