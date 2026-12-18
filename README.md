# USGS water data skills for AI agents

**This is an unofficial personal project. It is not made, endorsed or supported by the U.S. Geological Survey (USGS) or any other organization. USGS data is subject to USGS's own terms. Provisional data can be revised.**

I wrote four short skills that teach an AI agent how to use the USGS Water Data API without making the mistakes it tends to make, and a small test that checks whether the skills help. The skills are in the common SKILL.md format (a name, a description, and plain instructions).

I built this to show how I work: write instructions an agent can follow, then prove with a test that they help. I used an AI assistant to do a lot of the typing, the live API calls and the test code. I reviewed it and I can explain each choice.

## Why I built this this way (thought process & trade-offs)

### Why small skill files instead of one giant system prompt

The usual first idea for teaching an agent an API is to paste all the instructions into one long system prompt, the standing instructions the model reads before every question. That works for a small job, but it has problems once the API has several kinds of questions:

- **Everything is loaded every time.** A question about today's river height would carry the rules for flood peaks, daily history and finding stations too. That costs room and makes it easier for the one rule that matters to get lost among the rest.
- **It is hard to review.** One long block of mixed instructions is hard to read, hard to fix, and hard to see what changed.
- **Nothing says when a rule applies.** In a wall of text, the agent has to guess which part is relevant to the question in front of it.

So I split the knowledge into four short Markdown files, one job each. Each one starts with a name and a one-line description that says what it covers and when to use it. In the test, the agent sees only those names and descriptions at first, and opens a full skill with `read_skill` when it needs it. That way it reads the instructions for the job at hand, in plain words a person can read too, and each skill points to the one to use for the step before it.

### Why I wrote and structured the skills by hand

I decided the content and structure of every skill, drawing on the official USGS docs and from live calls I made on December 13, 2026. I could have pointed an agent at the API's machine-readable description or its docs and let it work things out. I chose to write them by hand for three reasons:

- **The mistakes are the point.** A list of endpoints tells an agent what it *can* call. It does not tell it what quietly goes wrong, like a station number without the `USGS-` prefix returning "200 OK" with no rows. Those lessons come from trying calls and watching what happens, and someone has to write them down.
- **Every line is readable and can be checked.** Each skill is a plain text file, so I can read exactly what the agent is told, when it is told to use it, and what it is told not to do. Because they are text files, Git shows every change, who made it and why, and an old version can be brought back.
- **I can find out when they go stale.** `python -m harness.verify_claims` reruns the live checks behind every claim in the skills. If the API changes, the check fails and names the skill to fix.

This follows how I like to work: build it by hand first so I understand it, then decide whether a service or tool should take it over.

### When a managed platform or an automatic tool list is convenient, and the trade-offs

There are good reasons to use something more managed, and I would not argue against it in every case:

- **A managed agent platform** (a hosted service that stores an agent's tools and instructions for you) gives one central place to keep them, controls who can see or change them, and makes it easy to share them across many agents and teams.
- **An automatic tool catalog** built from an API's machine-readable description (often called an OpenAPI spec, a file that lists every endpoint and parameter) stays in step when the API adds or renames things, without anyone editing files by hand. For a large API with hundreds of endpoints, writing that by hand would not be realistic.

The trade-off is between control and upkeep:

| | Hand-written skills (this project) | Managed platform or automatic tool list |
|---|---|---|
| Clarity | Every instruction is plain text a person can read and question. | Convenient, but the instructions may sit behind a service's settings or be generated in a form nobody reads closely. |
| Portability | Plain Markdown files that work with any agent that can read a file. | Often tied to that platform or tool format. |
| Editorial control | I choose every word, including the warnings about silent mistakes. | Generated lists describe endpoints well, but usually do not explain the mistakes an agent makes. |
| Upkeep | I have to notice and fix changes myself (the live claim check helps). | Can re-sync from the API description automatically. |
| Team governance | Git history and review are enough for one person or a small group. | Better for large teams that need access control and one shared source. |

My view: for a small, focused set of skills where the value is knowing the traps, hand-written files give the clearest result. If a team needed to run many agents against many large APIs, with shared access and frequent changes, a managed platform or an automatic catalog would be worth it, and I would still want the written warnings about mistakes kept somewhere a person can read and review.

## Status

- The skills and the test harness are done and the harness has unit tests that pass.
- **I have not run the test on a real AI model yet.** The results below are from a scripted stand-in and are labeled preliminary. Please do not read them as a model score.

## Why this API

The USGS is shutting down its old water data service (waterservices.usgs.gov) on February 22, 2027, and replacing it with a new API (api.waterdata.usgs.gov) that works differently. An agent that learned the old one will write calls that quietly return nothing or the wrong thing against the new one. It needs no account and no key for light use, and the data is useful: river flow, river height, water temperature and flood records.

I looked at a few others (openFDA, Open Library, the weather service, earthquakes, NASA) and picked this one because the traps are real and I could not find a task-focused agent skill for the new API. There are community tool servers for it, so I am not claiming nobody has touched it. The longer story is in docs/why-this-api.md.

## The four skills

| Skill | What it covers |
|---|---|
| skills/usgs-find-monitoring-location | Find the right station ID from a name, county or map box, and tell live gauges from dead ones. |
| skills/usgs-current-conditions | Latest flow, river height or water temperature, with units, UTC times and stale-gauge checks. |
| skills/usgs-daily-history | Daily mean, min and max over a date range: paging, sorting, missing days. |
| skills/usgs-annual-peaks | Yearly flood peaks and the biggest on record, including water years. |

## How I designed them

- **One job each.** Each skill answers one kind of question and says which skill to read for the step before it.
- **Only things I confirmed.** Every fact came from the official USGS docs or from a live call I made on December 13, 2026. When the docs and the live API disagreed, the skill follows the live API and says so. The clearest case: the docs say datetime=P7D works, and the live API rejects it with an error.
- **Lead with the mistakes.** Each skill has a short list of gotchas. Each one names what the API does, because that is how an agent notices it made the mistake. Silent failures matter most. An unprefixed station number returns "200 OK" with no rows, so nothing tells the agent it did something wrong.
- **Re-checkable.** python -m harness.verify_claims reruns the live checks behind every claim (24 of them). If USGS changes the API, a line fails and tells me which skill to fix.
- **Short.** Each skill is well under 120 lines. A worked example with real values closes each one.

## How the test works

There are ten questions in harness/tasks.py, at least two for each skill, such as "What is the largest annual peak flow ever recorded at gauge 01646500, and on what date?" Each question ends with a one-line JSON answer.

- **Same question, two runs.** An agent gets an HTTP GET tool restricted to api.waterdata.usgs.gov. In the "with skills" run it also sees the skill names and descriptions, and can open one with a read_skill tool. In the "without skills" run it does not. Everything else is the same, including a note to use the new API, since the point is how well it uses it.
- **Graded against live data.** The grader makes its own correct calls at grading time and compares. Questions about "now" accept only a reading from the last 30 minutes. Questions about the past are checked against the same API, because USGS can revise numbers.
- **What I can and cannot learn.** One run per task is noisy. Use --runs 3 or more. The harness reports how many tasks passed in each arm.
- **Tests for the harness.** The unit tests check the answer parser, the URL allow-list (only api.waterdata.usgs.gov), the graders on made-up data, the skill files, the agent loop with a pretend model, and both providers' request formats. None of them uses the network.

## Results (preliminary, not a model run)

I have no API key available for this, so the table below is **not** from an AI model. I wrote two scripts and ran them against the real API:

- **Without skills** is a script of my best guess at what an agent does on a first try when it has read only USGS's Getting Started page and carries habits from the old API. It tries once and does not retry. I wrote it after studying the API, so it reflects my guess, not a measurement. A real model may do better because it can read an error and try again. It may also do worse.
- **With skills** is a script that follows the four skills step by step. It checks that the instructions are correct, since I wrote both. It does not test whether a model will follow them.

| Task | Without skills (script) | With skills (script) |
|---|---|---|
| t01 Latest flow at 01646500 | right | right |
| t02 Latest water temperature, in °F | right (the first row happened to be the current one) | right |
| t03 Flow at "Four Mile Run at Alexandria" | no answer: name did not match, it gave up | right |
| t04 Active gauges in Arlington County, VA | wrong, no error shown (state_code=VA returns nothing) | right |
| t05 Daily mean on one date | right | right |
| t06 November average with a missing day | crashed on the null value | right |
| t07 Six years of daily values | right (it followed next links, 22 requests) | right (1 request) |
| t08 Biggest flood on record | wrong, no error shown (97,600 instead of 484,000) | right |
| t09 Peak for water year 1943 | no answer: datetime on peaks returned an error | right |
| t10 Stale gauge | right | right |
| **Total** | **5 of 10** | **10 of 10** |

What this does show: the traps in the skills are real and reproducible, and in three cases silent (t03, t04, t08), meaning the API gives no sign anything went wrong. What it does not show: how much a real model would improve. I expect the gap to be smaller than 5 of 10, because capable models retry after errors and sometimes check their own work. The silent cases (t04 and t08) are where I would expect the skills to matter most. The only way to know is to run the real test.

Details, including every request each script made: results/preliminary-results.md and results/preliminary-results.json.

## How to run it

Everything uses only the Python standard library. I ran it on Python 3.13.

    # 1. Unit tests (no network, no key)
    python -m unittest discover -s tests -t . -v

    # 2. Re-check every claim in the skills against the live API (no key, about 40 requests)
    python -m harness.verify_claims

    # 3. List the ten tasks
    python -m harness.run --dry-run

    # 4. The preliminary scripted run (no key, no model)
    python -m prelim.run_preliminary

    # 5. A real model run (this costs money)
    export OPENAI_API_KEY=...        # or ANTHROPIC_API_KEY=...
    python -m harness.run --provider openai --model <a model name> --runs 3
    python -m harness.run --provider anthropic --model <a model name> --tasks t04,t08 --runs 1

The model name is whatever your account offers. I did not hard-code one. I have not measured the cost. Start with --tasks and --runs 1. Results are saved in results/ as JSON and Markdown.

Optional: set USGS_API_KEY (a free key from api.data.gov) if you run it a lot. The harness sends it as the X-Api-Key header. The harness waits and retries when USGS answers 429.

## Limits

- It covers four tasks on streamflow, river height, water temperature, daily values and peaks. It does not cover groundwater, water quality or the statistics API.
- The API will change. Every example is dated, and verify_claims is how I would find out.
- Ten tasks and a few runs will not give a precise score.
- The skills were written by me and checked on one river system (the Potomac) plus Fourmile Run and Rock Creek. A skill that works on these may still miss something at another station.

## Layout

    skills/         the four skills
    harness/        the test: tasks and graders, the agent loop, OpenAI and Anthropic clients, claim checker
    prelim/         the scripted stand-ins for the preliminary run
    tests/          unit tests for the harness
    results/        preliminary results and the last live claim check
    docs/           why this API, and what I saw in the live API
