# Web UI

`petroharness ui` runs the harness in the browser. Choose a well and an interval, ask in your own words, follow the
investigation as it runs, then read the answer with its figures, the claims and results behind it, and how each
number was computed. Every run is saved, to come back to, rate and replay. The page asks the same harness as the
`petroharness` command, with the same inputs.

![The web UI with GeoLink 30/6-5 loaded](images/ui-30_6-5-brent-interval.png "A new conversation: GeoLink 30/6-5 loaded from Petrophys's sample wells, with its tops file. 1: the formations of the tops file as buttons, the Brent Group (2841–2958 m) chosen. 2: questions to start with. 3: the chips above the question box hold the well, the interval, the interpretation settings and the options.")

## Start it

```bash
petroharness --launch-ui                                  # opens http://localhost:7860 in your browser
```

With no model given, the page shows the model chosen last in its Model dialog, else it asks for one: nothing starts
at launch, and Ollama starts, or a model downloads, when you connect it ([The model](#the-model);
[Install and set up](INSTALL.md)).
`petroharness ui` starts the same server without opening a browser (for a server you reach from elsewhere). Both
take the options below, for example `petroharness --launch-ui --model-card welllogllm_3_7b --model-url
http://localhost:8000/v1`. On a Linux machine with no display, `--launch-ui` opens nothing and prints the address to
open instead.

The server needs nothing beyond the package. It prints where it listens, the runs folder and the model endpoints, and
runs until you stop it (Ctrl+C). As for the command, a data settings file in `PETROHARNESS_DATA` is the base the
settings start from, and `PETROHARNESS_SKILLS` chooses the default skill library; unset them to ask about a new well
with the defaults.

<details>
<summary>Server options</summary>

| Option | Meaning |
|---|---|
| `--host ADDRESS` | where to listen (default `127.0.0.1`, this machine only); `localhost` listens on both `127.0.0.1` and `::1`; `0.0.0.0` on every interface, so anyone who can reach the port can ask questions and read the files the server can read (the server says so when it starts) |
| `--port N` | the port (default 7860) |
| `--allow-host NAME` | a further host name the server answers when it listens on a loopback address, for a proxy that keeps its own host name (repeatable); without it, the API answers only requests for `localhost`, `127.0.0.1` and `::1` |
| `--runs DIR` | the folder for saved runs and uploads (default `./petroharness-ui-runs`) |
| `--workers N` | questions answered at once (default 4); more wait in a queue |
| `--model NAME` | any chat model, by its served name ([Models](MODELS.md)); without a model option or `PETROHARNESS_MODEL_URL`, the page shows the model chosen last in its Model dialog, else it asks for one |
| `--model-card CARD` | a model card: a YAML file or a packaged card's name |
| `--model-url URLS` | the model endpoints, comma-separated (default `PETROHARNESS_MODEL_URL`) |
| `--open` | open the page in your browser once the server listens (`petroharness --launch-ui` is `petroharness ui --open`) |

The server does not start with a model card that names no model (the `generic` card) and no `--model`: it says to
give the served model's name and exits with status 2.
</details>

<details>
<summary>Open it from another machine</summary>

The server listens on `127.0.0.1` by default. When it runs on a remote machine, forward the port:

- **SSH:** `ssh -L 7860:localhost:7860 HOST`, then open http://localhost:7860 on your own machine.
- **Your editor's port forwarding:** in VS Code, *Ports* → *Forward a Port* → `7860`, then open http://localhost:7860.

Through a proxy that reaches the server under a host name of its own (not `localhost`), the page loads but the server
refuses its requests (403) until you name that host: `petroharness ui --allow-host NAME`.
</details>

## Asking a question

The page is laid out as a chat: the question box is docked at the bottom, and the saved runs are in a drawer (the
menu button, top left). Four chips above the box hold the setup; clicking one opens its settings in a sheet. Enter
sends the question, Shift+Enter starts a new line.

![The start page](images/ui-start.png "The start page. 1: drop a LAS file, upload one, or give its path on the server. 2: Petrophys's sample wells, by dataset; tops marks a well whose formation tops load with it. 3: the model. 4: the chips for the well, the interval, the interpretation settings and the options. 5: the question box.")

The start page gets you to a first question in a few clicks:

- **A well:** drop a LAS file anywhere on the page, upload one, give a path on the server, or click one of
  Petrophys's sample wells (listed by dataset, each with its depth range, its curves and *tops* when a tops file of
  Petrophys has rows for it). A sample with tops loads both.
- **Its interval:** the formations of the tops file are buttons (a name the file lists twice, one button per
  listing), with *Whole well*; *Give depths instead* opens the depths.
- **Questions to start with:** the harness's own example questions on the interval chosen (the same ones it offers
  when a request is outside what it does), and one on a unit inside a formation. A click puts the question in the
  box, to edit or send.

A file dropped on the page loads by its kind: a LAS file the well, a table (CSV, TSV, Excel) the tops file, or your
zones when dropped on *Your zones* in the Interval sheet, and YAML the field notes. Dropped while a conversation is
open, it starts a new one.

