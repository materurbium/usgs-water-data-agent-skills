# Details: USGS water data skills for AI agents

This page has the detail behind the [main README](../README.md): why I built it this way, the trade-offs, what is inside each skill, how the test works, full results, limits and file layout.


## Why I built this this way (thought process & trade-offs)

### Why small skill files instead of one giant system prompt

The usual first idea for teaching an agent an API is to paste every rule into one long system prompt (the standing instructions the model reads before every question). That works for a small job, but it breaks down once an API has several kinds of questions:

- **Everything is loaded every time.** A question about today's river height would carry the rules for flood peaks, daily history and finding gauges too. That wastes tokens and buries the one rule that matters.
- **It is hard to review.** One long block of mixed rules is hard to read, fix and track over time.
- **Nothing says when a rule applies.** In a wall of text, the agent has to guess which part fits the question in front of it.

So I split the instructions into four short Markdown files (plain text with simple formatting), one job each, all under 80 lines and each ending with a worked example using real values. Every file starts with a name and a one-line description saying when to use it. During a run, the agent sees only those short descriptions at first and opens a full file with `read_skill` when it needs it.

### Why I designed and structured the skills by hand

I decided the content and structure of every skill from the official USGS docs and from live calls made for this project on December 13, 2026. When the docs and the live API disagreed, the skill follows the live API and says so — for example, the docs say `datetime=P7D` ("the last 7 days") works, while the live API rejects it with an error.

I chose hand-written files over pointing the agent at a generated API list for three reasons:

- **The mistakes are the point.** A list of endpoints (the specific web addresses an API offers) tells an agent what it *can* call, not what quietly goes wrong. Those warnings come from running live calls and writing down what happens.
- **Every line is readable and reviewable.** Because each skill is plain text, a person can read exactly what the agent is told, and Git tracks every change.
- **Staleness is testable.** Running `python -m harness.verify_claims` rechecks all 24 live claims in the skills and points to the exact file to update if USGS changes something.

### When a managed platform or an automatic tool list makes sense

Hand-written files are not the right answer for every team:

