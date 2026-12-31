# USGS water data skills for AI agents

*Unofficial personal project. Not made or endorsed by USGS or my employer. USGS data is subject to USGS's own terms.*

## In short

**What this is:** Four short instruction files, called skills, that teach an AI agent how to use the U.S. Geological Survey (USGS) water data API, plus a test that checks whether they help. (An AI agent is a program that uses an AI model and can call websites for data. An API is how a program asks a website for data.)

**Why:** AI agents are being handed real data services to use, and those services change. USGS is replacing its old water data service with a new one in February 2027. I wanted to know whether an agent would trip over the new one, and whether short instructions would help.

**What I found:** I tested Claude Sonnet 5.6 on the same 10 questions, 3 times each, with and without the skills. It got every answer right both ways. It didn't need the skills to be accurate. Without them, though, it had to poke around the API to figure things out. With the skills it made **40% fewer API calls** and cost **about 30% less**.

**The lesson:** Test instructions for AI agents the way you test code. I expected the skills to fix wrong answers. The test showed they saved calls and cost instead. You only learn that by measuring.

## The problem

When a data service changes, an AI model may still "remember" the old way to use it. USGS tracks rivers with gauges, which are measuring stations that record a river's height and how much water is flowing. Each gauge has an ID number. The new USGS API has real traps, all confirmed with live calls made for this project:

- Ask for gauge `01646500` (on the Potomac River at Little Falls) without `USGS-` in front, and the API replies with "200 OK" (the standard web code for success) but sends back zero rows of data.
- Ask for Virginia as `VA` instead of its number, `51`, and you get nothing back.
- Ask the API to sort flood peaks by size, and 97,600 comes before 484,000, because the numbers are stored as text.

A quiet empty reply is worse than an error, because nothing tells the agent to look again. Going in, I expected an agent without help to give some wrong answers.

## Why USGS

USGS is the example, not the point. I'm not saying USGS has a big problem. It's a real, current case of something that happens to many services: the service changes, and what an AI model learned before no longer fits. It's also free, needs no account for light use, and holds data people care about, like river height, flow and flood records.

## The fix

Four short skill files, one for each kind of question. Each lists what goes wrong for that kind of question and how to avoid it:

- **Find a gauge**: get the right gauge ID from a name, county or map area, and tell live gauges from dead ones.
- **Current conditions**: the latest flow, river height or water temperature, with the right units.
- **Daily history**: daily values over a date range, including missing days and long results split into pages.
- **Flood peaks**: yearly flood peaks and the biggest flood on record.

The test gives the agent 10 real questions, runs each one without the skills and with the skills, and checks every answer against fresh data from the live USGS API.

## What the test showed

![Same right answers, 40% less work: test results](docs/img/test-results.svg)

*Both runs got every answer right. With the skills, Claude made 40% fewer API calls and cost about 30% less.*

Without the skills, Claude already knew the `USGS-` prefix and checked its own results, so the quiet failures I expected didn't happen. With the skills, the payoff came on the harder, multi-step questions — on the hardest one (biggest flood on record), calls dropped from 9 to 3 across the three runs. On the four simplest questions (where Claude already got the answer in one call), reading a skill added a little cost without saving any calls. Full numbers are in the [details page](docs/details.md#results).

## Takeaways for writing docs for AI agents

1. **Test, don't assume.** I guessed the problem was accuracy. It was efficiency. Only the test showed that.
2. **Write down the traps, not just what you can call.** Naming what goes wrong is what lets an agent skip the trial and error.
3. **Focus skills on hard questions.** Skills paid off on multi-step questions and weren't needed for simple single-call ones.
4. **Recheck when the service changes.** A script reruns the live checks behind all 24 claims in the skills and names the skill to fix if one breaks.

## Recap

I used a real, changing data service to test whether short instructions help an AI agent. On Claude Sonnet 5.6, the agent was accurate either way, but the instructions cut its API calls by 40% and its cost by about 30%. The bigger lesson is to measure what docs for AI agents actually do, instead of guessing.

*Built with help from an AI assistant, which did much of the typing, the live API calls and the test code.*

## Run it yourself

Everything uses only the Python standard library (tested on Python 3.13):

```bash
# 1. Offline unit tests (no network, no API key)
python -m unittest discover -s tests -t . -v

# 2. Re-check all 24 claims in the skills against the live USGS API (no key, about 40 requests)
python -m harness.verify_claims

# 3. List the ten test questions
python -m harness.run --dry-run

# 4. Run the preliminary stand-in scripts (no key, no AI model)
python -m prelim.run_preliminary

# 5. Run a real AI model (costs API credits)
export OPENAI_API_KEY=...        # or ANTHROPIC_API_KEY=...
python -m harness.run --provider openai --model <a model name> --runs 3
python -m harness.run --provider anthropic --model <a model name> --tasks t04,t08 --runs 1
```

Pass any model name your account offers. The full 3-run test on Claude Sonnet 5.6 (60 task-runs) cost an estimated **$4.54** total ($2.66 without skills, $1.87 with skills). Start with `--tasks` and `--runs 1` to keep cost low. Results save to `results/` as JSON and Markdown.

Optional: set `USGS_API_KEY` (a free key from `api.data.gov`) if you run the test often. The harness sends it in the `X-Api-Key` header and waits and retries if USGS replies with `HTTP 429` ("too many requests" — a temporary slowdown).

## More detail

- [Details](docs/details.md): why I built it this way and the trade-offs, what's inside each skill, how the test works, the full results by question, and limits.
- [Why this API](docs/why-this-api.md) and [API notes](docs/api-notes.md): the research behind the skills.
- [The skills](skills/) and [raw test results](results/).
