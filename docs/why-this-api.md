# Why I picked the USGS Water Data API

I wanted a free public API that needs no paid account, has real traps an AI agent will fall into, and does not already have lots of agent guides written for it. I did not want GitHub, Stripe or anything else that has an official agent tool.

## What I looked at (December 13, 2026)

| Candidate | Key needed? | What I found |
|---|---|---|
| openFDA | Optional | A published agent skill for it exists (Google DeepMind's science-skills repo) plus several community MCP servers. Skip. |
| Open Library | No | A community MCP server with a built-in skill exists. Skip. |
| NWS weather (api.weather.gov) | No | Several community MCP servers showed up in my search. Skip. |
| USGS earthquakes (FDSN) | No | Several community MCP servers. I did not test it for traps. Skip. |
| NASA APIs | Yes (a free key) | Needs a key for real use. I went from memory here and did not re-check it. Skip. |
| **USGS Water Data (new OGC API)** | **No** for light use | Real traps, a shutdown deadline for the old version, and little agent guidance for the new one. **Chosen.** |

## Why this one

1. **The old API is going away.** USGS says waterservices.usgs.gov will be shut down on February 22, 2027, and it is already being slowed on purpose (a 2 second delay per request since November 16, 2026, growing to 60 seconds in February). The replacement is a new API at api.waterdata.usgs.gov with different names, different parameters and different return values. Most of what an AI model has seen in training is about the old one. An agent that has not been told will often write old-style calls.
2. **The traps are real and I confirmed each one with live calls.** For example: a station number without the USGS- prefix returns "200 OK" with no rows, not an error; state_code=VA silently returns nothing because it wants the number 51; results come back in no particular order; sortby on a value field sorts text, so the biggest flood on record comes out as 97,600 instead of 484,000; the documented datetime=P7D is rejected today; missing days are null instead of -999999. The full list is in the four skills and in docs/api-notes.md.
3. **No account.** It works with no key for light use. A free key is available if you want more speed.
4. **It is useful.** River height and flow are things people actually ask about.

## What already exists, so I do not overclaim

- At least two community MCP servers already cover the new API (they showed up when I searched for them), and the USGS docs site publishes an llms.txt and Markdown copies of its pages. That is good general documentation.
- I did not find a task-focused agent skill for the **new** API. I did find skills for the old one (for example for the instantaneous values service). I searched the web on December 13, 2026, and I can't search everywhere, so I wrote "I did not find one", not "none exists".
- USGS also publishes a Python package, dataretrieval, with a waterdata module. A person writing Python should probably use that. These skills are for an agent that is calling the web API directly.

## What the skills do that those things do not

They are short instructions about the specific mistakes, with the exact symptom (what the API does, such as a 200 with zero rows) and the fix, plus a worked example. That is the part a general documentation page or a tool list does not give a model.

## Things I checked in the official docs while choosing

- USGS asks automated tools not to crawl the items endpoints (robots.txt), and says to query them deliberately with filters. The test harness makes small, targeted queries. If you run it a lot, get a free key.
- If you make more than a few queries per hour, the docs say you need a key and may get HTTP 429. I made a lot of calls without a key and did not hit a limit, but I would not count on that.