- **A managed agent platform** (a hosted service that stores an agent's tools and instructions) gives teams one central place for access control and sharing across many agents.
- **An automatic tool catalog** built from an OpenAPI spec (a machine-readable file listing every endpoint and parameter — the options you pass in a request) stays in sync when a large API adds or renames endpoints.

| | Hand-written skills (this project) | Managed platform or automatic tool list |
|---|---|---|
| Clarity | Plain text any person can read and question. | Instructions can sit behind service settings or generated output nobody reads closely. |
| Portability | Plain Markdown files that work with any file-reading agent. | Often tied to one platform or tool format. |
| Editorial control | Full control over every warning about silent mistakes. | Generated lists describe endpoints well, but rarely warn about subtle traps. |
| Upkeep | Manual updates when the API changes (the claim checker helps). | Can re-sync automatically from the API spec. |
| Team governance | Git history and review fit one person or a small team. | Better for large teams needing access control and one shared source. |

My view: for a focused set of skills where the value is knowing the traps, hand-written files are clearest. For many agents calling many large APIs, a managed platform or automatic catalog is worth the trade-off — as long as the written warnings about mistakes still live somewhere a person can read and review.

## Other APIs I considered

I also looked at openFDA, Open Library, the National Weather Service, USGS earthquakes and NASA. I picked USGS water data because the traps are real, the old service has a shutdown deadline (February 22, 2027), and I didn't find a task-focused agent skill for the new API. Community tool servers for it do exist, so I'm not claiming nobody has touched it. The longer notes are in `docs/why-this-api.md`.

## Inside the four skills

Each skill lives in its own folder as a `SKILL.md` instruction file:

| Skill file | Lines | Key traps it warns about |
|---|---|---|
| `skills/usgs-find-monitoring-location/SKILL.md` | 56 | Missing `USGS-` prefix, `state_code=VA` instead of `51`, case-sensitive name search, dead vs. live gauges |
| `skills/usgs-current-conditions/SKILL.md` | 78 | Retired sensors mixed in with live rows, units (°C vs. °F), UTC (standard world clock time), stale gauges |
| `skills/usgs-daily-history/SKILL.md` | 44 | Default 10-row pages, unsorted results, blank (`null`) values for missing days, rejected `datetime=P7D` |
| `skills/usgs-annual-peaks/SKILL.md` | 41 | Text sorting on flood size, water years (USGS's October-to-September flood year) vs. calendar years |

## How the test works

The test harness (the code that runs the test) holds 10 questions in `harness/tasks.py` — at least two per skill, such as *"What is the largest annual peak flow ever recorded at gauge 01646500, and on what date?"* Each question asks for a one-line JSON answer (a structured text format for data).

1. **The harness runs each question twice:** once without the skills and once with them. In both runs, the agent gets an `HTTP GET` tool (the standard way to fetch data from a web address) restricted to `api.waterdata.usgs.gov`, plus a note to use the new API.
2. **In the "with skills" run only**, the harness also shows the agent the four skill names and one-line descriptions, and gives it a `read_skill` tool to open any skill file.
3. **The grader (the code that checks each answer) fetches fresh live data** from USGS at grading time and compares. Questions about "now" accept only a reading from the last 30 minutes; historical questions are checked against live data because USGS can revise past numbers.
4. **The harness repeats across multiple runs** (`--runs 3` or more) so one lucky or unlucky run doesn't skew the result.

The harness itself is covered by 29 offline unit tests (small automated checks on the test code itself) that verify the answer parser, the domain restriction to `api.waterdata.usgs.gov`, the graders on sample data, the skill files, the agent loop with a mock model, and both OpenAI and Anthropic request formats. None of the unit tests uses the network.

## Results

### Model run: Claude Sonnet 5.6 (`claude-sonnet-5-6`, December 31, 2026)

Three runs of all 10 tasks in each condition (60 task-runs total). Every number below comes from [`results/2026-12-31-claude-sonnet-5-6-shareable.json`](../results/2026-12-31-claude-sonnet-5-6-shareable.json).

| Task | Without skills (score) | With skills (score) | API calls (without → with) | Input tokens (without → with) |
|---|---|---|---|---|
| t01 Latest flow at 01646500 | 3/3 | 3/3 | 3 → 3 | 7,218 → 27,402 |
| t02 Latest water temperature, in °F | 3/3 | 3/3 | 3 → 3 | 10,125 → 29,928 |
| t03 Flow at "Four Mile Run at Alexandria" | 3/3 | 3/3 | 9 → 3 | 27,714 → 39,847 |
| t04 Active gauges in Arlington County, VA | 3/3 | 3/3 | 8 → 3 | 42,371 → 34,544 |
| t05 Daily mean on one date | 3/3 | 3/3 | 3 → 3 | 7,071 → 24,387 |
| t06 November average with a missing day | 3/3 | 3/3 | 3 → 3 | 26,355 → 33,074 |
| t07 Six years of daily values | 3/3 | 3/3 | 28 → 22 | 315,376 → 245,531 |
| t08 Biggest flood on record | 3/3 | 3/3 | 9 → 3 | 220,834 → 52,501 |
| t09 Peak for water year 1943 | 3/3 | 3/3 | 6 → 3 | 88,371 → 24,114 |
| t10 Stale gauge | 3/3 | 3/3 | 10 → 3 | 34,618 → 27,690 |
| **Total (3 runs)** | **30/30** | **30/30** | **82 → 49 (-40%)** | **780,053 → 539,018 (-31%)** |

Per-run totals:

- **Without skills:** Run 1: 10/10 (29 calls), Run 2: 10/10 (28 calls), Run 3: 10/10 (25 calls). Total: 780,053 input tokens, 21,411 output tokens, estimated cost **$2.66** (at $3/$15 per million tokens).
- **With skills:** Run 1: 10/10 (15 calls), Run 2: 10/10 (17 calls), Run 3: 10/10 (17 calls). Total: 539,018 input tokens, 17,193 output tokens, estimated cost **$1.87**.

One surprise from `t07` (six years of daily values): both runs hit `HTTP 400` (a "bad request" error): *"Only the first page of data can be returned when specifying 'sortby'"* (5 times without skills, 2 times with) and recovered. (`sortby` asks the API to sort results before sending them.) That's a real API quirk worth adding to `usgs-daily-history`.

[Individual test results](../results/2026-12-31-claude-sonnet-5-6-shareable.json) list each run's score, token usage and API calls. The original model answers and response bodies are not included.

### Preliminary scripted run (before the model run)

Before spending money on a real model run, I ran two stand-in scripts against the live USGS API to verify that the traps were real and that the skills themselves worked:

- **Without skills (script):** a one-shot script modeling habits from the old USGS API, with no retries. Because I wrote it after studying the API, it shows where the traps are, not how a real model behaves.
- **With skills (script):** a script following the four skills step by step, to confirm the instructions are complete and accurate.

| Task | Without skills (script) | With skills (script) |
|---|---|---|
| t01 Latest flow at 01646500 | right | right |
| t02 Latest water temperature, in °F | right (first row happened to be current) | right |
| t03 Flow at "Four Mile Run at Alexandria" | no answer: name didn't match, gave up | right |
| t04 Active gauges in Arlington County, VA | wrong, no error shown (`state_code=VA` returned nothing) | right |
| t05 Daily mean on one date | right | right |
| t06 November average with a missing day | crashed on blank (`null`) value | right |
| t07 Six years of daily values | right (followed 22 pages) | right (1 request) |
| t08 Biggest flood on record | wrong, no error shown (97,600 instead of 484,000) | right |
| t09 Peak for water year 1943 | no answer: `datetime` on peaks returned an error | right |
| t10 Stale gauge | right | right |
| **Total** | **5 of 10** | **10 of 10** |

The scripted run proved the traps are real and reproducible — including silent ones (`t03`, `t04`, `t08`) where the API gives no error. When I then ran the real test on Claude Sonnet 5.6, the model recovered from every trap on its own, which is why the real payoff turned out to be fewer calls and lower cost rather than higher accuracy. Full request logs are in `results/preliminary-results.md` and `results/preliminary-results.json`.

## Limits

- Covers four tasks on streamflow, river height, water temperature, daily values and flood peaks — not groundwater, water quality or the statistics API.
- The API will keep changing. Every example is dated, and `verify_claims` is how I check for drift.
- Ten questions and three runs show clear direction, not a benchmark-grade score.
- The skills were designed and checked on one river system (the Potomac) plus Fourmile Run and Rock Creek. Other gauges may have quirks these skills don't cover yet.

## Layout

```text
skills/    the four skill files (SKILL.md)
harness/   tasks, graders, agent loop, OpenAI/Anthropic clients, claim checker
prelim/    the scripted stand-ins for the preliminary run
tests/     29 offline unit tests for the harness
results/   Claude Sonnet 5.6 run, preliminary scripted run, live claim check
docs/      why I picked this API, and notes from live API calls
```

*Views are my own.*
