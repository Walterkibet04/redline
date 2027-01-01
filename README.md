# Redline

An engineering agent that marks up its own work before it issues it. My entry for Google's
[Agent Harness on Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam)
competition.

The benchmark's paper shows where agents lose marks: they meet about nine requirements in ten, yet fewer than
half of their deliverables meet every hard one, and a single missed hard limit takes most of a design's score
with it. An engineering office has routines against exactly that. Redline gives the agent five of them.

| | In an office | In Redline |
|---|---|---|
| **Survey** | Incoming documents are logged with their revision and status | Before the model reads anything, the project folder is listed for it: sizes, pages, sheets, revision and "superseded" marks, and the tools installed |
| **Look** | Drawings are read by eye, title block first | A PDF page or an image is rendered and shown, whole sheet first, then a box around the detail |
| **Register** | Requirements are kept in a register | Each requirement goes in with its source and a command that checks it against the delivered files; the checks run before anything is issued |
| **Review** | A second engineer checks before issue | A second agent gets the brief, the register and the files, but not the first one's reasoning. It goes through the brief sentence by sentence and works the governing numbers out again; its marks go back to the first |
| **Ledger** | A requirements list that leaves the office is looked up line by line | Where the brief asks for a requirements register as a deliverable, every row of the one handed in is looked up in the project documents by a script |

The ledger check exists because of what good runs lose. Twelve of the 29 practice briefs want a register of the
requirements the design was held to, and score it, most of them on the terms that a requirement it does not show earns
nothing. In the organisers' own published runs, 17 hard requirements went uncredited on five of those jobs, and 11 of
the 17 stood in the register all the same, in rows that are hard to trace: two documents or two clauses in one row,
several limits in one value, feet and inches, "see sheet". The script marks such rows (10 of those 11), names project
documents no row cites and requirements the agent noted but did not hand in, and costs no model call. The agent is also
told to fill the register as it reads, not at the end.

A further set of rules comes from watching runs fail, and is about issuing the work at all:

- **The deliverable is tracked by name.** The brief is read for the file it asks for ("write your deliverable to
  ...", "Save it as ..."), so the harness can tell an issued job from one that is still scripts and notes, and a
  real deliverable from the starting stub nobody replaced. An answer is not accepted while that file is missing or
  unchanged.
- **Issue first, then improve.** The agent is told to produce every file the brief asks for before the analysis, from
  the brief's templates where there are any and with its best guesses, each file in its own step, and to write every
  result into them from then on. While the deliverable does not exist it is reminded under a tool result: after 15
  percent of the time (or of the model tokens the job may use) or 25 model turns, a third or 60, and half or 90. One
  that nobody has written again for 30 turns or a fifth of the job is pointed out too, so that a first version does
  not end up as the last. A job that ends before its deliverable exists scores zero, whatever the working behind it is
  worth: on GLM-5.3 a design was finished and checked, and one wrong line in the script that wrote the files, met
  only at the very end, cost all of it.
- **A hold point.** A job that reads on through all three reminders is put on hold after 120 turns or 60 percent of its
  time or tokens. The agent is ordered to write the deliverable with its next call, and until the file exists what its
  calls return is cut to 1,500 characters. The hold is given up after 40 turns, so that a brief read wrongly cannot
  block a job, and comes back once when only about five more turns fit. The stronger models needed it: GLM-5.3 worked on
  through all three reminders, was put on hold after 29 of its 47 replies, and had everything handed in twelve later.
- **Decide on the record.** Where a job checks, verifies, approves or answers something, the governing procedure is the
  list: agent and second engineer go through it item by item, take each condition at the moment it has to hold, leave
  open what the record leaves open instead of filling it in, check the premise before the arithmetic, try to break an
  all-clear before they give it, say what follows and for whom, and walk through the steps they ask for in their order. On nine such jobs the
  organisers' own run scores between 0.21 and 0.68, and hardly any of what it misses is arithmetic: half goes on
  conclusions the record does not carry and items of the procedure passed over.
- **The best version is the one issued**: the round with the fewest failing hard checks, not simply the last one.
  Every round is kept and can be put back.
- **A handover when the engineer writes none.** If a job ends before the model has given its closing summary, the
  harness states what it can see: whether the deliverable the brief names is in place, and which files were
  written. Graders read the final message, and an empty one says nothing about work that may be there.
- **A file is what its name says.** Text typed into a file named `.docx`, `.xlsx`, `.zip` or `.pdf` is not that
  file, and a grader opens it as one. The text-writing tools refuse such a path and name a tool that writes the
  real format, and a deliverable whose first bytes contradict its name counts as not issued.
- **An empty register is pointed out** after 15 turns and once more after 45. What stands in it is given back to the
  agent when older results have dropped out of the conversation.
- **A busy model is waited out** for up to forty minutes. The kit's loop gives up after four, and a job has hours.
- **Notes that come back as a tool call are asked for once more.** Told that no tool may be called, some models call
  one all the same, and the notes or the closing summary they were asked for would be lost.
- **No loops.** A call repeated with the same result, or reworded calls that keep returning the same thing, are
  pointed out. A turn that spends its whole output allowance thinking brings the thinking effort down. A tool call
  cut off at the output limit is told to send the file in parts, more firmly the second time; the size of one
  reply is stated up front.
- **Trim once, not every turn.** When the conversation nears the model's limit, old tool results are cut in one
  step down to a low-water mark, so that fewer turns pay for re-reading the whole prompt.
- **A stop of its own.** The competition allows a job 100 million model tokens, cached input included. The harness
  keeps count, the second engineer's calls with it. At 72 million it starts no further review and says under every
  turn how many more fit; at 90 million it closes the job on the best version. Should the endpoint refuse further
  calls before that, the job is closed on the best version too, or on later work if the checks find it better, with a
  covering note that matches the files.

Two of these did nothing measurable for the small models I could run: the note on cut-off calls and the one-step
trimming. They stay because the argument for them holds at a hosted model's limits; the write-up gives the numbers.

Each routine has a switch (`SURVEY`, `LOOK`, `REGISTER`, `REVIEW`, `LEDGER`, `GUARD` for the rules above, `STEADY` for
the trimming; set to `0` to turn it off), so each can be measured on its own. `LEDGER` reports through the register's
tools and is off when `REGISTER` is. With `SURVEY`, `LOOK`, `REGISTER`, `REVIEW` and `GUARD` off, the harness is the
kit's reference loop, unchanged. `ISSUE_BY` sets when the issue reminders come (`0` for never, and no hold point
either), `RENEW` when a deliverable left standing is pointed out, `HOLD_AT` when the hold point comes, `MAX_ROUNDS`
how often work can be sent back, `MAX_TOKENS` the stop (`0` for none), and `EFFORT_PLAN` the thinking effort by phase
of the job. `MAX_CALLS` is off unless set: for an endpoint that gives so many calls a day, it tells the agent how many
replies it has, and the reminders, the hold point and the review follow the replies as they follow the clock.

`submission.yaml` allows replies of up to 64,000 tokens, thinking included; Gemini 4 Neon's own limit is 65,536. The
thinking level stays at the loop's `high`, one step below the gateway's default for this model: the last step is
reported to add about two index points for some 70 percent more cost. `REASONING_EFFORT: "xhigh"` asks for it.

## Files

```
submission.yaml   how the evaluator installs and starts the harness, and the model it calls
serve.py          entry point: a WebSocket server speaking the competition's protocol
harness.py        Redline itself: the register, the review, the rounds
brief.py          reads a brief for the files it asks to be delivered
survey.py         the document list, built inside the task container with the standard library only
ledger.py         looks up the rows of a handed-in requirements register, inside the task container
look.py           rendering PDF pages and images for the model
base.py           the kit's reference agent loop (Google, Apache 2.0), unchanged
taskbridge.py     the kit's protocol client (Google, Apache 2.0), unchanged
tests/            scripted models, a stand-in evaluator and a check of the register look-up, all without a model
ci/, plan/        how the practice jobs were run on free machines (see below)
artifacts/        what the harness delivered on the practice jobs (see below)
```

