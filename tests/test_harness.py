"""Unit tests for the harness. No network and no API key needed.  Run:  python -m unittest discover -s tests -v"""
import json
import os
import unittest
from datetime import datetime, timedelta, timezone

from harness import agent, api, llm, run, skills, tasks

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
NOW = datetime(2026, 12, 13, 12, 0, tzinfo=timezone.utc)


def feat(**props):
    return {"type": "Feature", "properties": props, "id": "x", "geometry": None}


def fake_fetch(table):
    """table: {path: features}. Ignores filters; the tests pick the path."""
    def fetch(path, **params):
        return {"features": table[path], "numberReturned": len(table[path]), "links": []}
    return fetch


class ApiTests(unittest.TestCase):
    def test_only_the_usgs_host_is_allowed(self):
        api.check_url("https://api.waterdata.usgs.gov/ogcapi/v1/collections")
        for bad in ("http://api.waterdata.usgs.gov/x", "https://waterservices.usgs.gov/nwis/iv/",
                    "https://api.waterdata.usgs.gov.evil.example/x", "https://example.com/"):
            with self.assertRaises(ValueError, msg=bad):
                api.check_url(bad)

    def test_normalize_url_encodes_spaces_and_quotes_but_keeps_escapes(self):
        url = "https://api.waterdata.usgs.gov/x?filter=name LIKE '%ROCK%' AND a = 1&b=%2F"
        out = api.normalize_url(url)
        self.assertNotIn(" ", out)
        self.assertIn("%2F", out)
        self.assertIn("LIKE%20", out)

    def test_tool_returns_error_text_for_blocked_url(self):
        out = json.loads(api.tool_http_get("https://example.com/"))
        self.assertIn("only https://api.waterdata.usgs.gov", out["error"])

    def test_http_get_truncates_long_bodies(self):
        class Resp:
            status = 200
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"a" * 100
        result = api.http_get("https://api.waterdata.usgs.gov/x", max_chars=10, opener=lambda req, timeout: Resp())
        self.assertEqual((result["status"], len(result["body"]), result["truncated"]), (200, 10, True))

    def test_optional_key_is_sent_as_header_and_429_is_retried(self):
        seen = []
        class Resp:
            def __init__(self, status): self.status = status
            def __enter__(self): return self
            def __exit__(self, *a): return False
            def read(self): return b"{}"
        answers = [429, 200]
        def opener(req, timeout):
            seen.append(req.get_header("X-api-key"))
            status = answers.pop(0)
            if status == 429:
                import urllib.error, io
                raise urllib.error.HTTPError(req.full_url, 429, "Too Many Requests", {}, io.BytesIO(b"{}"))
            return Resp(status)
        old_sleep, old_key = api.time.sleep, os.environ.get("USGS_API_KEY")
        api.time.sleep = lambda s: None
        os.environ["USGS_API_KEY"] = "test-key"
        try:
            result = api.http_get("https://api.waterdata.usgs.gov/x", opener=opener)
        finally:
            api.time.sleep = old_sleep
            os.environ.pop("USGS_API_KEY", None)
            if old_key is not None:
                os.environ["USGS_API_KEY"] = old_key
        self.assertEqual(result["status"], 200)
        self.assertEqual(seen, ["test-key", "test-key"])

    def test_all_features_follows_next_links(self):
        pages = {"first": {"features": [1, 2], "links": [{"rel": "next", "href": "https://api.waterdata.usgs.gov/p2"}]},
                 "https://api.waterdata.usgs.gov/p2": {"features": [3], "links": []}}
        def fetch(path, **params):
            return pages[path] if path in pages else pages["first"]
        self.assertEqual(api.all_features("first", fetch=fetch), [1, 2, 3])


