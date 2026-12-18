# Read the work

Every answer comes with the work that produced it: each model call, what it looked at, what it found, and what the
model was thinking. This page shows how to read it, in the web UI while a question runs and after, and in the files a
run leaves. The examples are from one question on GeoLink 30/6-5, the one the [tour](TOUR.md) asks.

## The calls of one question

```mermaid
flowchart TB
    M["Read your message<br/>work on it, ask you back, or reply"]:::model -->|work| R["Read the question<br/>topics, scope, direct or not"]:::model
    M -- "ask, or reply" --> B["Its question to you, or its reply<br/>nothing computed"]:::output
    R --> S["Steps 1 to 8<br/>look things up, add or revise findings"]:::model
    S <--> P["Tools over Petrophys<br/>results E1, E2, …"]:::petrophys
    S --> T["Settle<br/>the findings made final"]:::model
    T --> W["Write the answer"]:::model
    W --> C{"Check<br/>every number"}:::record
    C -- "something to fix (at most twice)" --> X["Repair"]:::model
    X --> C
    C -- "clean" --> A["Answer and its record"]:::output

    classDef petrophys fill:#e3f2ee,stroke:#197e6f,color:#0f4f45
    classDef record fill:#f0eeea,stroke:#9aa0aa,color:#1c2433
    classDef model fill:#e6ecf4,stroke:#011e3f,color:#011e3f
    classDef output fill:#fdeee4,stroke:#ef6719,color:#7a3410
```

A question is answered by model calls in a fixed order. Each call is one request, built from the recorded state: the
results opened so far and the findings as they stand. It is never a running chat, so what a call saw is what the record
holds.

