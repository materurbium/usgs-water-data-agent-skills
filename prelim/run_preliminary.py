"""PRELIMINARY run. This is NOT a model run. See results/preliminary-results.md.

Runs the scripted naive and skilled solvers against the live API and grades both with the real graders.
No API key and no model are used. Run:  python -m prelim.run_preliminary
"""
import json
import os
import traceback
from datetime import datetime, timezone

from harness.run import markdown_table, summarize
from harness.tasks import TASKS, grade_answer
from prelim.solvers import Client, naive, skilled

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def classify(client_log, answer, passed, err):
    if passed:
        return "correct"
    if err:
        return "crashed (%s)" % err.splitlines()[-1][:90]
    if answer is None:
        errs = [r for r in client_log if r["status"] != 200]
        return "no answer: HTTP error %s" % errs[-1]["status"] if errs else "no answer: empty result, gave up"
    return "wrong answer, no error shown (silent)"


def main():
    now = datetime.now(timezone.utc)
    records = []
    for arm, fn in (("without skills (scripted)", naive), ("with skills (scripted)", skilled)):
        for t in TASKS:
            c, err, ans = Client(), None, None
            try:
                ans = fn(t.id, c, now)
            except Exception:
                err = traceback.format_exc()
            passed, detail = grade_answer(t, ans, {"now": now})
            records.append({"task": t.id, "arm": arm, "passed": passed, "answer": ans, "grade_detail": detail,
                            "outcome": classify(c.log, ans, passed, err), "requests": c.log})
            print("%-26s %s %-5s %s" % (arm, t.id, "PASS" if passed else "FAIL", records[-1]["outcome"]))
    summary = summarize(records)
    out_dir = os.path.join(ROOT, "results")
    os.makedirs(out_dir, exist_ok=True)
    with open(os.path.join(out_dir, "preliminary-results.json"), "w") as fh:
        json.dump({"label": "preliminary, not a model run", "run_at_utc": now.isoformat(), "summary": summary, "records": records}, fh, indent=2)
    print("\n" + markdown_table(summary, [t.id for t in TASKS]))


if __name__ == "__main__":
    main()