class HelperTests(unittest.TestCase):
    def test_extract_answer(self):
        self.assertEqual(tasks.extract_answer('blah\nANSWER: {"a": 1}'), {"a": 1})
        self.assertEqual(tasks.extract_answer('**ANSWER:** {"a": 1}'), {"a": 1})
        self.assertEqual(tasks.extract_answer('ANSWER: {"a": 1}\nANSWER: {"a": 2}'), {"a": 2})
        self.assertIsNone(tasks.extract_answer("no answer here"))
        self.assertIsNone(tasks.extract_answer("ANSWER: not json"))
        self.assertIsNone(tasks.extract_answer("ANSWER: [1, 2]"))
        self.assertIsNone(tasks.extract_answer(""))

    def test_number_and_time_parsing(self):
        self.assertEqual(tasks.to_float("7,740"), 7740.0)
        self.assertIsNone(tasks.to_float(None))
        self.assertIsNone(tasks.to_float(True))
        self.assertEqual(tasks.parse_time("2026-12-14T00:50:00Z"), tasks.parse_time("2026-12-14T00:50:00+00:00"))
        self.assertEqual(tasks.parse_time("2026-12-14 00:50:00"), datetime(2026, 12, 14, 0, 50, tzinfo=timezone.utc))
        self.assertEqual(tasks.parse_time("2026-12-13T19:50:00-05:00"), tasks.parse_time("2026-12-14T00:50:00Z"))
        self.assertIsNone(tasks.parse_time("yesterday"))

    def test_norm_site(self):
        for s in ("USGS-01646500", "USGS 01646500", "01646500", "site 01646500."):
            self.assertEqual(tasks.norm_site(s), "01646500")
        self.assertIsNone(tasks.norm_site("none"))
        self.assertIsNone(tasks.norm_site(1646500))