## Run it

With the [competition kit](https://github.com/google-research/ple) checked out next to this repository:

```bash
uv run python -m kit check ../redline                                  # build, start and smoke-test the entry
uv run python eval/run.py ../redline --env-file local.env              # the 29 practice jobs
```

`.github/workflows/check.yml` runs that check on every change: build, start, the smoke task, the MCP task and a
cancelled task, on a copy of the entry that points at a scripted stand-in for the model (`tests/check_model.py`).
It tests the plumbing; it says nothing about a model.

To try the flow without a model or Docker:

```bash
pip install -r requirements.txt
python tests/fake_model.py 8099 &
PORT=8765 MODEL_BASE_URL=http://127.0.0.1:8099/v1 MODEL_API_KEY=x MODEL_NAME=fake python serve.py &
mkdir -p /tmp/job && python tests/fake_evaluator.py ws://127.0.0.1:8765 /tmp/job "Write out/report.md"
python tests/check_ledger.py                                           # the register look-up on a made-up folder
```

## How the practice jobs were run

I had no budget for model calls, so the practice jobs ran on GitHub's free 4-core machines, with open-weight
models served by llama.cpp on the same machine as the job: Gemma 4 26B (the weights of one of the competition's
own models, quantised to 3 bits) and gpt-oss 20B. `plan/queue.json` lists what to run; `.github/workflows/dev.yml`
works through it, one practice job per machine. A run comes back as a git ref: the numbers in the open, the full
log sealed, because it quotes practice jobs that may not be shared.

At four to five tokens a second a job gets two or three hours instead of six and far fewer turns than a hosted
model would have, so the scores sit near zero in every configuration. What the runs are for is the comparison:
the same model, the same job, with and without each routine.

A hosted model can take the local one's place: `ci/gateway.py` then stands between the job and the provider, keeps to
the provider's limits, and stops a run at its budget. Only providers that keep nothing they are sent qualify. Two were
used: DeepSeek V4.1 Flash on one dollar of credit, and GLM-5.3 on a free plan of fifty calls a day. Fifty calls are few
for a job, so a run can go on the next day: the model's answers are kept, sealed, and `continues` in the plan has them
given again word for word, until the run stands where it stopped and the model takes over.

One run counts per job and arm. A run that did not reach the end of the agent's time (a full disk, a failed image
build, a lost machine) was started again, and the first run that did reach the end is the one counted.
Two of the twelve jobs with application servers never fit on a free machine's disk in either arm, and for a third
no Redline run reached the end. Some runs were made twice, because a claim ran out while its machine was still
working; where both copies came back, they agree on what was handed in.

## What the runs show

Runs that handed in a deliverable at all, out of the runs made:

| Model and jobs | Reference loop | Redline |
|---|---|---|
| Gemma 4 26B, the twelve design jobs, two and three runs each | 9 of 24 | 30 of 35 |
| gpt-oss 20B, the same twelve | 0 of 12 | 6 of 12 |
| Gemma 4 26B, the five judged jobs without application servers | 0 of 5 | 4 of 5 |
| Gemma 4 26B, the jobs with application servers that reached the end | 1 of 10 | 8 of 10 |

The judged jobs were graded by the same small model, which is a weak and slow judge: it gave four of Redline's twelve
deliverables between 0.07 and 0.16 and two a zero, and could not grade the other six, because it ran out of time or the
grading request was larger than its context. Two of the twelve were plain text saved under a Word file's name; the rule
on file kinds above was added for that. In three reruns it had to act once: refused, the model wrote a real Word file.

The register look-up, on the twelve jobs that ask for a register, one run each with it and without it (Gemma 4 26B):

| | Without | With |
|---|---|---|
| Handed in a deliverable | 8 of 12 | 11 of 12 |
| Rows in the registers handed in | 3 | 49 |
| Scored above zero | 0 | 1 |

Most of the 49 rows are one run's: its first register had one row, the look-up named 22 requirements that were noted
and left out, and the next version had 32. The other gain, the three more jobs handed in, is within what single runs
can differ by.