| Chip | What you choose |
|---|---|
| **Well** | a LAS file: a path on the server (*Load*) or *Upload a LAS…*. Its header shows: name, depth range and unit, step, samples and every curve (curves that look like a lithology log are marked) |
| **Interval** | the whole well (the default), a formation from a tops file, or depths; and, optionally, your own zones |
| **Interpretation** | what Petrophys interprets the well with: *Petrophys defaults* until you change a setting ([below](#interpretation-settings)) |
| **Options** | the lithology curve, the formation's lithology as you know it, a context profile, the skill library, the step cap, the depth of the answer, field notes |

What is wrong in the inputs (a missing file, a formation the tops file lacks, a base above the top) is said at once,
with what to change, before the question waits for a worker. A LAS file whose depth goes back, as spliced logging
runs leave it, is refused as it loads, with the line and the fix: its overlap would be logged twice and counted twice
in every result.

> WHAT: the depth in 30_6-5_splice.las goes back at line 17920, from 2899.9983 to 2880.0339 m: 2880.0339-2899.9983 m
> is logged twice (spliced runs or a repeated section). WHY: each depth is one sample; a stretch logged twice would be
> counted twice in every result. FIX: keep one run over the overlap so the depths run one way down the file, and load
> it again.

<details>
<summary>The interval, in detail</summary>

- **Whole well:** from the log's first sample to its last. Near the top of a log, often behind casing, only some
  curves may be recorded, and porosity and saturation there are not meaningful: a named interval gets a more focused
  and more reliable answer.
- **Formation (tops):** a tops file (a path, or *Upload a tops file…*), then a formation from the names the tops reader
  finds, each with the interval it would use (its top to its stated base, else to the next deeper top, else to the end
  of the log). When the file states no depth unit, choose it (default: the LAS file's).
- **The tops file is checked as it loads.** An *In this file:* box under its name lists what to fix: a row the reader
  cannot use, a name listed more than once, and formations beyond the log, with a hint when their depths would fit
  the log in the other unit. On 30/6-5, a copy of its tops file with the Ness Formation's base above its top, and one
  written in feet but labelled metres, show:

  > Ness Fm.: line 15: its base 2841 is not below its top 2865, fix the row.

  > 17 of 20 formations fall beyond the log (176.61-3556.08 m); read in ft they fit it. The file's depth unit (m) may
  > be wrong: fix it in the file.

  Such rows stay in the formation list but cannot be chosen: they read "(beyond the log)", or the row's problem.
- **A table of several wells** is read for the loaded well only. `formations_costa.csv` lists the Kharaib-2 interval
  of 17 COSTA carbonate wells, in feet; with HW-3 loaded, the reader keeps its one row, KHARAIB-2 at 7805–8020 ft.
- **A name the file lists twice** is listed once per listing, each its own choice. Taranaki tuhua-7's tops file lists
  Manganui, Taimana, Tikorangi and Otaraoa twice each (its formation labels repeat along the deviated borehole). The
  box says "Manganui is listed 2 times (line 3: 874.014–1250.7468; line 10: 2164.9944–2347.4172): choose the one you
  mean below, or fix the file.", and the list offers "Manganui (1 of 2, line 3) · 874.014 – 1250.7468 m" and
  "Manganui (2 of 2, line 10) · 2164.9944 – 2347.4172 m". The run list names the second "Manganui from 2164.99". On
  the command line, `--top` gives the top of the row meant, and the tops file stays for the other units:
  `--tops FILE --formation Manganui --top 2164.9944`. A top that is no row's top is refused:

  > WHAT: formation 'X' has no row with top D in FILE (…). FIX: give the top of one of its rows (--top D), as the file
  > writes it.
- **Depths:** a top and a base (both included), their unit (default: the LAS file's) and an optional name. An empty
  top starts at the top of the log, an empty base runs to its end.
- **Your zones (optional):** a table of your own zones (zone, top, bottom; CSV, TSV or Excel), by its path or *Upload
  a zones file…*. They frame the answer in place of the lithology zones, which stay available. The file is checked as
  it loads: the zones it lists, then zones that overlap (each sample belongs to one zone, so a question with such a
  file is refused at *Ask*) and zones beyond the log. On 30/6-5, a file with a zone Brent at 2841–2958 and a zone
  Below TD at 3600–3700:

  > zones_belowtd.csv: 2 zones (Brent, Below TD)
  >
  > In this file: Below TD (3600-3700) lies beyond the log (176.61-3556.08 m): it gets no sample, and answers say so.

  The Interval chip then adds "· your 2 zones"; *Remove zones* drops them.

Data: GeoLink, NLOD 2.0. Costa Gomes, Geiger and Arnold (2022), COSTA model, Heriot-Watt University, CC BY.
Taranaki Basin Curated Well Logs Dataset (New Zealand Petroleum & Minerals), CDLA-Sharing-1.0.
</details>

<details>
<summary>The options, in detail</summary>

- **Lithology curve:** detected by default; with none, the zones are runs of the lithology Petrophys's mineral solver
  gives; with neither, shale-volume bands.
- **The formation's lithology** as you know it: it reaches the model with the question, marked as your statement.
- **Context profile:** a Petrophys context profile, for wells of a known context package.
- **Skill library:** the packaged one, none, or a library folder.
- **Step cap:** the investigation's maximum number of steps.
- **Depth of the answer:** by default the model first says whether a question is direct (a value, a setting or a fact
  that one or two lookups state), and a direct question gets a short answer in about a minute; *A full investigation
  for every question* turns that off.
- **Field notes:** a path on the server, or *Upload field notes…*. Its name, settings and notes are checked at once;
  its settings show in the settings panel as "Field notes: value", and a value you set there is used instead. The
  Interpretation chip names the notes ([Conversations](SESSIONS.md#field-notes)).
</details>

### Stopping a question

While a question is waiting or being answered, the button of the box at the bottom is **Stop** (a square), not Ask.
A click stops that question:

- A question still waiting for a worker is taken off the queue.
- One being answered ends as soon as the model call in flight is left, usually within a second; the button reads
  *Stopping* meanwhile. During the first phase, while Petrophys interprets the well, it ends when the well is ready.
- The run then reads **Stopped**: no answer was written, and nothing is shown as an error. The steps it had done stay
  on the page, and the results it had opened stay in the conversation.
- The box is free again. The next question continues the same conversation and is told that the stopped one was not
  answered. A question stopped before it was read leaves no question in the conversation: ask it again, or another.

![The Stop button, and a stopped run](images/ui-stop.png "Top: the box while question 1 is being answered on GeoLink 30/6-5, Brent Group; its button is Stop. Bottom: the run after a click, 40 s in: its status reads stopped, and the steps list ends where it was stopped, in the investigation. The box is free for the next question.")

## A conversation

Once an answer is on screen, the box continues its conversation: the next question runs on the same well, interval
and settings, starting from the results already opened. The chips show the conversation's well and interval, locked,
and the note under the box says which question it will be. **New conversation** (top right, or its chip) starts
another, with the current well, interval and settings in the chips, ready to change. Opening a run from the drawer
makes the box continue that run's conversation.

![A follow-up question](images/ui-30_6-5-brent-followup.png "A follow-up: question 2 of the conversation on GeoLink 30/6-5, Brent Group, answered in 3 min 11 s over 6 steps. Question 1 sits above it in a box that opens to its answer; under question 2, its steps first, then its answer. The evidence now counts the results of both questions (23).")

<details>
<summary>Changing a setting in a conversation</summary>

In an open conversation the Interpretation chip opens the settings panel on the conversation's own well and settings.
Change any of them and choose *Use from the next question*: the chip and the note under the box say what changes
("Continues this conversation as question 5, with Cementation m default → 1.8"; *Keep the settings* drops it). The
well is interpreted again with them before the next question is answered. Its header says "Changing the settings for
this question" while it waits, and names the change ("Settings changed for this question: …") as soon as the server
has made it. The earlier questions above it are marked "before the settings change at question 5", and later
questions keep the settings ([Conversations](SESSIONS.md#changing-a-setting)).
</details>

<details>
<summary>Earlier questions on screen</summary>

Above the question shown, on every tab, each earlier question of its conversation is a box with its number, the
question and the answer's first sentence. Opening a box shows the whole answer with its figures, a link to that
question's own page and its audit trail. With more than three earlier questions, the last two show and the rest are
one click away. The question shown says its number ("Question 3 of this conversation"). Opened from the drawer, an
earlier question says when the conversation went on after it, with a link to the latest; a question asked there
still continues the conversation at its end.
</details>

## Interpretation settings

The panel lists every setting Petrophys's interpretation takes (`petrophys.workflow.DynamicWorkflowConfig`, read from
the installed library) and the harness's zone rule, in groups: Zones, Clay volume, Porosity and matrix, Formation
water, Water saturation, Permeability, Net reservoir and pay, Temperature, Mud, Lithology and Input handling. A search
box finds a setting by name or by its help. Each row shows the setting, Petrophys's own help, its control and its
default; a changed setting is marked, with *Reset to default*, and *Reset all* clears them.

![The interpretation settings panel](images/ui-30_6-5-brent-settings.png "The settings panel on GeoLink 30/6-5, Brent Group. 1: the bar previews the interval as Petrophys zones it (20 lithology zones, from the lithology log LITHOLOGY_GEOLINK). 2: the groups of settings. 3: the Zones group, each setting with its help, its control and its default.")

The bar at the top previews the interpretation on the chosen well and interval as you change settings: the lithology
zones you get, drawn as a strip, and in each row the value Petrophys applied on this well. A setting that cannot be used is said
there and at *Ask*. The run records the settings it ran with, and later questions of its conversation keep them.

<details>
<summary>The groups and defaults, in detail</summary>

- **Zones:** the minimum zone thickness (in the well's depth unit), the shale-volume band edges that zone a well
  with neither a lithology log nor a solved lithology, and one zone for the whole interval.
- **Clay volume:** the GR method and endpoints, SP. **Porosity and matrix:** matrix, ρma, matrix neutron, Δtma,
  fluid. **Formation water:** Rw, salinity. **Water saturation:** the model; a, m, n; the shaly-sand parameters.
  **Permeability**, **Net reservoir and pay** (the cutoffs), **Temperature**, **Mud**, **Lithology** and **Input
  handling**.
- **Defaults:** the policy's for the zone rule and the VCL, SW and PHIE cutoffs (for PHIE, the policy's clastic
  cutoff), Petrophys's for the rest, where *auto* means read from the LAS header or derived from the data.
- **Preview:** the well is interpreted once and kept, so a later preview, and the question that follows, reuse it.
  Each row's applied value is in the unit its step records (GR clean 20 API, a 0.81).
- **Refused:** a value of the wrong kind, a choice Petrophys does not accept, band edges out of order. Petrophys
  settings cannot be combined with a context profile, which fixes its own.
- **Recorded:** the run's Details tab lists the settings; the methods panel, the computation graph and the audit trail
  show the values used.

Every setting: [Interpretation settings](reference/INTERPRETATION_SETTINGS.md).
</details>

The start page says how every well is interpreted: Petrophys's default dynamic workflow (shale volume, porosity,
lithology, water saturation, permeability, net pay), with a link to the interpretation settings for changing how
before you ask.

## Following a run

The run's header shows the question, its status (queued, running, done, stopped, error; *asks you* or *outside* for a run that
ended by asking you back, [below](#when-the-harness-asks-you)), the LAS file, the interval, the time so far and the
model endpoint. While all workers are busy, a new question shows its place in the queue.

Under it, a line says in plain words what the run is doing now (waiting for a worker, Petrophys interpreting the
well, reading the question, "Investigating, step 3 of at most 8; step 2 worked on: ...", settling the claims,
writing, checking the numbers) and the time left: once the question is read as direct or as an investigation, the
median time of this server's answered runs of that kind, as "About N min left: investigations here take about M min
(K runs)". With fewer than three such runs, no time is guessed.

The run itself is two columns:

- **Steps**, on the left, is the run as a list: the well interpreted, the question read, each step of the
  investigation under what it set out to find, the findings agreed, the answer written, the numbers checked. A
  finished step has its time and what it learned (*Learned 4 things*, *Updated 2*). The step in flight is marked,
  and what is still to come is listed under it (*More steps, as it needs them · up to 5 more*). Click a step to
  open its card.
- **The cards**, on the right, are the same steps in full. The well's card holds its log plot. The step in flight
  shows the model's reasoning as the model writes it, all of it (*Thinking · 9 s · 6,897 characters*, then *Writing
  its reply*), with the results it is working from under it. Scroll up in the reasoning to read back; *Jump to the
  latest* returns to where the model is writing. When the call ends, the card becomes the step's record: what it
  did, what it learned and what it looked up next ([Read the work](TRACE.md)).

![A question being answered](images/ui-30_6-5-brent-progress.png "Question 1 on GeoLink 30/6-5, Brent Group, 62 s in. 1: the steps so far, each with what it learned. 2: the step in flight. 3: what is still to come. 4: the card of the step before, here the findings it added and updated. 5: its reasoning, on a click. 6: the step in flight: thinking for 9 s, 6,897 characters so far. 7: its reasoning, as the model writes it. 8: the Stop button.")

## Reading the answer

When the answer is in, the **Interpretation** tab reads top to bottom in the order the work was done: how it got
there, the answer, what it found, then the figures and the checks. The steps list stays on the left, with *The answer*
as its last row. A run that ends while you follow it moves down to the answer; a saved run opens at its answer.

1. **How it got here:** the steps, each a card that opens to what it did and what it learned, the well's card first
   ([below](#the-card-of-the-well)). Each part of a card, explained: [Read the work](TRACE.md).
2. **The answer**, shown once and whole. Its opening answers the question; then each thing the question asks has its
   own part, headed in plain words by what it asks, with the numbers and intervals it rests on and what limits it.
   Above it: the checker's outcome (every number traced to a computed result, or not) and *Copy*. Under it: the
   findings it rests on, by confidence, and the results computed. Click a number to see every computed result that
   shows it, or a zone to find it on the logs. The questions of the conversation are listed above the run. When the
   harness told the model something under the question, the answer starts with a **Before you read:** strip
   (*The Interpretation page, in detail*, below).
3. **What it found:** the findings the answer rests on, as one list numbered from 1, in the model's words. A finding
   leads with its plain statement and its confidence, and opens to its numbers, to what could change it and to the
   values of the zones it names, one bar per zone. *Show on the logs* marks its zones on the well's logs
   ([below](#the-logs-beside-the-findings)); *rests on* lists the computed results it cites, each a click from its
   text.
4. **Figures**, drawn by Petrophys from the results the answer rests on.
5. **How it was computed** ([below](#how-it-was-computed)), the methods and parameters, and the audit trail. Then
   rate the answer (good, partly or wrong) with a note.

![An answer on the Interpretation page](images/ui-30_6-5-brent-answer.png "Question 1 on GeoLink 30/6-5, Brent Group, answered in 4 min 35 s, where the page lands when the run ends. On the left, the 11 steps, ending with The answer. On the right, the answer, whole: the checker's outcome above it (every number traced to a computed result) and Copy; then its opening summary and the first of its parts, each under a heading in plain words. Under the answer, its findings and the results it rests on, then What it found. Numbers and zones in the text are links.")

![What it found](images/ui-30_6-5-brent-findings.png "What it found, for question 1, with finding 3 opened. 1: its number in the list. 2: the model's confidence. 3: its detail: the numbers behind it, what could change it, and the id the steps know it by (C4). 4: the values of the two lithology zones it names, a bar per zone, with the net-pay step's cutoffs. 5: Show on the logs, and the result it rests on.")

![A step's card, opened](images/ui-30_6-5-brent-work.png "How it got here, with step 8 opened. 1: the step in the list. 2: what it set out to find, in the model's words. 3: the computed result it read. 4: what it learned: two findings updated. 5: the lookups it asked for next, in plain words. 6: its reasoning, 14,591 characters, on a click. Each part, explained: Read the work.")

### The card of the well

The first card is the well as Petrophys interpreted it: the interval as a log plot with its zones, the zones the
answer names most marked. Under the plot:

- **A question about the lithology.** A well with its own lithology log is zoned by it. A well without one is zoned
  by the lithology Petrophys's mineral solver gives, and the card asks whether that lithology is right, with buttons
  that ask the question again with the solver's domain changed (*It is a carbonate*, *It is clastic*, *Let the logs
  decide*): in the clastic domain, Petrophys's default, a carbonate's limestone can come out as sandstone. A well
  with neither is zoned by shale-volume bands.
- **Lithology zones:** the zone table, each zone with its depths, its thickness and its mean values.
- **Lithology:** each lithology's zones, thickness and share of the zoned thickness.
- **How the lithology zones were made:** how Petrophys ran (its dynamic workflow with its default settings, or the
  settings you changed), its steps in order with the one the zones come from marked, and a flow from the curves to
  the zones: for a solved lithology, the input curves, the solver's domain and method, the samples it solved, and
  its record's decisions in its own words.
- **Open the logs beside the findings**, and **All the logs →** for the Well logs tab.

The page says which zones they are wherever it names them. Zones read from a lithology are **lithology zones**, and
zones of shale-volume bands are shale-volume zones. With a zones file of your own
([The interval, in detail](#asking-a-question)), the page says *your zones* and calls each by your name for it: on
the plot, in the tables, in a step's lookups and in what is marked on the logs. A text that names one of them, by its
name or by its id (Z1, Z2, …), links to the logs. The third button then reads **Where the zones come from** and
shows the lithology zones that lie under yours.

![How the lithology zones were made](images/ui-tuhua-7-zones-made.png "The well's card of Taranaki tuhua-7, McKee Formation, a well without a lithology log. Top: the question about the lithology, with the buttons that ask again under another domain. Below the three buttons, How the lithology zones were made, opened: how Petrophys ran, with the lithology step marked; the flow from the input curves through the mineral solver (clastic domain, 13,418 of 13,652 samples solved) to the 11 lithology zones; and Petrophys's record in its own words. Data: Taranaki Basin Curated Well Logs Dataset (New Zealand Petroleum & Minerals), CDLA-Sharing-1.0.")

### The logs beside the findings

A finding's *Show on the logs*, or a layer named anywhere in the text, opens the log viewer in a panel beside the
conversation: a click on one layer shows that layer alone, zoomed to fill the panel however thin it is; a finding that
names several shows them apart, to compare. The finding then reads *On the logs now*. The page stays where you are
reading, and the panel stays on screen while you scroll, also while a run is going. *All layers* goes back to the whole
interval; *Close* puts the viewer back in the well's card.

In a window narrower than about 1,900 px the steps list gives its place to the panel while it is open, and in a
narrow window the panel lies over the page.

![The logs beside the answer](images/ui-30_6-5-brent-panel.png "The logs beside the answer, after a click on L3 in it (GeoLink 30/6-5, Brent Group). L3 fills the panel between its two orange limits: an interbedded layer of coal 34%, silt 31%, crossbedded sand 22% and sand 12%, each bed in the lithology column, with the bad-hole stretches shaded. On top, the list of every layer, and the legend of the lithologies and flags. Data: GeoLink, NLOD 2.0.")

![Your own zones, by their names](images/ui-30_6-5-etive-your-zones.png "GeoLink 30/6-5, Etive Formation, asked with a zones file of three layers (Etive A, Etive B, Etive C). The findings name the layers by their ids (Z1 to Z3) and by your names; Show on the logs on finding 1 marks them on the logs, where the zone column carries your names, and the panel's head reads Marked: your zones Etive A, Etive B, Etive C. Data: GeoLink, NLOD 2.0.")

| Tab | What it holds |
|---|---|
| **Well logs** | the log viewer (below) with every track of the interpretation; Petrophys's own log display of the interval; and the zone table |
| **Evidence** | by question part, each claim with its grade, what weakens it, the code's checks and the results it rests on; *All results* lists every result the model read, with a filter |
| **Details** | steps, model calls, tokens, time; the interval and its zones; the topics, measurements and skills used; the data settings and the Petrophys version; the inputs |

`answer.md` and `trace.json` open from the run's header.

![The Well logs tab](images/ui-30_6-5-brent-logs.png "The Well logs tab: the Brent Group as Petrophys interpreted it, on the tracks of its own log layout. On top, the 32 lithology layers, the thinner beds between two of them included, with the answer's two outlined; under them, the legend of the lithologies and of every flag. Data: GeoLink, NLOD 2.0.") ![The Evidence tab](images/ui-30_6-5-brent-evidence.png "Evidence, by question point: part 1 with its claim C1, of moderate confidence, what it means, what weakens it, what the code's checks say and the result it rests on, a click from its full text.")

### The log viewer

The same viewer is in the well's card, in the panel beside the conversation, on the Well logs tab and, with **⤢**, full
screen. It draws the tracks of Petrophys's own log layout, in Petrophys's colours, scales and shadings.

- **The layers, on top:** every layer is listed with its lithology, colour and thickness. Click one to see that layer
  alone, zoomed to it with a little of what lies around; its **+** adds it beside the ones shown, to compare them on
  the same tracks (up to six, each in a plot of its own). **‹** and **›** go to the layer above and below, *All layers*
  back to the whole interval, and *The answer's* shows the layers the answer rests on. The box finds a layer by its id,
  rock or depth. A layer on the logs can be clicked too.
- **The legend:** each lithology on screen with its colour, pattern and share of the depth shown; click one to list
  only the layers that hold it. An interbedded layer is drawn bed by bed in the lithology column, and its colour in the
  list is striped by the share of each lithology.
- **The layer table:** under the logs, each layer with its depths, thickness, samples, mean values and flags. An
  interbedded layer has its flags on its own row and, under it, a row for each lithology of 10% of it or more: that
  rock's share, mean values and flags. The bars under a finding show the same values.

  ![The layer table](images/ui-30_6-5-brent-layers.png "The layer table, first rows (GeoLink 30/6-5, Brent Group). L3 and L6 are interbedded: their own rows give the flags and no mean, and the rows under them give each rock's share, mean values and flags. Data: GeoLink, NLOD 2.0.")

- **The flags:** every flag Petrophys computed, net rock, net reservoir, net pay, reservoir quality, seal, gas
  crossover, bad hole and the prime targets, each a strip in its own colour, named in the legend; click one to take it
  off. Bad hole is also shaded across the tracks. *none here* says a flag was computed and is set nowhere; *Not
  computed* names the flags this well has no values for, and pointing at one says what it is computed from (bad hole: a
  caliper and a bit size, or a density correction).
- **Depth:** scroll moves along depth, Ctrl + scroll, the **−** and **+** buttons or keys zoom, *Fit* goes back. The strip
  on the left of the full screen is the whole extent with the part on screen marked; click or drag in it to jump.
  Zoomed in, the curves are drawn from every sample, with a dot on each when there is room; zoomed out, from every n-th
  (the viewer says which).
- **Full screen:** the question's interval or the whole well, from its first sample to its last; and *Choose curves*,
  the list of every curve with a value here, marked **LAS** (measured: in the LAS file) or **PP** (computed by
  Petrophys). Click a curve to add it as a new track, or to a track chosen under *Add to*; click it again to take it off. A track switches
  between a linear and a log scale, and each curve's left and right edge values can be typed in.
- **Read-out:** move over the logs to read every curve on screen at a depth, with its layer and the flags set there.

The viewer changes no result: it draws the well as Petrophys interpreted it for this run.

![The log viewer](images/ui-30_6-5-brent-viewer.png "The log viewer, full screen, comparing two layers: L9, crossbedded sand, above L11, sand, each zoomed to its own depths. The strip on the left is the whole interval with both marked. The track heads read every curve at the depth under the pointer, and the bar below its layer, lithology and flags. Data: GeoLink, NLOD 2.0.")

### How it was computed

Under the figures, a graph draws what the answer rests on, left to right: the measured logs, the Petrophys steps
that computed its curves (with key parameters such as Archie's a, m, n and Rw), the results the model opened, the
findings and the answer. Click a box to light up its path, or a number in the answer to follow it back to the measured
logs. It is drawn from the conversation's evidence graph ([Audit an answer](EVIDENCE.md)).

![How it was computed](images/ui-30_6-5-brent-lineage.png "How it was computed, for that answer, after a click on 0.1988 (the mean total porosity of the zones): the number appears in result E1. Lit are the measured logs, the Petrophys steps that computed the curve with their key parameters, the result, the two findings that cite it and the answer.")

Under it: **Methods and parameters this answer rests on** (read from the well's record) and the **Audit trail**,
every number's path from the answer back to the LAS file.

<details>
<summary>The Interpretation page, in detail</summary>

- **The well's card** plots gamma ray, resistivity, density and neutron, shale volume, porosity, water saturation,
  permeability, the mineral volumes, every flag, the lithology column and the layers: it is the log viewer.
- **A step's card** shows what the step set out to find, the computed results it read, the findings it added,
  updated or dropped, the lookups it asked for next in plain words with the results they gave, and any harness
  note; the card of the question as read shows its topics and what it names; the cards after the investigation
  show the findings agreed, the answer written and what the checker found before a repair. *Show its reasoning*
  opens the call's reasoning, which comes from the model server's reasoning field; a server that returns none
  shows the cards without it, as do runs saved before the reasoning was kept.
- **A finding** leads with the plainer of the model's two texts for it (what it found, what that means) and gives
  its confidence. Its detail holds the other text and what could change it; *Values by lithology zone* draws a bar
  per zone for each curve it names, with the net-pay step's cutoff and the zones it names marked.
- **Before you read:** what the harness told the model under the question, worded for you: a measurement the well's
  record does not hold ("Not in this well's record: NAME (no CURVE curve)."), or holds with no value in this interval
  ("In this well's record but with no value in this interval: NAME (CURVE: why)."); a unit the tops file lacks ("Not
  a unit of the tops file: NAME. No value of another stretch is given for it; the file lists …"); and your zones with
  no sample here. On 30/6-5, Brent Group, with the zones file above: "Your zone Below TD, 3600–3700 m: no sample of
  the log, which runs 176.61-3556.08 m. Nothing is computed for it." Runs saved before these notes were recorded as
  data show the lines the model was given.
- **The answer** is shown whole, part by part, with nothing folded. The writer never numbers the parts of the
  question ("Point 2"): each part is headed in plain words, and the workflow's sections are named in plain words
  (the integrated hydrocarbon screen), not by their keys.
- **A figure's caption** names the Petrophys function and the result or curves it drew
  ([Conversations](SESSIONS.md#figures)).
- **Well logs** shows each curve on its conventional scale (else the range of its values); move over the logs to read
  every curve at a depth, and click a zone, or a row of the zone table, to pick it.
- **Evidence** shows each result laid out as tables, or as the text the model read.
- **Details** also lists each model call's usage and the checker's rounds.
</details>

## When the harness asks you

Type anything. A message that says what to look at, if only by one word ("porosity"), is worked on at once. One that
does not, or that turns on something only you know, gets one short question back, with two to four choices to click.
One that needs nothing computed gets a reply in words. Either way it takes seconds and computes nothing.

On 30/6-5, Brent Group, "what is this about ?" got:

![The harness asks before it starts](images/ui-brent-asks.png "The answer to a message that names nothing to look at: what the interval is, one question, and a button per choice. The steps on the left show how it got there.")

- **Click a choice, or answer in your own words.** Your answer is read with the question: the next run's page shows
  how ("Read as: …") under what you typed.
- **At most two questions in a row.** After two, the harness works on the likeliest reading.
- **A reply in words** answers a greeting, "how does this work?", or "what does net pay mean?", and offers questions to
  go on with.
- **Nothing is asked in the middle of an investigation.** Once work starts, it runs to the answer.
- **A full investigation for every question** (advanced options) works on every message without this first look.

A question that names a stretch the well holds twice, or one the harness cannot use, is always asked back. On tuhua-7,
with McKee as the interval, "What is the mean gamma ray of the Manganui?" got:

> The tops file lists Manganui 2 times (line 3: 874.014-1250.75 m, line 10: 2164.99-2347.42 m). A name listed more
> than once is not one stretch, so I have not computed on it: which one do you mean, or all of them? Reply with its
> depths (for example /scope 874.014-1250.75 m), or fix the tops file so each listing has its own name, and ask again.

![The harness asks which one](images/ui-tuhua-7-asks.png "The card of that question: the harness's text, one button per choice, and the note that nothing was computed yet.")

with the buttons "Manganui 874.014-1250.75 m", "Manganui 2164.99-2347.42 m" and "all 2 of them". Clicking the first
asks the same question on that stretch. The run header shows "on Manganui (874.014-1250.75 m) · your choice", and
the answer opens: "Mean GR of the Manganui (874.014-1250.75 m) is 87.1935 API, log-indicated, computed over all 2473
gamma-ray samples of that stretch." The stretch you chose holds for that question; the question's own reading does
not replace it.

<details>
<summary>What the harness asks about</summary>

| The question | The card | The buttons |
|---|---|---|
| names nothing to look at ("what is this about?", "help", "run it") | what the interval is, and what you would like to know | what you may mean, each a full question |
| points at something nobody said ("the other method"), or turns on your own limit, value or purpose ("is it above our limit?") | the one thing missing | likely answers |
| needs nothing of the well computed ("hi", "what is a cutoff?", "how long does it take?") | the reply, headed "PetroHarness" | questions to go on with, or none |
| names a unit the tops file lists more than once | which listing, or all of them, or fix the file | one per listing ("Manganui 874.014-1250.75 m") and "all 2 of them": the same question on that stretch |
| names a unit whose row the tops file reader cannot use | the row's problem: fix the row, or give the stretch by its depths | when the row has a top and a base: "NAME as TOP-BASE m (the row's depths, in order)" |
| names a unit the file lacks but close to units it lists | did you mean one of them | each close unit: the question with that unit's name |
| names a bare name several units share | which one | each unit with its depths: the question with that unit's name |
| is outside what it does ("Write me a short poem about the rocks in this well") | "That is outside what I do here", what it answers, and an example | three example questions on the interval, such as "What is the mean porosity of BRENT GP. 2841.02-2957.91 m?" |

- A unit the tops file lacks, with no close name, is not asked about: the answer is computed, and its *Before you
  read:* strip says the unit is not in the file.
- The status pill and the runs drawer read *asks you*, *replied* or *outside* for such a run. Above a later question,
  its box opens "Asked you: …", "Replied: …" or "Outside what it does: …".
- The run's steps list shows how the message was taken under *Your message*: what it names, and how the harness went on.
  How the choice is made: [the desk](GRAPH.md#the-desk).
- A run that asked back is a question of its conversation: the next question, a choice or your own words, continues
  it.

Data: Taranaki Basin Curated Well Logs Dataset (New Zealand Petroleum & Minerals), CDLA-Sharing-1.0. GeoLink, NLOD 2.0.
</details>

## Saved runs

The **Runs** drawer lists every run, newest first, with its status and rating; filter by any word. *Ask again or
edit* starts a new conversation with a run's inputs and question in the box. Runs a stopped server left unfinished
are marked interrupted when it starts again; a question you stopped yourself reads stopped.

**Replay.** A finished run's *Replay* (or the address `#replay=<run id>&speed=8`) plays the run again from its saved
events, `speed` times faster. Nothing is recomputed and no model is called, so it works with the model servers down.

<details>
<summary>The runs folder</summary>

| File | What it holds |
|---|---|
| `<run id>/run.json` | the inputs, every live event, the answer, what the page shows of the trace, the rating |
| `<run id>/answer.md` | the answer with its header, as the command writes it |
| `<run id>/trace.json` | the full trace, as the command writes it |
| `<run id>/figures/` | the answer's figures and `overview.png`, the interval as Petrophys displays it |
| `<run id>/session/` | in a conversation's first run only: the conversation itself (its log, answers, traces and tapes), which every follow-up goes on with ([Conversations](SESSIONS.md#the-session-folder)) |
| `uploads/` | the uploaded LAS, tops, zones and field notes files |
| `.cache/` | the interpreted wells, shared by every run |

A replay plays the READ, each step with its actions and results, the settle step, the writer and the checker, then
the answer. In the browser console, `__replay.open(id, 0)` then `__replay.seek(t)` shows the run as it stood `t`
seconds in.
</details>

## The model

The top bar names the model on a button, with a dot: green when the model answers, amber when it answers in a way that
is not ideal on this computer (part of it on the CPU, for example; a bar under the top bar says what, until you dismiss
it), orange while it is being made ready, red when it does not answer. The button opens the **Model** dialog, which connects another model while the server runs:

- **On this computer**: WellLogLLM-3.7B as a GGUF in Ollama (recommended, in four quantizations), or any model Ollama
  can pull. PetroHarness runs Ollama (yours, or its own, downloaded once) and checks this computer: its memory, its GPU (Apple silicon, NVIDIA or AMD) and the disk space for the download,
  marking what is not ideal with what to do. Then it pulls the model, makes a copy of it with a 65,536-token context,
  loads it, and says where Ollama put it: all on the GPU (on a Mac, through Metal), part on the CPU, or on the CPU.
- **A vLLM server**: the command that serves WellLogLLM-3.7B with vLLM, with a Copy button; then the server's
  address and API key, the models it serves, and how the harness calls the one you choose.
- **OpenRouter**: your API key, and OpenRouter's models with their context window and price, searchable.

While a model downloads, a bar under the top bar follows it (the dialog's **Stop** stops it). Once the model answers,
the next questions use it; questions already asked keep the model they were asked with. The choice is kept for the next
start and for the `petroharness` command, and a key you give is kept on this computer, readable by you only
([Install and set up](INSTALL.md#5-where-petroharness-keeps-your-choice)). When no model answers as the page opens, the
dialog opens by itself. A server listening beyond this computer (`--host 0.0.0.0`) keeps the model it was started with.

![The Model dialog's vLLM server route](images/ui-model-vllm.png "A vLLM server: 1, the command that serves WellLogLLM-3.7B, to copy onto your GPU server; 2, its address and API key: Check the server lists the models it serves, then Connect.")

## Model endpoints and the queue

The top bar shows each model endpoint as a dot, green when it answers `/v1/models` with the model the harness asks for
(hover for its address and load). Each question goes to the least busy endpoint that answers; `--workers` questions run
at once, and the top bar counts those running and waiting.

## The API

The page uses a small JSON API, which also serves scripts. On GeoLink 30/6-5, with `$LAS` and `$TOPS` set as in
[Evaluate a formation](USAGE.md):

```bash
curl -s -X POST localhost:7860/api/ask -H 'Content-Type: application/json' -d @- <<EOF
{"las": "$LAS",
 "question": "Which zone has the best reservoir quality?",
 "interval": {"mode": "tops", "tops": "$TOPS", "formation": "BRENT GP."}}
EOF
```

It returns the run id; `GET /api/job/ID` follows the run, `GET /api/run/ID` reads it when done, and
`{"follow": RUN_ID, "question": "..."}` asks a follow-up. The routes cover everything the page shows: a LAS header,
a tops file's formations, a zones file, uploads, the settings and their preview, the runs, a run's files, figures,
audit trail, conversation and lineage, and ratings. Every route, field and event: [Web UI API](reference/WEB_UI_API.md).

<details>
<summary>The inputs of a question</summary>

`interval` is `{"mode": "whole"}` (the default), `{"mode": "tops", "tops": PATH, "formation": NAME[, "unit": "m"]
[, "top": D]}` (`top`: the top of the row meant, for a name the file lists twice) or `{"mode": "depths", "top": D,
"base": D[, "unit": "ft"][, "name": LABEL]}`. The other inputs are `lithology_curve`, `formation_lithology`,
`profile`, `skills` (`default`, `none` or a folder), `max_steps`, `depth` (`investigate`: a full investigation for
every question; left out: the model decides), `interpretation` (setting name to value, as `GET /api/settings` lists
them), `field_notes` and `zones` (each a file on the server, or the path an upload returned).

A follow-up runs on the same LAS file, interval and settings, and the run it follows must have finished. A follow-up
that carries `interpretation` changes the conversation's settings from that question on: the object is the full set
to run under, so a setting in force that it leaves out goes back to its default. A question that carries `scope`, a
list of stretches (`["874.014-1250.75 m"]`), runs on them as the user's choice: it is how the page sends a choice of
a question back.

A script sends its `POST` bodies as JSON (`Content-Type: application/json`), or an upload with its `X-Filename`
header. The server refuses (403) other `POST` requests, requests from another site's page, and, on a loopback
address, requests for a host name it does not answer (`--allow-host`).
</details>
