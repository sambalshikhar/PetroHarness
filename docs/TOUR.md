# A tour in pictures

One question from start to finish in the web UI, screen by screen: choose a well, choose the interval, ask, watch the
work, read the answer, check it, keep asking. Each step also gives the command that does the same. The well is GeoLink
30/6-5, which ships with Petrophys; the model is WellLogLLM-3.7B, our post-trained model for well-log interpretation,
here on a GPU server.

```mermaid
flowchart TB
    A["1, 2 · A well and its interval<br/>a LAS file; a formation, depths or the whole well"]:::input --> C["3 · A question, in your own words"]:::input
    C --> D["Petrophys interprets the well, once"]:::petrophys
    D --> E["4 · The model investigates<br/>step by step, on screen"]:::model
    E --> F["Code checks every number"]:::record
    F --> G["5 · The answer<br/>findings, figures, limits"]:::output
    G --> H["6, 7 · Check it, then keep asking<br/>numbers, evidence, logs"]:::input
    H --> C

    classDef input fill:#ffffff,stroke:#011e3f,color:#011e3f
    classDef petrophys fill:#e3f2ee,stroke:#197e6f,color:#0f4f45
    classDef record fill:#f0eeea,stroke:#9aa0aa,color:#1c2433
    classDef model fill:#e6ecf4,stroke:#011e3f,color:#011e3f
    classDef output fill:#fdeee4,stroke:#ef6719,color:#7a3410
```

The white boxes are yours. The rest runs by itself: Petrophys calculates, the model investigates and writes, code
checks and records.

## Start the page

```bash
petroharness --launch-ui                                  # opens http://localhost:7860
```

With no model chosen yet, the page asks for one: WellLogLLM-3.7B on your computer, your own GPU server, or a hosted
model ([Install and set up](INSTALL.md)). This tour ran WellLogLLM-3.7B on a GPU server, started as
`petroharness --launch-ui --model-card welllogllm_3_7b --model-url http://localhost:8000/v1` ([Models](MODELS.md)).

## 1. Choose a well

![The start page](images/ui-start.png "The start page. 1: drop a LAS file, upload one, or give its path on the server. 2: or click one of Petrophys's sample wells; tops marks a well whose formation tops load with it. 3: the model; at the right of the bar, its server, with a green dot when it answers. 4: the well, the interval, the interpretation settings and the options, each a chip that opens its sheet. 5: the question box.")

Drop a LAS file on the page, or click a sample well. This tour clicks **30/6-5**: its LAS file and its tops file load
together.

On the command line: `--las FILE`.

## 2. Choose the interval

![The well loaded, the Brent Group chosen](images/ui-30_6-5-brent-interval.png "GeoLink 30/6-5 loaded, with its depth range, its curves and its tops file. 1: every formation of the tops file is a button, with Whole well first; BRENT GP. is chosen. 2: questions to start with, on the interval chosen; a click puts one in the box. 3: the chips now name the well and the interval.")

Every formation of the tops file is a button. Without a tops file, *Give depths instead* takes a top and a base, and
*Whole well* asks about the whole log. A named interval gets a more focused answer than the whole well.

