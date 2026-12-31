"""The agent loop, with and without skills."""
from datetime import datetime, timezone

from .api import tool_http_get
from .skills import catalog
from .tasks import extract_answer

SYSTEM = """You answer questions about US water data using the USGS Water Data API.
You have a tool, http_get(url), that makes an HTTPS GET request. Only https://api.waterdata.usgs.gov is reachable.
Use the API at https://api.waterdata.usgs.gov/ogcapi/v1 . The older waterservices.usgs.gov service is being retired, so do not use it.
There is no API key. Responses longer than 30000 characters are cut off.
The current date and time is {now} (UTC).
Work out the answer from real API responses, not from memory. When you are done, finish with one last line that starts with
ANSWER: followed by a JSON object in exactly the format the question asks for. Keep any other text short."""

SKILLS_ADDENDUM = """

You also have skills: short guides written by someone who tested this API. Read the ones that look relevant with
read_skill(name) before you start calling the API.
Available skills:
{catalog}"""

HTTP_TOOL = {"name": "http_get", "description": "HTTPS GET a URL on api.waterdata.usgs.gov and return the status and body.",
             "parameters": {"type": "object", "properties": {"url": {"type": "string"}}, "required": ["url"]}}
SKILL_TOOL = {"name": "read_skill", "description": "Return the full text of a skill by name.",
              "parameters": {"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]}}


def build(skills, with_skills: bool, now=None):
    now = now or datetime.now(timezone.utc)
    system = SYSTEM.format(now=now.strftime("%Y-%m-%d %H:%M"))
    tools = [HTTP_TOOL]
    if with_skills:
        system += SKILLS_ADDENDUM.format(catalog=catalog(skills))
        tools = [HTTP_TOOL, SKILL_TOOL]
    return system, tools


def user_message(task) -> str:
    return "%s\n\nFinish with a last line in this format:\nANSWER: %s" % (task.prompt, task.answer_format)


def run_agent(adapter, system, task, skills, with_skills=False, max_steps=15, http=tool_http_get):
    """Run one task. Returns a record with the final text, parsed answer and a log of tool calls."""
    adapter.start(system, user_message(task))
    log, final_text, error = [], "", None
    try:
        for _ in range(max_steps):
            turn = adapter.step()
            final_text = turn["text"] or final_text
            if not turn["tool_calls"]:
                break
            results = []
            for call in turn["tool_calls"]:
                if call["name"] == "http_get":
                    out = http(str(call["args"].get("url", "")))
                elif call["name"] == "read_skill" and with_skills:
                    name = str(call["args"].get("name", ""))
                    out = skills[name]["text"] if name in skills else "unknown skill %r" % name
                else:
                    out = "unknown tool %r" % call["name"]
                log.append({"tool": call["name"], "args": call["args"], "output_head": out[:200]})
                results.append({"id": call["id"], "output": out})
            adapter.add_tool_results(results)
        else:
            error = "ran out of steps (%d)" % max_steps
    except Exception as err:
        error = "%s: %s" % (type(err).__name__, err)
    rec = {"final_text": final_text, "answer": extract_answer(final_text), "tool_calls": log, "error": error}
    if hasattr(adapter, "usage"):
        rec["usage"] = dict(adapter.usage)
    return rec