class GraderTests(unittest.TestCase):
    def grade(self, task_id, answer, table):
        ctx = {"now": NOW, "fetch": fake_fetch(table)}
        return tasks.grade_answer(tasks.TASKS_BY_ID[task_id], answer, ctx)

    def test_missing_answer_fails(self):
        self.assertFalse(tasks.grade_answer(tasks.TASKS_BY_ID["t05"], None)[0])

    def test_t06_mean_ignores_nulls_and_counts_missing_days(self):
        rows = [feat(time="2026-11-%02d" % d, value=("100" if d % 2 else "200")) for d in range(1, 30)]
        rows.append(feat(time="2026-11-30", value=None))
        table = {"/collections/daily/items": rows}
        good = sum(float(r["properties"]["value"]) for r in rows[:-1]) / 29
        self.assertTrue(self.grade("t06", {"mean_cfs": good, "missing_days": 1}, table)[0])
        self.assertFalse(self.grade("t06", {"mean_cfs": good, "missing_days": 0}, table)[0])
        self.assertFalse(self.grade("t06", {"mean_cfs": -999999, "missing_days": 1}, table)[0])

    def test_t08_needs_numeric_max_not_text_max(self):
        rows = [feat(time="1936-03-19", water_year=1936, value="484000"), feat(time="1948-04-16", water_year=1948, value="97300"),
                feat(time="2021-03-03", water_year=2021, value="97600")]
        table = {"/collections/peaks/items": rows}
        self.assertTrue(self.grade("t08", {"peak_cfs": 484000, "date": "1936-03-19"}, table)[0])
        self.assertFalse(self.grade("t08", {"peak_cfs": 97600, "date": "2021-03-03"}, table)[0])

    def test_t09_uses_water_year(self):
        rows = [feat(time="1942-10-17", water_year=1943, value="447000"), feat(time="1943-12-01", water_year=1944, value="50000")]
        table = {"/collections/peaks/items": rows}
        self.assertTrue(self.grade("t09", {"peak_cfs": "447,000", "date": "1942-10-17"}, table)[0])
        self.assertFalse(self.grade("t09", {"peak_cfs": 50000, "date": "1943-12-01"}, table)[0])

    def test_t01_requires_a_fresh_matching_reading(self):
        def readings(minutes_ago_values):
            return [feat(time=(NOW - timedelta(minutes=m)).isoformat(), value=str(v)) for m, v in minutes_ago_values]
        table = {"/collections/continuous/items": readings([(5, 7700), (10, 7650), (200, 7000)])}
        newest_t = (NOW - timedelta(minutes=5)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertTrue(self.grade("t01", {"value_cfs": 7700, "time_utc": newest_t}, table)[0])
        old_t = (NOW - timedelta(minutes=200)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertFalse(self.grade("t01", {"value_cfs": 7000, "time_utc": old_t}, table)[0], "a stale reading must fail")
        self.assertFalse(self.grade("t01", {"value_cfs": 7700, "time_utc": old_t}, table)[0], "value and time must belong together")

    def test_t02_converts_celsius(self):
        t = (NOW - timedelta(minutes=5)).isoformat()
        table = {"/collections/continuous/items": [feat(time=t, value="7.4")]}
        self.assertTrue(self.grade("t02", {"temp_f": 45.3, "time_utc": t}, table)[0])
        self.assertFalse(self.grade("t02", {"temp_f": 7.4, "time_utc": t}, table)[0])

    def test_t04_compares_station_sets(self):
        rows = [feat(monitoring_location_id="USGS-01652500", data_type="Continuous values", end=(NOW - timedelta(hours=3)).isoformat()),
                feat(monitoring_location_id="USGS-01652400", data_type="Peaks", end="1975-09-26T04:00:00+00:00"),
                feat(monitoring_location_id="USGS-01646750", data_type="Continuous values", end="1977-08-04T04:00:00+00:00")]
        table = {"/collections/combined-metadata/items": rows}
        self.assertTrue(self.grade("t04", {"station_ids": ["01652500"]}, table)[0])
        self.assertTrue(self.grade("t04", {"station_ids": ["USGS-01652500"]}, table)[0])
        self.assertFalse(self.grade("t04", {"station_ids": ["USGS-01652500", "USGS-01652400"]}, table)[0])
        self.assertFalse(self.grade("t04", {"station_ids": []}, table)[0])

    def test_t10_flags_a_stale_gauge(self):
        old = "2026-03-19T14:15:00+00:00"
        table = {"/collections/latest-continuous/items": [feat(time=old, value="81.7")]}
        good = {"value_cfs": 81.7, "reading_time_utc": old, "is_current": False}
        self.assertTrue(self.grade("t10", good, table)[0])
        self.assertFalse(self.grade("t10", dict(good, is_current=True), table)[0])

    def test_grader_exceptions_are_failures(self):
        def broken(path, **params):
            raise RuntimeError("boom")
        ok, detail = tasks.grade_answer(tasks.TASKS_BY_ID["t05"], {"value_cfs": 1}, {"now": NOW, "fetch": broken})
        self.assertFalse(ok)
        self.assertIn("grader error", detail)

    def test_every_task_has_the_pieces(self):
        ids = [t.id for t in tasks.TASKS]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertGreaterEqual(len(ids), 10)
        known = skills.load_skills(os.path.join(ROOT, "skills"))
        for t in tasks.TASKS:
            self.assertIn(t.skill, known, t.id)
            self.assertTrue(t.prompt and t.answer_format and t.trap)


class SkillTests(unittest.TestCase):
    def test_parse_skill(self):
        meta = skills.parse_skill("---\nname: a-b\ndescription: Does a thing.\n---\n\n# Body\n")
        self.assertEqual((meta["name"], meta["description"], meta["body"]), ("a-b", "Does a thing.", "# Body"))
        for bad in ("no front matter", "---\nname: x\n---\nbody", "---\nname: x\ndescription: y\nbody"):
            with self.assertRaises(ValueError):
                skills.parse_skill(bad)

    def test_repo_skills_are_valid(self):
        found = skills.load_skills(os.path.join(ROOT, "skills"))
        self.assertGreaterEqual(len(found), 3)
        self.assertLessEqual(len(found), 4)
        for name, s in found.items():
            self.assertRegex(name, r"^[a-z0-9]+(-[a-z0-9]+)*$")
            self.assertLessEqual(len(s["description"]), 1024)
            self.assertLessEqual(len(s["text"].splitlines()), 120, name + " should stay concise")
            self.assertNotIn("aws", s["text"].lower().replace("laws", ""), name + " must not mention AWS")


class AgentLoopTests(unittest.TestCase):
    class Scripted:
        """Plays back a list of turns and records what it was sent."""
        def __init__(self, turns):
            self.turns, self.results = list(turns), []
        def start(self, system, user):
            self.system, self.user = system, user
        def step(self):
            return self.turns.pop(0)
        def add_tool_results(self, results):
            self.results.append(results)

    def setUp(self):
        self.skills = skills.load_skills(os.path.join(ROOT, "skills"))
        self.task = tasks.TASKS_BY_ID["t05"]

    def test_with_skills_adds_catalog_and_tool(self):
        system, tools = agent.build(self.skills, True, NOW)
        self.assertEqual([t["name"] for t in tools], ["http_get", "read_skill"])
        self.assertIn("usgs-annual-peaks", system)
        system0, tools0 = agent.build(self.skills, False, NOW)
        self.assertEqual([t["name"] for t in tools0], ["http_get"])
        self.assertNotIn("usgs-annual-peaks", system0)

    def test_loop_runs_tools_and_parses_answer(self):
        turns = [{"text": "", "tool_calls": [{"id": "1", "name": "read_skill", "args": {"name": "usgs-daily-history"}},
                                              {"id": "2", "name": "http_get", "args": {"url": "https://api.waterdata.usgs.gov/x"}}]},
                 {"text": 'Done.\nANSWER: {"value_cfs": 123}', "tool_calls": []}]
        ad = self.Scripted(turns)
        rec = agent.run_agent(ad, "sys", self.task, self.skills, True, http=lambda url: "HTTP 200\n{}")
        self.assertEqual(rec["answer"], {"value_cfs": 123})
        self.assertIsNone(rec["error"])
        self.assertIn("name: usgs-daily-history", ad.results[0][0]["output"])
        self.assertEqual([c["tool"] for c in rec["tool_calls"]], ["read_skill", "http_get"])

    def test_read_skill_is_refused_without_skills(self):
        ad = self.Scripted([{"text": "", "tool_calls": [{"id": "1", "name": "read_skill", "args": {"name": "usgs-daily-history"}}]},
                            {"text": "ANSWER: {}", "tool_calls": []}])
        agent.run_agent(ad, "sys", self.task, self.skills, False)
        self.assertIn("unknown tool", ad.results[0][0]["output"])

    def test_step_limit_is_reported(self):
        call = {"text": "", "tool_calls": [{"id": "1", "name": "http_get", "args": {"url": "https://api.waterdata.usgs.gov/x"}}]}
        rec = agent.run_agent(self.Scripted([call] * 5), "sys", self.task, self.skills, False, max_steps=3, http=lambda u: "HTTP 200")
        self.assertIn("ran out of steps", rec["error"])
        self.assertIsNone(rec["answer"])


class AdapterTests(unittest.TestCase):
    TOOLS = [agent.HTTP_TOOL]

    def test_openai_request_and_parse(self):
        sent = {}
        def post(url, headers, body):
            sent.update(url=url, headers=headers, body=body)
            return {"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": [
                {"id": "c1", "type": "function", "function": {"name": "http_get", "arguments": '{"url": "u"}'}}]}}]}
        ad = llm.OpenAIAdapter("some-model", self.TOOLS, api_key="k", post=post)
        ad.start("sys", "question")
        turn = ad.step()
        self.assertEqual(turn["tool_calls"], [{"id": "c1", "name": "http_get", "args": {"url": "u"}}])
        self.assertEqual(sent["headers"]["authorization"], "Bearer k")
        self.assertEqual(sent["body"]["model"], "some-model")
        self.assertEqual(sent["body"]["tools"][0]["function"]["name"], "http_get")
        ad.add_tool_results([{"id": "c1", "output": "HTTP 200"}])
        self.assertEqual(ad.messages[-1], {"role": "tool", "tool_call_id": "c1", "content": "HTTP 200"})

    def test_anthropic_request_and_parse(self):
        sent = {}
        def post(url, headers, body):
            sent.update(url=url, headers=headers, body=body)
            return {"content": [{"type": "text", "text": "looking"}, {"type": "tool_use", "id": "t1", "name": "http_get", "input": {"url": "u"}}]}
        ad = llm.AnthropicAdapter("some-model", self.TOOLS, api_key="k", post=post)
        ad.start("sys", "question")
        turn = ad.step()
        self.assertEqual(turn["text"], "looking")
        self.assertEqual(turn["tool_calls"], [{"id": "t1", "name": "http_get", "args": {"url": "u"}}])
        self.assertEqual(sent["headers"]["x-api-key"], "k")
        self.assertEqual(sent["body"]["system"], "sys")
        self.assertIn("input_schema", sent["body"]["tools"][0])
        ad.add_tool_results([{"id": "t1", "output": "HTTP 200"}])
        self.assertEqual(ad.messages[-1]["content"][0]["type"], "tool_result")

    def test_missing_key_stops_with_a_clear_message(self):
        old = os.environ.pop("OPENAI_API_KEY", None)
        try:
            with self.assertRaises(SystemExit) as ctx:
                llm.OpenAIAdapter("m", self.TOOLS)
            self.assertIn("OPENAI_API_KEY", str(ctx.exception))
        finally:
            if old is not None:
                os.environ["OPENAI_API_KEY"] = old


class SummaryTests(unittest.TestCase):
    def test_summarize_and_table(self):
        recs = [{"task": "t01", "arm": "with", "passed": True}, {"task": "t01", "arm": "with", "passed": False},
                {"task": "t01", "arm": "without", "passed": False}, {"task": "t02", "arm": "with", "passed": True}]
        s = run.summarize(recs)
        self.assertEqual((s["with"]["passed"], s["with"]["total"]), (2, 3))
        self.assertEqual(s["with"]["by_task"]["t01"], [1, 2])
        table = run.markdown_table(s, ["t01", "t02"])
        self.assertIn("| t01 | 1/2 | 0/1 |", table)
        self.assertIn("| t02 | 1/1 | - |", table)


if __name__ == "__main__":
    unittest.main()