On the command line: `--tops FILE --formation "BRENT GP."`, or `--top 2841 --base 2958`, or neither for the whole
log ([Evaluate a formation](USAGE.md#choose-the-interval)).

## 3. Look at the interpretation (optional)

![The interpretation settings](images/ui-30_6-5-brent-settings.png "The Interpretation chip opens the settings Petrophys interprets the well with. 1: a preview on this well and interval: the lithology zones you get, drawn as a strip, and how they were made. 2: the groups of settings. 3: each setting with Petrophys's help, its control and its default.")

Petrophys interprets the well before the model reads anything: shale volume, porosity, lithology, water saturation,
permeability, net pay. The defaults suit a first question. Change a setting when you know better than the default: a
carbonate, a measured Rw, your own cutoffs. The panel previews the lithology zones on your interval before you ask.

On the command line: a field notes file (`--field-notes FILE`), or `/set name=value` in a conversation
([Interpretation settings](reference/INTERPRETATION_SETTINGS.md)).

## 4. Ask, and watch the work

Type the question and press Enter. This tour asked:

> What are the porosity, water saturation and permeability of the Brent Group, and is any of it hydrocarbon-bearing?

![The question being answered](images/ui-30_6-5-brent-progress.png "Question 1 on GeoLink 30/6-5, Brent Group, 62 s in. 1: the steps so far, each with what it learned. 2: the step in flight. 3: what is still to come. 4: the card of the step before, here the findings it added and updated. 5: its reasoning, on a click. 6: the step in flight: thinking for 9 s, 6,897 characters so far. 7: its reasoning, as the model writes it. 8: the Stop button.")

The run is two columns. On the left, the steps: the well Petrophys interpreted, the question as read, then one row
per step of the investigation, each under what it set out to find, with what it learned once it ends. On the right,
the same steps as cards. The step in flight shows the model's reasoning as the model writes it; when the call ends,
its card says what it did, what it learned and what it looked up next.

The model first reads the question and says whether it is direct. A direct question (a value, a setting, a fact one or
two lookups state) gets a short answer in a minute or two. This one needs an investigation: at most 8 steps, about
6 minutes here.

How to read a step's card: [Read the work](TRACE.md). To end a question before it is answered, press
**Stop**: while a question runs, it is the button of the box at the bottom ([Stopping a question](UI.md#stopping-a-question)).

On the command line: `petroharness --las FILE ... --question "..."` writes `answer.md` and `trace.json` when it is
done; the steps are in the trace.

## 5. Read the answer

![The answer](images/ui-30_6-5-brent-answer.png "Question 1, answered in 4 min 35 s, where the page lands when the run ends. On the left, the 11 steps, ending with The answer. On the right, the answer, whole: the checker's outcome above it (every number traced to a computed result) and Copy; then its opening summary and the first of its parts, each under a heading in plain words. Numbers and zones in the text are links.")

When the answer is in, the page moves down to it, under the steps that led to it. The answer block has:

- **the checker's outcome**: every number traced to a computed result, or which were not;
- **the whole answer**: its opening answers the question, then a part for each thing the question asks, headed in
  plain words by what it asks;
- **the findings**, counted and drawn by confidence, and **the computed results** the investigation opened.

Under it, **What it found** lists the findings the answer rests on, numbered from 1, in the model's words. A finding
opens to its numbers, to what could change it and to the values of the zones it names.

![What it found](images/ui-30_6-5-brent-findings.png "What it found, for question 1, with finding 3 opened. 1: its number in the list. 2: the model's confidence. 3: its detail: the numbers behind it, what could change it, and the id the steps know it by (C4). 4: the values of the two lithology zones it names, a bar per zone, with the net-pay step's cutoffs. 5: Show on the logs, and the result it rests on.")

*Show on the logs* opens the well's logs beside the findings, with that finding's layers zoomed, and so does a click on a
layer anywhere in the text. The page stays where you are reading; *Close* puts the logs back in the well's card.

![The logs beside the answer](images/ui-30_6-5-brent-panel.png "The logs beside the answer, after a click on L3 in it (GeoLink 30/6-5, Brent Group). L3 fills the panel between its two orange limits: an interbedded layer of coal 34%, silt 31%, crossbedded sand 22% and sand 12%, each bed in the lithology column, with the bad-hole stretches shaded. On top, the list of every layer, and the legend of the lithologies and flags. Data: GeoLink, NLOD 2.0.")

Then come the answer's figures, drawn by Petrophys, and how each number was computed. **How it got here** (the
steps, each a card to open) stays above the answer.

On the command line: `answer.md` in the output folder, with the same text, the figures and the methods and parameters
the answer rests on.

## 6. Check it

Three ways, from quick to thorough.

**A number.** Click any number in the answer to see every computed result that shows it. *How it was computed* then
lights its path: the measured logs, the Petrophys steps that computed the curves, the results the model opened, the
finding, the answer.

![How it was computed](images/ui-30_6-5-brent-lineage.png "How it was computed, after a click on 0.1988 in the answer (the mean total porosity of the zones). The number appears in result E1. Lit, left to right: the measured logs, the Petrophys steps that computed the curve with their key parameters (normalization, vclay, porosity), the result, the two findings that cite it, and the answer.")

**The evidence.** The Evidence tab lists each finding with its grade, what weakens it, and the results it rests on,
each one click from its full text.

![The Evidence tab](images/ui-30_6-5-brent-evidence.png "The Evidence tab of question 1, under the run's header. By question point: part 1 with its claim C1, of moderate confidence, what it means, what weakens it, what the code's checks say and the result it rests on, a click from its full text. All results lists the 8 results the investigation opened.")

**The logs.** The Well logs tab shows every curve, marked measured (LAS) or computed by Petrophys. It is the log
viewer: pick a lithology layer from the list on top to see it alone, or several to compare them; zoom to any depth, add
any curve of the well as a track, read every curve at a depth.

![The log viewer](images/ui-30_6-5-brent-viewer.png "The log viewer, full screen, comparing two layers: L9, crossbedded sand, above L11, sand, each zoomed to its own depths. The strip on the left is the whole interval with both marked. The track heads read every curve at the depth under the pointer, and the bar below its layer, lithology and flags. Data: GeoLink, NLOD 2.0.")

On the command line: `petroharness audit SESSION` prints each answer of a conversation with every number's path
back to the LAS file ([Audit an answer](EVIDENCE.md)).

## 7. Keep asking

The box at the bottom continues the conversation: the next question runs on the same well, interval and settings, and
starts from the results already opened.

![A follow-up question](images/ui-30_6-5-brent-followup.png "Question 2 of the conversation, answered in 3 min 11 s over 6 steps. Question 1 sits above it in a box that opens to its answer; under question 2, its steps first, then its answer. The evidence now counts the results of both questions (23), and the box at the bottom will ask question 3.")

A conversation can also change course:

- **Change a setting** from the Interpretation chip; the well is interpreted again from the next question on, and
  the earlier answers are marked as resting on the earlier settings.
- **Ask about another stretch** of the well by name or by depth; the question's scope follows it.
- **Start a new conversation** (top right) with the same well in the chips.

A message that does not say what to look at ("what is this about?") gets one short question back, with choices to
click, before anything is computed ([When the harness asks you](UI.md#when-the-harness-asks-you)):

![The harness asks before it starts](images/ui-brent-asks.png "What the interval is, one question, and a button per choice. Data: GeoLink, NLOD 2.0.")

So does a question that could mean more than one stretch of the well:

![The harness asks back](images/ui-tuhua-7-asks.png "On Taranaki tuhua-7, whose tops file lists the Manganui twice: the question named it, so the harness asks which listing is meant before computing anything. A click on a choice asks the question again on that stretch. Data: Taranaki Basin Curated Well Logs Dataset (New Zealand Petroleum & Minerals), CDLA-Sharing-1.0.")

On the command line: `petroharness chat` with the same options ([Conversations](SESSIONS.md)).

## A well without a lithology log

The lithology zones of 30/6-5 are the runs of its lithology log. A well without one is zoned by the lithology
Petrophys's mineral solver gives, and the well's card says so: it asks whether the lithology is right for the well,
with buttons that ask the question again under another lithology domain, and *How the lithology zones were made*
shows the curves that went in, the solver's domain and method, and the zones that came out.

![How the lithology zones were made](images/ui-tuhua-7-zones-made.png "The well's card of Taranaki tuhua-7, McKee Formation, a well without a lithology log. Top: the question about the lithology, with the buttons that ask again under another domain. Below the three buttons, How the lithology zones were made, opened: how Petrophys ran, with the lithology step marked; the flow from the input curves through the mineral solver (clastic domain, 13,418 of 13,652 samples solved) to the 11 lithology zones; and Petrophys's record in its own words. Data: Taranaki Basin Curated Well Logs Dataset (New Zealand Petroleum & Minerals), CDLA-Sharing-1.0.")

## The same from the command line

| In the page | Command line | More |
|---|---|---|
| Choose a well | `--las FILE` | [Evaluate a formation](USAGE.md) |
| Choose the interval | `--tops FILE --formation NAME`, or `--top D --base D` | [Evaluate a formation](USAGE.md#choose-the-interval) |
| Change a setting | `--field-notes FILE`; `/set name=value` in a conversation | [Interpretation settings](reference/INTERPRETATION_SETTINGS.md) |
| Ask | `petroharness ... --question "..."` | [Command line](reference/CLI.md) |
| Watch the work | the steps are in `trace.json` | [Read the work](TRACE.md) |
| Read the answer | `answer.md` | [Records](reference/RECORDS.md) |
| Check a number | `petroharness audit SESSION` (a conversation's folder) | [Audit an answer](EVIDENCE.md) |
| Keep asking | `petroharness chat` | [Conversations](SESSIONS.md) |

## Where next

- More questions, worked through: [Examples](EXAMPLES.md).
- Everything on the page: [Web UI](UI.md).
- What each part of a step's card means: [Read the work](TRACE.md).

Data: GeoLink, NLOD 2.0.