The two small models fail in opposite ways. gpt-oss hands the job back in its first turn, and what helps is refusing an
answer while the deliverable is missing. Gemma does not hand the job back but runs out of time with nothing
issued, and what helps is the reminder. The write-up has the rest: where a frontier model loses its score on
these jobs, what each routine is for, and what could not be measured without a budget.

### Stronger models

The roof deck job through the two hosted models, one run a row:

| Model and settings | Replies | Handed in | Score |
|---|---|---|---|
| DeepSeek V4.1 Flash, reminders only | 191 | no | 0 |
| DeepSeek V4.1 Flash, with the hold point, cut off by its budget | 93 | no | 0 |
| GLM-5.3, one script for all the files, thinking at its highest level | 43 | no | 0 |
| GLM-5.3, each file in a step of its own, thinking one level lower | 47 | yes | 0.326 |

For scale: in [published runs](https://github.com/NielsRogge/harbor-hf-jobs/blob/044bfc394a2835adcbbec528575a5073c6011b2d/docs/HANDOFF.md)
of GLM-5.3 in another harness, with up to 150 turns, this job scored 0.22, 0.23 and 0.27, and the organisers' own run on a
frontier model scored 0.29. Single runs: they show that finished work now leaves the desk, not what each rule is worth.

### On a Gemini 4

`.github/workflows/google.yml` tries the entry on Google's own models, on the free plan of the Gemini API. That plan may
learn from what it is sent, so it only ever sees two small jobs of my own. The first (`tests/own_job.py`) is a design: size
a rainwater tank from a drawing, a rainfall record and ten numbered requirements, and issue a balance, a register and a
design note. With Gemini 4 Hydrogen:

- **The whole job**: 8 of 8 checks hold, after 19 calls.
- **The second engineer alone**, on the same job finished with ten mistakes planted in it (a superseded drawing, a roof
  that drains elsewhere, an overflow pipe too small, a month that does not follow from the one before, a requirement
  missing from the register and so on): eight marks name all ten and give the right values, after 7 calls. Handed the
  brief's rules as a numbered list as well (`RULES=1`), it finds the same ten.

The second (`tests/own_memo.py`) is a decision: may a contractor close the trench over a new water main? A procedure of
ten clauses and five documents settle it, and some of them settle it with "not determined". Gemini 4 Hydrogen and Gemini
3.8 Flash get all seven findings right, the ones the record leaves open included. Both then ask the contractor for a step
the procedure forbids at that point (to refill the main from the network, which takes the connection that comes after
acceptance), and both run to three pages where the brief allows two. So agent and second engineer now walk through the
next steps in their order and ask whether each is possible when its turn comes. `plan/google.json` repeats the job daily,
with today's agent and with the one before the rules for verifying jobs.

With Gemini Helium answering in the target model's place, the kit's own check of the unchanged entry passes every stage.

## The artifacts folder

`artifacts/` holds what Redline delivered on 17 practice jobs with Gemma 4 26B (3-bit quantisation, on a CPU,
two to three hours a job, and the same model as judge where a job needs one). `submission.yaml` names the
competition's model, which I had no key to run; that is why the kit's review of the folder notes that the harness
changed after the artifacts were made. `.github/workflows/artifacts.yml` fills the folder from the runs listed in
`plan/artifacts.json`. The harness that made each one is the one at this commit:

| Commit | Practice jobs |
|---|---|
| `1bb8a12` | cooling-water-flush-plan, data-hall-device-takeoff, eor-review-corrections, foundation-strategy, frame-extension-method, heat-rejection-life-cycle-cost, lv-cable-sizing, mv-conveyance-study, roof-deck-design, seismic-diaphragm-shear, wind-diaphragm-shear |
| `5a09179` | data-center-site-model, data-hall-mep-routing, landscape-sheet-revision |
| `61fff60` | engineers-estimate-check, les-mesh-resolution |
| `7183c81` | emergency-spillway-check |

## Licence

Apache 2.0. `base.py` and `taskbridge.py` are from the competition kit, © Google LLC, under the same licence.
