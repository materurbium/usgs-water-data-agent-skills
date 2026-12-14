"""Command line: run the tasks with and without the skills and score both.

Examples
  python -m harness.run --dry-run                       # no key needed: print tasks and live expected answers
  python -m harness.run --provider openai --model <model-name> --runs 3
  python -m harness.run --provider anthropic --model <model-name> --arms with,without --tasks t01,t08

This calls a paid API. Set OPENAI_API_KEY or ANTHROPIC_API_KEY in your environment first.
"""
import argparse
import json
import os
import time
from datetime import datetime, timezone

from .agent import build, run_agent
from .llm import make_adapter
from .skills import load_skills
from .tasks import TASKS, TASKS_BY_ID, grade_answer

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def summarize(records) -> dict:
    """records: list of {task, arm, passed}. Returns {arm: {passed, total, by_task}}."""
    out = {}
    for r in records:
        arm = out.setdefault(r["arm"], {"passed": 0, "total": 0, "by_task": {}})
        arm["total"] += 1
        arm["passed"] += 1 if r["passed"] else 0
        t = arm["by_task"].setdefault(r["task"], [0, 0])
        t[0] += 1 if r["passed"] else 0
        t[1] += 1
    return out


def markdown_table(summary, task_ids) -> str:
    arms = sorted(summary)
    lines = ["| Task | " + " | ".join(arms) + " |", "|---|" + "---|" * len(arms)]
    for tid in task_ids:
        cells = []
        for a in arms:
            p, n = summary[a]["by_task"].get(tid, [0, 0])
            cells.append("%d/%d" % (p, n) if n else "-")
        lines.append("| %s | %s |" % (tid, " | ".join(cells)))
    lines.append("| **Total** | " + " | ".join("%d/%d" % (summary[a]["passed"], summary[a]["total"]) for a in arms) + " |")
    return "\n".join(lines)


def dry_run(task_ids):
    print("Tasks (no model is called).\n")
    for tid in task_ids:
        t = TASKS_BY_ID[tid]
        print("%s  [%s]\n  %s\n  trap: %s\n  answer format: %s\n" % (t.id, t.skill, t.prompt, t.trap, t.answer_format))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--provider", choices=["openai", "anthropic"])
    ap.add_argument("--model", help="model name, passed through unchanged")
    ap.add_argument("--arms", default="without,with", help="comma list from: without, with")
    ap.add_argument("--tasks", default="all", help="comma list of task ids or 'all'")
    ap.add_argument("--runs", type=int, default=1, help="repeats per task and arm")
    ap.add_argument("--max-steps", type=int, default=15)
    ap.add_argument("--out", default=os.path.join(ROOT, "results"))
    ap.add_argument("--dry-run", action="store_true", help="list tasks only, call no model")
    args = ap.parse_args(argv)

    task_ids = [t.id for t in TASKS] if args.tasks == "all" else args.tasks.split(",")
    for tid in task_ids:
        if tid not in TASKS_BY_ID:
            ap.error("unknown task %s" % tid)
    if args.dry_run:
        return dry_run(task_ids)
    if not args.provider or not args.model:
        ap.error("--provider and --model are required unless --dry-run")

    skills = load_skills(os.path.join(ROOT, "skills"))
    records = []
    for arm in args.arms.split(","):
        with_skills = arm == "with"
        for tid in task_ids:
            task = TASKS_BY_ID[tid]
            for run in range(args.runs):
                system, tools = build(skills, with_skills)
                adapter = make_adapter(args.provider, args.model, tools)
                rec = run_agent(adapter, system, task, skills, with_skills, args.max_steps)
                passed, detail = grade_answer(task, rec["answer"])
                rec.update(task=tid, arm=arm, run=run, passed=passed, grade_detail=detail)
                records.append(rec)
                print("%-8s %s run %d: %s  (%s)" % (arm, tid, run, "PASS" if passed else "FAIL", detail))
    summary = summarize(records)
    os.makedirs(args.out, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    base = os.path.join(args.out, "%s-%s-%s" % (stamp, args.provider, args.model.replace("/", "_")))
    with open(base + ".json", "w") as fh:
        json.dump({"provider": args.provider, "model": args.model, "summary": summary, "records": records}, fh, indent=2)
    table = markdown_table(summary, task_ids)
    with open(base + ".md", "w") as fh:
        fh.write("# Model run %s\n\nProvider: %s. Model: %s. Runs per task and arm: %d.\n\n%s\n" % (stamp, args.provider, args.model, args.runs, table))
    print("\n" + table + "\n\nSaved " + base + ".json / .md")


if __name__ == "__main__":
    main()
