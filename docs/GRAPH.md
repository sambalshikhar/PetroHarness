# The three graphs

PetroHarness answers a question as a LangGraph state graph, and a conversation ([Conversations](SESSIONS.md)) with two
more. This page is their blueprint: every node, state field and route below exists under the same name in
`src/petroharness/agent/graph.py` and `src/petroharness/session/graph.py`; `docs/graph.mmd`, `docs/graph_later.mmd`
and `docs/graph_session.mmd` are the graphs drawn from the code, and `tests/agent/test_graph_flow.py` and
`tests/session/test_session_graph.py` keep this page and those files equal to the code.

| Graph | Runs | Entry | Drawn from the code |
|---|---|---|---|
| [Question graph](#the-question-graph) | A single question, or the first question of a conversation: the well is built, read, investigated, settled, written and checked | `agent.graph.GRAPH` | `graph.mmd` |
| [Later-question graph](#the-later-question-graph) | Every later question, on the session the earlier ones left | `agent.graph.LATER` | `graph_later.mmd` |
| [Session graph](#the-session-graph) | One question of a conversation, from the message to its committed record; one of the other two runs inside its `turn` node | `session.graph.SESSION` | `graph_session.mmd` |

The question graph is the measured one. Nothing in the other two changes it: the first question of a conversation
sends exactly the requests a single `petroharness` run sends.

## The question graph

```mermaid
flowchart TB
    S(["start"]):::ends --> build
    build -.->|"the user's own well"| desk
    build -.->|"a benchmark question"| read
    desk -.->|work| read
    desk -.->|"ask, or reply"| ask_user
    read -.-> first_look
    read -.->|"asked back"| ask_user
    first_look -.->|direct| look
    first_look -.->|investigate| ask
    look -.->|"k + 1"| look
    look -.->|"asks for an investigation"| ask
    look -.->|done| close
    subgraph INV["Investigation: steps 1 … 8"]
        ask -.->|unreadable| skip
        ask -.->|"step 1"| plan
        ask -.->|"step k > 1"| decide
        plan --> decide
        decide -.-> act
        act -.->|"k + 1"| ask
        skip -.->|"k + 1"| ask
    end
    decide -.->|done| close
    act -.->|"nothing new, or converged"| close
    skip -.-> close
    close -.-> no_answer
    close -.-> settle
    close -.-> write
    close -.-> write_brief
    settle --> write
    write --> verify
    write_brief -.-> verify
    write_brief -.->|INVESTIGATE| ask
    verify -.->|findings| repair
    repair -.->|accepted| verify
    repair -.-> finalize
    verify -.-> finalize
    finalize --> E(["end"]):::ends
    no_answer --> E
    ask_user --> E

    class desk,read,look,ask,settle,write,write_brief,repair model
    class build,first_look,ask_user,skip,plan,decide,act,close,no_answer,verify,finalize code
    classDef model fill:#e6ecf4,stroke:#011e3f,color:#011e3f
    classDef code fill:#ffffff,stroke:#9aa0aa,color:#1c2433
    classDef ends fill:#fdeee4,stroke:#ef6719,color:#7a3410
    style INV fill:#f7f6f3,stroke:#d6d3cc
```

Blue nodes are model calls, white nodes code. A solid arrow is always taken; a dotted one is a route that code
decides. How the investigation ends is one rule in code (`agent/ending.py`), read by `decide` (a `done`, or a step
that asks for nothing) and `act` (a step whose lookups opened nothing new); `verify` (the number check) is code too,
and they route.

### A real path

The first question of the public mini set on GeoLink 30/6-5, Brent Group (`tests/gate/mini/brent`, "What are the
porosity and water saturation of the Brent Group, and is any of it hydrocarbon-bearing?"), as its tape records it:

| Nodes | What happened |
|---|---|
| `build → desk → read → first_look` | The desk found the question clear; the READ call chose four topics and an investigation; the first look opened E1 |
| `ask → plan → decide → act` | Step 1: the first claims; two guides read, a `stats` and a `profile` asked for: E2 and E3 opened |
| `ask → decide → act` | Step 2: a `stats` over the net pay, its overlap with the bad hole, the integrated hydrocarbon section and a `profile` of the porosity: E4–E7 opened |
| `ask → decide → act` | Step 3: the intervals of net pay, top to base: E8 opened |
| `ask → decide → act` | Step 4: its reply was not readable JSON and was asked for again (`step_4_fix`); the pay summary, two more sections and a `stats`: E9–E12 opened |
| `ask → decide → act`, twice | Step 5 opened E13 and E14; step 6 opened nothing new and went on because it showed results held back from earlier steps |
| `ask → decide → act` | Step 7: the samples where SW is 1: E15 opened |
| `ask → decide` | Step 8, the last a question may take, said done |
| `settle → write → verify` | The checker found words of the harness's own process in the draft ("opened", "not opened") and a statement the record contradicts (that there is no invaded-zone resistivity) |
| `repair → verify` | One round: a patch (`repair_1`), then the whole answer (`repair_1_whole`); the checker found nothing left to correct |
| `verify → finalize` | Status `ok` |

Fifteen model calls in the graph: the desk, READ, eight steps, the one asked for again, settle, the writer and the two
of the repair round. In the same recording the second question took eight steps and one repair round too.

### Why a graph

- **Branches and retries:** a step can be unreadable and skipped, end the investigation by its `done` or by opening
  nothing new, converge, or be capped; the answer can go round the repair loop.
- **State worth keeping:** each step's record, the claims, and what was opened.
- **Verifiable results:** the rule that ends the investigation and the writer's number check are code, and they route.
- **Independent units:** questions, run as a batch.

Each stopping decision is a route that can be read, tested and logged on its own.

### Run context and state

The domain state (the interval, the ledger, the claims, the trace) lives in the run context, outside the graph state,
on purpose: a checkpoint cannot restore it, and a node must not be retried, so the tapes, not LangGraph's checkpoints,
are how a run is reproduced. The graph state is the control data that routes, and each step's scratch.

<details>
<summary>Run context</summary>

`Run`, one per question, private to the nodes; never part of a state update:

- the inputs, set once: `task`, `cfg`, `llm`, `usage`, `writer`, `fmt`, and the token caps `max_tokens` and
  `max_tokens_writer`. No evaluation label is among them: the model's topics come from the `read` node;
- the domain state, changed in place by the nodes: `session` (the interval, the ledger, the claims, the points and
  the model's topics) and `trace` (the record of the run);
- prompt pieces built once by a node and reused: `system`, `head`, `first_look` (by `first_look`), `w_messages` and
  `w_table` (by `write`).

</details>

<details>
<summary>State fields</summary>

**State** is the control data that routes, and each step's scratch:

| field | merge | meaning |
|---|---|---|
| `k`, `max_steps` | overwrite | the step being taken (1..max_steps); the cap (default 8) |
| `new` | overwrite | NEW: what the last actions returned, shown in the next step |
| `shown_new` | overwrite | ids the last step's NEW shows whole (left out of OPENED's digests) |
| `withheld` | overwrite | ids the last step opened or asked again that NEW's budget left out: first in the next step's NEW |
| `guides_new` | overwrite | the guides the last step read: whole in the next prompt's GUIDES block, short after that |
| `polish` | overwrite | steps in a row that only rephrased a settled answer |
| `text`, `user`, `reply` | overwrite | this step's reply as recorded, its prompt, its step object (None: unreadable) |
| `rec` | overwrite | this step's record |
| `steps` | append | the step records |
| `acts`, `notes`, `msgs`, `raw_edits`, `settled_before` | overwrite | `decide`'s hand-off to `act` |
| `finished` | overwrite | the investigation ended at `decide` or `act` |
| `draft` | overwrite | the writer's draft |
| `rounds` | append | the checker's rounds |
| `answer`, `status` | overwrite | the final answer and its status |

</details>

### Nodes

Eight nodes call the model: `desk`, `read`, `look`, `ask`, `settle`, `write`, `write_brief` and `repair` (`plan` adds one call
at step 1 when the reply's edits number points it does not list). The others are code.

What a code node adds depends on the well. GeoLink 16/7-1 has no neutron and no PEF log; asked "What do the neutron
porosity and the photoelectric factor show in the halite, and how resistive is it?", `first_look` puts this line under
the question (here from the question's own words; in a run, the measurements the READ reply names are read too):

```text
Named but not in this well's record: neutron (NPHI); photoelectric (PEF)
```

<details>
<summary>Every node and what it does</summary>

| node | kind | does |
|---|---|---|
| `build` | code | `Session.build`: the well prepared, the interval view, the workflow store, the inventory; the map |
| `desk` | model | the desk ("The desk" below; a question on the user's own well): one short call that says how to go on with the message: work on it, ask the user one question back, or reply in words (one retry when unreadable, or when it gives a number it was not shown) |
| `read` | model | the READ call: one schema-guided call (one retry when unreadable) in which the model chooses the question's topic areas, most important first, and lists the measurements it names; the map's notes follow the topics' families |
| `first_look` | code | the note of what the question names that this well's record lacks; the key curves of the model's topics, the curves its READ reply names and the interval's reservoir curves, each with its core-calibrated twin where the record holds one (each zone, the zones pooled and the whole interval, with the default statistics), before step 1 |
| `look` | model | the direct route's step ("The direct route" below; off with `--investigate`): one call that says the opened results state what is asked, or names up to 4 lookups, which run into the ledger; no points and no claims. A reply that asks for an investigation, or cannot be read, starts the investigation |
| `ask` | model | build step k's prompt from the state (GUIDES with the guides read, the last step's whole and the earlier ones short, before NEW); one call (one retry after an empty reply); read the reply. The protocol is JSON (`parse`: read, salvage, or the model fixes its own syntax) |
| `skip` | code | an unreadable reply: the step is recorded, and NEW says so |
| `plan` | code (+ model once) | step 1 only: what the question asks, the points, the intent, the claims. One extra call when the reply's edits number points it does not list |
| `decide` | code | apply the claim edits; read the actions; a guide read the first time opens what bears on the READ's first topic: its sections of that topic's families and, for a guide on that topic, the workflow curves it names (no topics: nothing; with no skill library a guide call is said back as not run); whether a `done`, or a step that asks for nothing, ends the investigation (`ending.ends`) |
| `act` | code | run the actions into the ledger; build NEW within its budget from results only: the results the last step withheld first, a call opened before and a `get` without a term shown whole again, a result that does not fit withheld for the next step; a guide read goes to GUIDES, outside NEW; whether the step opened nothing new (`ending.nothing_new`); the convergence check |
| `close` | code | the investigation's record (steps, points, opened, claims) |
| `ask_user` | code | the desk's question back (status `ask_user`) or its reply in words (status `reply`), or the question back to the user from `read`, nothing computed: a unit the tops file lists more than once, a unit whose row the tops reader cannot use, a name close to several units, or a bare name several units share (which one is meant is the user's to say, status `ask_user`, with the choices); or a request outside what the harness does (status `outside`, with example questions) |
| `no_answer` | code | the question fails: step 1 was unreadable, so there are no claims to write from |
| `settle` | model | the final step with every opened result; the claims made final |
| `write` | model | the writer's draft from the question's points and the limits the settled claims found (their weakness notes; the claims themselves are not in the prompt), every opened result, the provenance card of the curves they and the claims name, the zone table and the map without its notes; a retry after an empty reply, and the working-notes check |
| `write_brief` | model | the short answer of a direct question (and, in the later-question graph, of a later question the model chose to answer briefly): the writer's call under the short brief, with no zone table; the checker and the repair rounds follow as for `write`. A direct question's writer may hand the question to an investigation instead of answering, where the results do not state what is asked |
| `verify` | code | the checker: numbers no result (or the rest of what the writer was shown: the card, the map without its notes, the zone table, the points and limits; or the question) shows, words about the process, statements the record contradicts, working notes left in the text |
| `repair` | model | one repair round on the checker's findings (at most two with the `open` writer, one otherwise): a call for the changed passages only, at the card's light thinking, placed in the draft by code; a call for the whole answer when none can be placed or the checker still finds one of the round's findings in the patched draft |
| `finalize` | code | the draft kept in the trace; the answer delivered from it (`delivered`: the zone table placed, evidence ids out, numbers as the results show them); the status (`ok`, `unresolved_numbers`, or an error when the last draft is empty) |

</details>

### The desk

A user types anything: "what is this about?", "hi", "what does PHIE mean?", "the second one". The first call of a
question on the user's own well is shown the message, the conversation and the well in a few lines, and says how to go
on:

| The model says | For a message that | What happens |
|---|---|---|
| `work` | asks for something the logs can tell, however short or badly written | `read` and everything after it, exactly as without the desk |
| `ask` | names nothing to look at, points at something nobody said, or turns on something only the user knows (a limit, a value, a purpose) | one question back, with two to four choices: status `ask_user` |
| `reply` | needs nothing of the well computed: a greeting, how this works, what a term means, a request for another tool | a few sentences, with up to three questions to go on with: status `reply` |

`ask` and `reply` end the question there. The decision is the model's; code keeps it in bounds:

- **At most two questions back in a row.** After two, the likeliest reading is worked on.
- **Work starts on what the user named.** The reply copies the words that say what to look at. "Work" on words that
  are in neither the message nor the conversation is sent back once, and the model decides again.
- **No number of its own.** A number about the well that the desk was not shown sends its text back once, with the
  number named; then the sentences and the choices that hold it are left out.
- **A picked choice is its question.** In a conversation, a choice's number or label asks that choice.
- **An answer to a question back goes on in full.** "The second one" reaches every later prompt with the model's full
  wording under it: `(Read with the conversation, this asks: …)`. Any other message goes on in the user's own words.
- **A reply that cannot be read twice** leaves the question to `read`.

The desk's texts are C5's (`desk*.md`): what this assistant is and does, what the common words of a log interpretation
mean, and what the place it runs in adds (the web page, the terminal, or the text file `PETROHARNESS_ABOUT` names).
Benchmark questions are questions about the well by construction and keep it off (the switch `front_desk`,
[EXTENDING.md](reference/EXTENDING.md)), and so does `--investigate`, which works on every message.

### The direct route

The READ call also says what kind of answer the question asks for: `direct` for a value, a setting, a count, a depth or
a yes or no that one or two lookups will state, `investigate` for an interpretation that takes several results weighed
together. The decision is the model's; the graph carries it. Every question can take this route: a user's
(`petroharness`, `petroharness chat`, the web UI) and a benchmark's.

| | An investigation | A direct question |
|---|---|---|
| Thinking | the model card's setting for each kind of call ([MODELS.md](MODELS.md)) | the same: every call thinks as the card says |
| Steps | up to 8, with points and claims | up to 2 `look` steps of at most 4 lookups |
| Settle | one call | none |
| Answer | the report form | the short form: the answer first, then only what it rests on |
| Check | every number traced to a result; repairs | the same |

`--investigate` (the command, chat, benchmark mode; `direct=False` in Python; "A full investigation for every
question" in the web UI) leaves the route out of the READ call, and every question gets the investigation, a route the
request gate proves unchanged.

<details>
<summary>When a direct question gets an investigation after all</summary>

A direct question starts its own investigation from step 1, with the results already open, in three cases:

1. a `look` reply that asks for it;
2. a `look` reply that cannot be read, or whose lookups cannot be read;
3. the writer: where the results do not state what is asked, and do not show why it cannot be had, the writer replies
   with the one word INVESTIGATE instead of an answer, so a value is called missing only after an investigation has
   looked for it.

The writer reads every result the `look` steps were shown: the ones they opened, and on a later question of a
conversation the earlier questions' results they read again (a short answer has no claims to cite them by).

</details>

<details>
<summary>Why the direct route thinks as every call does</summary>

What a direct question saves is the route: no points, no claims, no settle call, a short answer. Every call on it
thinks as the model card says. Reduced thinking in the `look` steps (the lowest effort, or thinking off) was measured
on both models: the direct answers lost about 7 points of reference alignment, because the step stopped at a result
near what was asked or chose a weaker lookup, and no time was saved that could be measured. A writer at the lowest
effort was seen to deny a fact its results stated.

</details>

### Routes

Every route is a function of the state that code evaluates; the table lists each with its condition.

<details>
<summary>Every route, with its condition</summary>

| after | condition | to |
|---|---|---|
| `build` | `to_desk`: a question on the user's own well (the switch `front_desk`), unless every question is investigated (`--investigate`) | `desk`, else `read` |
| `desk` | `after_desk`: the desk asks the user back, or replies in words | `ask_user`, else `read` |
| `read` | `after_read`: the question is asked back (an ambiguous or unusable unit, reach well) or is outside what the harness does | `ask_user`, else `first_look` |
| `ask_user` | always | END |
| `first_look` | `after_first_look`: the READ call read the question as direct | `look`, else `ask` |
| `look` | `after_look`: done, nothing to open, or the last look step | `close` |
| `look` | the reply asks for an investigation, or cannot be read | `ask` (the investigation's step 1, at normal thinking) |
| `look` | otherwise | `look` (k+1; NEW shows what was opened) |
| `ask` | reply unreadable | `skip` |
| `skip` | the skipped step was step 1, or the last step | `close` |
| `skip` | otherwise | `ask` (k+1; NEW says the reply could not be read) |
| `ask` | readable and k = 1 | `plan` |
| `ask` | readable and k > 1 | `decide` |
| `plan` | always | `decide` |
| `decide` | done, no actions or last step, and `ending.ends`: the last step, no done issues, or after step 1 a done or a step that asks for nothing whose actions were all read | `close` |
| `decide` | otherwise | `act` (at step 1 the actions run beside a done; a done while results are withheld runs none and shows them first) |
| `act` | after step 1, the step opened nothing new (`ending.nothing_new`: no result opened, none held back shown now, no lookup failed or unread, no guide read the first time) | `close` (`stopped: nothing_new`) |
| `act` | converged (POLISH_STEPS steps in a row only rephrased) | `close` |
| `act` | otherwise | `ask` (k+1; `decide` always ends the last step, so `act` never runs at k = max_steps) |
| `close` | no answer state (step 1 unreadable) | `no_answer` |
| `close` | a direct question | `write_brief` |
| `close` | claims and opened results exist | `settle` |
| `close` | otherwise | `write` |
| `settle` | always | `write` |
| `write` | always | `verify` |
| `write_brief` | `after_write_brief`: a direct question its writer handed to an investigation | `ask`, else `verify` |
| `verify` | issues, rounds left, draft not empty | `repair` |
| `verify` | otherwise | `finalize` |
| `repair` | the whole-answer reply was not taken (60% of the draft or shorter, or empty): the draft the round reached is kept | `finalize` |
| `repair` | accepted: the patched draft, or the whole answer | `verify` |
| `finalize` | always | END |

</details>

### Reproducing a run: tapes

What the model sees is logged, so a run can be reconstructed from its log.

- **Record.** `petroharness.tape` records every model request and reply of a run. `tests/agent/record_golden.py live`
  records the golden questions (`tests/golden/`) from the servers.
- **Replay.** `tests/agent/test_golden_tapes.py` reruns each golden question through the graph from its tape, with no
  server. Every request must equal the recorded one field by field: the same prompts, in the same order, with the same
  parameters. The answer, the status and the trace (timings aside) must also equal the recording.
- A change to a node that should not alter behaviour is accepted only when every tape replays.

## The later-question graph

The question graph without `build` (the well is not prepared again; the ledger and its ids go on), entered at `desk` or
`read` (`to_desk`), with one more route: after an investigation, a later question can also be answered in the short form.

| From | Route | To |
|---|---|---|
| `close` | `after_close_later`: as the question graph's `after_close`; where that goes to the full writer, `reply_form` picks the node | `no_answer`, `settle`, `write`, `write_brief` |
| `settle` | `reply_form`: the answer length the model chose in step 1 (`"reply": "brief"` or `"full"`) | `write`, `write_brief` |

The length is the model's decision, said in step 1 of a later question; the route only carries it to the writer node.
Where the READ call reads the route ([The direct route](#the-direct-route): the default for every question; off with
`--investigate`), step 1 is not asked for the length. Every node and every other route is the question graph's.

## The session graph

```mermaid
flowchart TB
    M(["a question"]):::ends --> open --> turn["turn<br/>the question graph, first question;<br/>the later-question graph, after it"]
    turn -.->|answered| project
    turn -.->|"no answer, or nothing computed"| commit
    project -.->|"figures on"| figures
    project -.->|"figures off, or prepared tasks"| commit
    figures --> commit --> R(["its record committed"]):::ends

    class figures model
    class open,project,commit code
    class turn sub
    classDef model fill:#e6ecf4,stroke:#011e3f,color:#011e3f
    classDef code fill:#ffffff,stroke:#9aa0aa,color:#1c2433
    classDef sub fill:#f0eeea,stroke:#9aa0aa,color:#1c2433
    classDef ends fill:#fdeee4,stroke:#ef6719,color:#7a3410
```

Grey is a graph run inside a node. What comes after the answer cannot change it.

**Run context** (`Ctx`): the conversation. Its log, its live session (the interval, the ledger, the claims) and its
list of questions are the domain state, changed in place by the nodes. Nothing is checkpointed: the log is how a
conversation is resumed.

**State**: the question (`task`, `question`, `sent`), what the first node sets (`n`, `folder`, `start`, `shown`), what
the question graph's node returns (`got`, `items`, `settled`, `cited`), then `rests`, `shows`, `figs` and the
committed `out`.

### Nodes

| Node | Kind | What it does |
|---|---|---|
| `open` | code | Logs the setup when it differs from the last one logged, then the question, and moves the session to it with the earlier questions as the prompts will show them |
| `turn` | graph | Runs the question graph (first question) or the later-question graph; logs each result it opened, and the well's record when it changed; reads its settled claims |
| `project` | code | Reads off the answer what the reader and the evidence graph need: the steps and parameters it rests on, and which results show each number it states |
| `figures` | model | One call chooses among the plots Petrophys can draw from what the answer rests on; Petrophys draws them |
| `commit` | code | Writes the question's files and its `turn_end` event, and adds it to the conversation |

### Routes

| From | Route | To |
|---|---|---|
| `open` | always | `turn` |
| `turn` | `after_turn`: the question has an answer | `project`, else `commit` |
| `project` | `after_project`: the conversation draws figures | `figures`, else `commit` |
| `figures` | always | `commit` |

`project` and `figures` read the answer and its results, and the answer's text is never passed back through the model.
A conversation on prepared tasks (a benchmark run) takes no model call and no plot from them.

### Two questions on the Brent Group

The conversation on GeoLink 30/6-5, Brent Group, as its session log records it. Question 1 asks for the porosity,
water saturation and permeability, and whether any of it is hydrocarbon-bearing; question 2 asks which zone has the
best reservoir quality, and how the log permeability compares with the core.

| Node | Question 1 | Question 2 |
|---|---|---|
| open | The setup logged (hash `d70dbbf039dd`), then the question | The question only: the setup had not changed |
| turn | The question graph; 10 results logged (E1–E10) and the well's record | The later-question graph on the same ledger; 8 more results (E11–E18) |
| project | The steps and parameters the answer rests on; the results behind each number | The same |
| figures | Two log displays and a Buckles plot | A crossplot of PERM_CC against PERM and two log displays |
| commit | `turns/01/`: `answer.md`, `trace.json`, `figures/`; a `turn_end` event | `turns/02/`, the same |

![Core-calibrated against log permeability in the Brent Group](images/geolink-30_6-5-brent-perm-crossplot.png "A figure the figures node chose for question 2: core-calibrated permeability (PERM_CC) against the uncalibrated log permeability (PERM) in the 12 zones where both exist, 343 samples, with the 1:1 line. Drawn by Petrophys from result E17. Data: GeoLink, NLOD 2.0.")

What each answer rests on, read from this log alone: [Audit an answer](EVIDENCE.md).

## Where additions attach

| A feature that | Attaches as |
|---|---|
| reads an answer (an export, a check list, a sensitivity table) | a node of the session graph after `turn`, with its own route |
| changes how a later question is answered | a node or a route of the later-question graph |
| changes how the first question is answered | nothing: the question graph takes no additions; a change to it is a measured change ([DEVELOPMENT](DEVELOPMENT.md)) |
