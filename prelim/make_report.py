"""Rebuild results/preliminary-results.md from results/preliminary-results.json.  Run: python -m prelim.make_report"""

import json
from harness.tasks import TASKS
d=json.load(open("results/preliminary-results.json"))
by={}
for r in d["records"]:
    by.setdefault(r["task"],{})[("with" if r["arm"].startswith("with skills") else "without")]=r
L=[]
L.append("# PRELIMINARY RESULTS: NOT A MODEL RUN\n")
L.append("Run at: %s UTC. No AI model was called and no API key was used.\n" % d["run_at_utc"][:16].replace("T"," "))
L.append("""## What this is

Two scripts (prelim/solvers.py) made real calls to the live USGS Water Data API. The real graders (harness/tasks.py) scored the answers, using fresh reference calls.

- **Without skills (scripted)**: my guess at a first attempt by an agent that has read only the USGS Getting Started page and carries habits from the old waterservices API. One pass, no retries, no second guess after an empty result. **I wrote it after studying the API, so it is biased toward the traps I know about.**
- **With skills (scripted)**: follows the four SKILL.md files literally. **I wrote the skills and this script, so a pass means the instructions are correct and complete for these tasks. It does not show a model would follow them.**

## What this does not show

How a real model performs. A real model can read an error and retry, can already know some of these things, and can make mistakes the scripts do not. Treat the "without" column as "where the traps are", not as a score.

## Results
""")
L.append("| Task | Trap | Without skills (scripted) | With skills (scripted) |")
L.append("|---|---|---|---|")
def cell(r):
    n=len(r["requests"])
    return "%s (%d request%s)" % ("PASS" if r["passed"] else "FAIL: "+r["outcome"], n, "" if n==1 else "s")
for t in TASKS:
    L.append("| %s | %s | %s | %s |" % (t.id, t.trap, cell(by[t.id]["without"]), cell(by[t.id]["with"])))
na=sum(1 for t in TASKS if by[t.id]["without"]["passed"]); nb=sum(1 for t in TASKS if by[t.id]["with"]["passed"])
L.append("| **Total** | | **%d/10** | **%d/10** |\n" % (na,nb))
L.append("""## Reading the failures

- **Silent** (the API gave no sign of a problem): t04 (state_code=VA returned HTTP 200 with zero rows, so the script reported an empty list) and t08 (sortby=-value sorted text and returned 97,600 instead of 484,000). t03 is also an empty 200 result, after which the script gave up.
- **Loud** (an error a model could read and recover from): t06 (the null value crashed the script's number parsing) and t09 (HTTP 400, "datetime query not supported"). A real model might fix these on a second try, so I would not expect skills to help as much here.
- **The script passed**: t01, t02, t05, t07, t10. t02 passed only because the API happened to return the current row first. The API does not guarantee that order. t07 passed because the script followed the next link 22 times. That works but is slow, and a real agent with a step limit may not finish.
- The with-skills script for t03 hard-codes one human decision (picking the station whose name contains ALEXANDRIA out of the active ones). A model would have to make that choice itself.

## Details

Every request and the grader's comparison for every task is in results/preliminary-results.json.

| Task | Without skills: answer given | Grader detail |
|---|---|---|""")
for t in TASKS:
    a=by[t.id]["without"]
    L.append("| %s | %s | %s |" % (t.id, json.dumps(a["answer"]) if a["answer"] is not None else "none", a["grade_detail"].replace("|","/")))
open("results/preliminary-results.md","w").write("\n".join(L)+"\n")
print(na, nb)