| Call | What it produces | Its step in the page |
|---|---|---|
| Message | how to go on: work on it, ask you one question back, or reply in words ([When the harness asks you](UI.md#when-the-harness-asks-you)) | *Read your message* |
| Read | the topics, the stretches of the well the question is about, and whether the question is direct | *Read the question* |
| Step | a focus, the lookups it asks for, and edits to the findings | the step's focus, in the model's words |
| Settle | the findings made final, with every result in view | *Agreed the findings* |
| Write | the answer | *Wrote the answer* |
| Repair | the passages the checker flagged, corrected (the whole answer again when that does not clear them) | *Fixed what the checker flagged* |
| Figures | which plots Petrophys draws under the answer | with *Wrote the answer* |

The page lists these as the run's steps, after the well Petrophys interpreted, and ends the list with the checker's
outcome: *Every number checked*, or what still stands.

A direct question (a value, a setting, a fact one or two lookups state) takes a short route: the read, one or two
look steps, the answer. A run that asks you back, or replies in words, ends after its first call.

## Four kinds of text, and which are checked

| | What it is | Who makes it | Checked |
|---|---|---|---|
| **Result** (E1, E2, …) | what a lookup returned: statistics, a section of the well's record, a fit, a list of intervals | Petrophys, through the tools | computed by code; the model does not write it |
| **Finding** (C1, C2, …) | a claim about the well, with a grade and the results it cites | the model | code flags a finding whose numbers its results do not show, or that cites nothing; a flagged finding does not settle its part of the question |
| **Answer** | the text you read | the model | every number must appear in a result; what cannot be traced is sent back for repair, and said if it stays |
| **Reasoning** | the model's thinking during one call | the model | never. It is shown as the server returned it, and the next call is built from the results and findings, not from this text |

So read the reasoning to understand a step, and the results to believe it.

## While a question runs

![A run in progress](images/ui-30_6-5-brent-progress.png "Question 1 on GeoLink 30/6-5, Brent Group, 62 s in. 1: the steps so far, each with what it learned. 2: the step in flight. 3: what is still to come. 4: the card of the step before, here the findings it added and updated. 5: its reasoning, on a click. 6: the step in flight: thinking for 9 s, 6,897 characters so far. 7: its reasoning, as the model writes it. 8: the Stop button.")

The Interpretation tab shows the run as a list of steps on the left and their cards on the right. The step in flight
is marked in the list, and its card streams:

- **Thinking · N s · N characters**: the model is reasoning. Its reasoning comes in as it writes it, all of it, the
  newest at the caret. Scroll up in it to read back; *Jump to the latest* returns.
- **Writing its reply**: the reasoning is done and the reply is being written.
- **Working from**: the results this step was given, each a click from its text.

When the call ends, the card becomes the step's record (the next section) and the list says what the step learned.
Under the step in flight, the list names what is still to come: more steps as the model needs them, up to the step
cap, then the findings agreed, the answer written and every number checked.

Above the two columns, the run's header says in a line what the run is doing now, and how long questions of its kind
take on this server.

## One step, part by part

When the answer is in, the steps stay on the page under *How it got here*, each card folded to one line. Click a step
in the list, or *Open* on its card, to open it.

![One step's card, with its parts numbered](images/ui-30_6-5-brent-work.png "Question 1 after the answer: the steps on the left and step 8's card, opened, with its parts numbered as in the list below. Step 8 read one computed result (E8), updated two findings, and asked for four lookups, each a result it held read again for a few zones.")

1. **Its row in the list.** The step's number, what it set out to find, what it learned and its time.
2. **Trying to find out.** What the step set out to settle, in the model's words. A step that stated no goal is
   headed by what it did ("Went back to 2 results it held and asked for 2 new lookups").
3. **What it did.** The computed results it read: the ones the step before asked for. Click one to read it in full
   on the Evidence tab.
4. **What it learned.** The step's edits to the findings, numbered: each *New*, *Updated* or *Dropped*, with the
   model's confidence and the results it rests on. A finding opens to its numbers and to what could change it, and
   *Show on the logs* marks the zones it names on the well's logs.
5. **Then it looked up.** The lookups the step asked for, each a line in plain words: what the tool does, in the
   words the model reads for it, then what it was asked ("Read again, from a result it held: E1 Z7", "Where a
   condition holds, zone by zone: NET_PAY · in Z1–Z20"). *which gave* lists the results they opened, which the next
   step reads.
6. **Show its reasoning.** The model's reasoning for this call, with its length.

Two more parts show when a step has them. *Still open after this step* lists what could change the findings the
step left a hypothesis, of low confidence or undetermined. A note from the harness, such as a finding edit it could
not use or a reply whose syntax it had to fix, sits on a tinted line above the reasoning. The time at the top right of
a card is the call's.

The other cards are shorter. *Read the question* says how the question was read (direct, or an investigation), its
topics and what it names. *Agreed the findings* lists the settle step's edits, *Wrote the answer* gives the answer's
length, and *Fixed what the checker flagged* says what the checker found, round by round.

<details>
<summary>How a lookup reads</summary>

| The line | What the step asked for | Tools |
|---|---|---|
| *Read the guide on …* | a short domain guide from the skill library: direction, never answers | `guide` |
| *Statistics of one or more curves over each zone and the zones pooled*, *One curve zone by zone from the top*, *Where a condition holds, zone by zone*, *Curves read at depths*, *One analyzer section as recorded*, *One workflow step as recorded* | a description of the data: statistics by zone, a depth profile, the intervals where a condition holds, values at a depth, a section of an analyzer, the record of a Petrophys step | `stats`, `profile`, `runs`, `values_at`, `section`, `step`, `formation_summary` |
| *Two curves where both have values*, *A least-squares line of y on x where both have values*, *Where two conditions or classes hold together and apart*, … | one thing against another: a crossplot with its fit, two curves or two zone groups, overlap of two flags, statistics by lithology | `compare`, `crossplot`, `overlap`, `lithology_stats`, `zone_contrast`, `curve_order`, `vertical_sequence` |
| *Outliers*, *Changes between adjacent samples larger than a threshold in the curve's units*, *The share of samples beyond a threshold in each zone*, … | data-quality checks: spikes, jumps, thresholds, the data record, a depth lag | `spike_flags`, `adjacent_jumps`, `threshold_exceedance`, `data_record`, `lag_correlation` |
| *Recompute a property with Petrophys*, *An input's effect on a target*, *Summarize reservoir quantities with Petrophys*, *Set logs against core, or derive elastic properties, with Petrophys*, … | a Petrophys function run on request: another method, a parameter changed, a pay summary, a core calibration | the seven verbs ([Tools](TOOLS.md)) |
| *Read again, from a result it held* | a result already opened, read again in part: one zone, one curve | `get` |
| *Searched the results it held for*, *Arithmetic on numbers it held* | a word looked for in the opened results; a sum or ratio of numbers the results show | `find`, `calc` |

The words are the opening of each tool's description, the one the model reads. Every tool with its arguments:
[Tools reference](reference/TOOLS_REFERENCE.md).
</details>

## Reading the reasoning

![One call's whole reasoning](images/ui-30_6-5-brent-reasoning.png "Show its reasoning, opened on step 8: the model's working notes for that call, 14,591 characters, as the model server returned them. Hide its reasoning folds it again.")

The reasoning is the model's working notes for one call. *Show its reasoning*, at the foot of a card, opens it. Read
it to see:

- **why the step went where it did**: which part of the question it took up, and which result made it;
- **what it weighed**: a number it compared across results, a flag it decided to follow, a reading it set aside;
- **what misled it**, when an answer went wrong: the reasoning usually names it.

It is not evidence. A number in the reasoning counts for nothing until a result shows it and a finding cites it. The
page shows it as the model server returned it:

- While the call runs, all of it streams into the step's card.
- Once the call has ended, a very long reasoning keeps its first 4,000 and its last 8,000 characters, with the count
  left out between them.
- A model server that returns no reasoning field shows the cards without it. A reasoning model needs its server's
  reasoning parser, so that the thinking arrives apart from the reply ([Models](MODELS.md)).

## Findings and their grades

A finding starts as a hypothesis and is graded by the model as results come in. Code never grades a finding; it only
flags one that does not hold together, and a flagged finding does not settle its part.

| Grade | Meaning |
|---|---|
| `high` | two independent lines of evidence agree |
| `moderate` | one line of evidence, or one named weakness |
| `low` | indicated, with several weaknesses |
| `not indicated` | the evidence shows the indicator absent |
| `undetermined` | the data cannot settle it |
| `hypothesis` | not checked yet |

While the run goes on, each step's card shows the findings it added, updated or dropped. In the finished answer,
*What it found* lists the findings the answer rests on, numbered from 1: each opens to its numbers, to what could
change it and to the values of the zones it names, and *Show on the logs* marks those zones on the well's logs. The
model's own id of a finding (C3), which the steps and the files use, is in its detail.

The flags, with their messages: [Investigation state](reference/INVESTIGATION_STATE.md#8-claim-flags).

## When the checker sends the answer back

After the writer, code checks the draft: every number against the results, statements against the well's record, and
that no working notes leaked into the text. When it finds something, the draft goes back to the writer with the
findings, at most twice. The steps list shows it as *Fixed what the checker flagged*, and its card says what the
checker found:

| The checker found | Meaning |
|---|---|
| Numbers no result shows | numbers in the draft that no opened result holds |
| Statements the record contradicts | a statement about the data that the well's record denies, such as a log called missing that the well has |
| Words about the process | words about the investigation itself in a text meant for the reader |
| Working notes | the model's own notes left in the answer |

An answer whose last check still found a number in no result is delivered with status `unresolved_numbers`. The
answer block and the last row of the steps list then say so, in place of *Every number traced to a computed result*
([Writer and checker](reference/WRITER_AND_CHECKER.md)).

## The same in the files

Everything on the page is in the files a run writes ([Records](reference/RECORDS.md)).

| On the page | In the files |
|---|---|
| The read: topics, direct or not, scope | `trace.json`: `read`, `topics`, `scope` |
| A step's focus, lookups and finding edits | `trace.json`: `steps[k].focus`, `.actions`, `.edits` |
| The results opened | `trace.json`: `opened`, each an id and its call |
| The findings, with grade, citations and history | `trace.json`: `claims`, and `dropped` |
| The settle step | `trace.json`: `settle` |
| What the checker found, round by round | `trace.json`: `verify_rounds` |
| Each call's time, tokens and reasoning length | `trace.json`: `usage` |
| Every prompt as sent | `trace.json`: `calls` |
| Each call's reasoning | a conversation's `turns/NN/tape.jsonl`: `reply.reasoning`; the web UI's `run.json`: the reply events' `thinking` |

Step 3 of the tour's question, from its `trace.json` (cut):

```json
{"step": 3,
 "focus": "Are the 20 Brent Group zones ordered for porosity, permeability and pay, and does the low-SW signal (LOW_SW/MOVABLE_HC) show in resistivity-based MHI rather than only in log SW?",
 "actions": ["get E1 Z1, Z4, Z5, Z7, Z9, Z13, Z14, Z15, Z19",
             "get E1 Z2, Z3, Z6, Z8, Z10, Z11, Z12, Z16, Z17, Z18, Z20",
             "get E3 NET_PAY, PRIME_OIL_TARGET, RESFLAG, Z1-Z20",
             "…"],
 "edits": [{"op": "revise", "id": "C1", "grade": "moderate", "ev": ["E1", "E2"]},
           {"op": "revise", "id": "C5", "grade": "undetermined", "ev": ["MAP", "E2"]},
           "…"],
 "done": false, "prompt_tokens": 21096}
```

A conversation keeps a tape of every model call, the request as sent and the reply as received. Each call's reasoning,
from the tape (for the tour's question: the read, step 1, the call that fixed the syntax of step 1's reply, written
without reasoning, then steps 2 and 3):

```python
import json

for line in open("brent/turns/01/tape.jsonl"):
    call = json.loads(line)
    reasoning = call["reply"].get("reasoning") or ""
    print(call["n"], len(reasoning), "characters;", reasoning[-200:].replace("\n", " "))
```

```text
0 2894 characters; ies and assess hydrocarbon-bearing status, which requires several results weighed together.  I must not include focus, edits, or actions yet. Just the JSON object.  Let me format exactly as requested.
1 4697 characters; mary intent: characterize with locate elements. I'll say "characterize".  Let me check the format: point 1 of the answer leads with its claim. I'll include in edits.  The JSON must be the only output.
2 0 characters;
3 12672 characters; d under point 2: "Z19 and Z20 hydrogeologic extremes: Z19 water-saturated despite high permeability; Z20 clay-rich silt near zero effective porosity." Could be redundant.  Let me produce a clean JSON.
4 11879 characters; n. I'll upgrade C1 to "moderate" citing E1 for the pooled ranges and E2 for the sand/zone contrasts; weak: per-zone rows still to be fetched and core-calibrated gaps.  Let me craft the JSON carefully.
…
```

A single `petroharness` question writes `answer.md` and `trace.json` and no tape; `petroharness chat` and the web UI
keep one for every question.

## When an answer looks wrong

| You see | Look at |
|---|---|
| A number you doubt | Click it: the results that show it, then *How it was computed* for its path back to the logs |
| A conclusion you doubt | The finding behind it, under *What it found*: its confidence, *what could change it*, and the results it rests on |
| Where on the well a finding sits | Its *Show on the logs*: the zones it names, marked on the logs beside it |
| Something the answer leaves out | The card of *Read the question*: the topics and what it names |
| A step that went somewhere odd | That step's card: what it set out to find, then its reasoning |
| *A number in the answer is in no computed result* | The card of *Fixed what the checker flagged*: what the checker still found |
| An answer about the wrong stretch of the well | The header's interval and scope; ask again with the stretch named, or by depth |

## More

- The page, tab by tab: [Web UI](UI.md).
- A number's path back to the LAS file, and the audit trail: [Audit an answer](EVIDENCE.md).
- The state behind the steps: the ledger, the findings, the step loop, with one step worked through:
  [Investigation state](reference/INVESTIGATION_STATE.md).
- Writing, checking and repairing: [Writer and checker](reference/WRITER_AND_CHECKER.md).

Data: GeoLink, NLOD 2.0.
