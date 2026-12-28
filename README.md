# Redline

An engineering agent that marks up its own work before it issues it. My entry for Google's
[Agent Harness on Physical-Engineering's Last Exam](https://www.kaggle.com/competitions/physical-engineerings-last-exam)
competition.

The benchmark's paper shows where agents lose marks: they meet about nine requirements in ten, yet fewer than
half of their deliverables meet every hard one, and a single missed hard limit takes most of a design's score
with it. An engineering office has routines against exactly that. Redline gives the agent four of them.

| | In an office | In Redline |
|---|---|---|
| **Survey** | Incoming documents are logged with their revision and status | Before the model reads anything, the project folder is listed for it: sizes, pages, sheets, revision and "superseded" marks, and the tools installed |
| **Look** | Drawings are read by eye, title block first | A PDF page or an image is rendered and shown, whole sheet first, then a box around the detail |
| **Register** | Requirements are kept in a register | Each requirement goes in with its source and a command that checks it against the delivered files; the checks run before anything is issued |
| **Review** | A second engineer checks before issue | A second agent gets the brief, the register and the files, but not the first one's reasoning; its marks go back to the first |

A fifth set of rules comes from watching runs fail, and is about issuing the work at all:

- **The deliverable is tracked by name.** The brief is read for the file it asks for ("write your deliverable to
  ...", "Save it as ..."), so the harness can tell an issued job from one that is still scripts and notes, and a
  real deliverable from the starting stub nobody replaced. An answer is not accepted while that file is missing or
  unchanged.
- **Issue early.** When a third of the time or 60 model turns have gone and the deliverable does not exist, the
  agent is told so under its next tool result, and once more later. A job that ends before its deliverable exists
  scores zero, whatever the working behind it is worth.
- **The best version is the one issued**: the round with the fewest failing hard checks, not simply the last one.
  Every round is kept and can be put back.
- **No loops.** A call repeated with the same result, or reworded calls that keep returning the same thing, are
  pointed out. A turn that spends its whole output allowance thinking brings the thinking effort down. A tool call
  cut off at the output limit is told to send the file in parts, more firmly the second time; the size of one
  reply is stated up front.
- **Trim once, not every turn.** When the conversation nears the model's limit, old tool results are cut in one
  step down to a low-water mark, so the prompt cache survives the turns in between.

Each routine has a switch (`SURVEY`, `LOOK`, `REGISTER`, `REVIEW`, `GUARD` for the rules above, `STEADY` for the
trimming; set to `0` to turn it off), so each can be measured on its own. With the first five off, the harness is
the kit's reference loop, unchanged. `ISSUE_BY` sets when the issue reminders come (`0` for never), `MAX_ROUNDS`
how often work can be sent back, and `EFFORT_PLAN` the thinking effort by phase of the job.

## Files

```
submission.yaml   how the evaluator installs and starts the harness, and the model it calls
serve.py          entry point: a WebSocket server speaking the competition's protocol
harness.py        Redline itself: the register, the review, the rounds
brief.py          reads a brief for the files it asks to be delivered
survey.py         the document list, built inside the task container with the standard library only
look.py           rendering PDF pages and images for the model
base.py           the kit's reference agent loop (Google, Apache 2.0), unchanged
taskbridge.py     the kit's protocol client (Google, Apache 2.0), unchanged
tests/            a scripted model and a stand-in evaluator, for testing the flow without a model or Docker
ci/, plan/        how the practice jobs were run on free machines (see below)
```

## Run it

With the [competition kit](https://github.com/google-research/ple) checked out next to this repository:

```bash
uv run python -m kit check ../redline                                  # build, start and smoke-test the entry
uv run python eval/run.py ../redline --env-file local.env              # the 29 practice jobs
```

To try the flow without a model or Docker:

```bash
pip install -r requirements.txt
python tests/fake_model.py 8099 &
PORT=8765 MODEL_BASE_URL=http://127.0.0.1:8099/v1 MODEL_API_KEY=x MODEL_NAME=fake python serve.py &
mkdir -p /tmp/job && python tests/fake_evaluator.py ws://127.0.0.1:8765 /tmp/job "Write out/report.md"
```

## How the practice jobs were run

I had no budget for model calls, so the practice jobs ran on GitHub's free 4-core machines, with open-weight
models served by llama.cpp on the same machine as the job: Gemma 4 26B (the weights of one of the competition's
own models, quantised to 3 bits) and gpt-oss 20B. `plan/queue.json` lists what to run; `.github/workflows/dev.yml`
works through it, one practice job per machine. A run comes back as a git ref: the numbers in the open, the full
log sealed, because it quotes practice jobs that may not be shared.

At four tokens a second a job gets three hours instead of six and far fewer turns than a hosted model would
have, so the absolute scores are low. What the runs are for is the comparison: the same model, the same job, with
and without each routine.

## Licence

Apache 2.0. `base.py` and `taskbridge.py` are from the competition kit, © Google LLC, under the same licence.
