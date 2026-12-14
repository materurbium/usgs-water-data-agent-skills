# PRELIMINARY RESULTS: NOT A MODEL RUN

Run at: 2026-12-14 01:28 UTC. No AI model was called and no API key was used.

## What this is

Two scripts (prelim/solvers.py) made real calls to the live USGS Water Data API. The real graders (harness/tasks.py) scored the answers, using fresh reference calls.

- **Without skills (scripted)**: my guess at a first attempt by an agent that has read only the USGS Getting Started page and carries habits from the old waterservices API. One pass, no retries, no second guess after an empty result. **I wrote it after studying the API, so it is biased toward the traps I know about.**
- **With skills (scripted)**: follows the four SKILL.md files literally. **I wrote the skills and this script, so a pass means the instructions are correct and complete for these tasks. It does not show a model would follow them.**

## What this does not show

How a real model performs. A real model can read an error and retry, can already know some of these things, and can make mistakes the scripts do not. Treat the "without" column as "where the traps are", not as a score.

## Results

| Task | Trap | Without skills (scripted) | With skills (scripted) |
|---|---|---|---|
| t01 | needs the USGS- prefix on the ID; features unsorted | PASS (1 request) | PASS (1 request) |
| t02 | unit is degC; old retired sensors return old rows too | PASS (1 request) | PASS (1 request) |
| t03 | several stations share the name; name search is case-sensitive; must pick the active one | FAIL: no answer: empty result, gave up (1 request) | PASS (13 requests) |
| t04 | state/county codes; many dead stations; paging | FAIL: wrong answer, no error shown (silent) (1 request) | PASS (1 request) |
| t05 | daily statistic and date format | PASS (1 request) | PASS (1 request) |
| t06 | missing days are null (not -999999); values are strings | FAIL: crashed (TypeError: float() argument must be a string or a real number, not 'NoneType') (1 request) | PASS (1 request) |
| t07 | default page size is 10; results unsorted | PASS (22 requests) | PASS (1 request) |
| t08 | sortby on a text field gives the wrong maximum; default page size | FAIL: wrong answer, no error shown (silent) (1 request) | PASS (1 request) |
| t09 | water year is not calendar year | FAIL: no answer: HTTP error 400 (1 request) | PASS (1 request) |
| t10 | a gauge can be stale; do not call an old value current | PASS (1 request) | PASS (1 request) |
| **Total** | | **5/10** | **10/10** |

## Reading the failures

- **Silent** (the API gave no sign of a problem): t04 (state_code=VA returned HTTP 200 with zero rows, so the script reported an empty list) and t08 (sortby=-value sorted text and returned 97,600 instead of 484,000). t03 is also an empty 200 result, after which the script gave up.
- **Loud** (an error a model could read and recover from): t06 (the null value crashed the script's number parsing) and t09 (HTTP 400, "datetime query not supported"). A real model might fix these on a second try, so I would not expect skills to help as much here.
- **The script passed**: t01, t02, t05, t07, t10. t02 passed only because the API happened to return the current row first. The API does not guarantee that order. t07 passed because the script followed the next link 22 times. That works but is slow, and a real agent with a step limit may not finish.
- The with-skills script for t03 hard-codes one human decision (picking the station whose name contains ALEXANDRIA out of the active ones). A model would have to make that choice itself.

## Details

Every request and the grader's comparison for every task is in results/preliminary-results.json.

| Task | Without skills: answer given | Grader detail |
|---|---|---|
| t01 | {"value_cfs": 7740.0, "time_utc": "2026-12-14T00:50:00+00:00"} | matches reading at 2026-12-14T00:50:00Z |
| t02 | {"temp_f": 45.3, "time_utc": "2026-12-14T00:50:00+00:00"} | matches reading at 2026-12-14T00:50:00Z |
| t03 | none | no parseable ANSWER line |
| t04 | {"station_ids": []} | expected ['01652500'], got [] |
| t05 | {"value_cfs": 1670.0} | expected 1670.0, got 1670.0 |
| t06 | none | no parseable ANSWER line |
| t07 | {"days_with_value": 2192, "max_cfs": 136000.0, "max_date": "2025-05-15"} | expected 2192 days, max 136000.0 on 2025-05-15; got 2192.0, 136000.0, 2025-05-15 |
| t08 | {"peak_cfs": 97600.0, "date": "2021-03-03"} | expected 484000.0 on 1936-03-19; got 97600.0 on 2021-03-03 |
| t09 | none | no parseable ANSWER line |
| t10 | {"value_cfs": 81.7, "reading_time_utc": "2026-03-19T14:15:00+00:00", "is_current": false} | expected 81.7 at 2026-03-19T14:15:00Z, is_current=False; got 81.7, 2026-03-19T14:15:00+00:00, False |
