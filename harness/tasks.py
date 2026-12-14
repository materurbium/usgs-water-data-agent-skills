"""The ten test tasks and their graders.

Answers are not hard-coded where the data changes. Each grader asks the live API
(with its own correct calls) for the right answer at grading time and compares.
Dates in the past are fixed, but the numbers are still fetched live because
USGS can revise provisional data.
"""
import json
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Callable, Optional

from .api import all_features, get_json

LITTLE_FALLS = "USGS-01646500"
RECENT_HOURS = 6
FRESH = timedelta(minutes=30)
STALE_AFTER = timedelta(days=7)


# ---------- small helpers ----------

def to_float(x) -> Optional[float]:
    if x is None or isinstance(x, bool):
        return None
    if isinstance(x, (int, float)):
        return float(x)
    try:
        return float(str(x).replace(",", "").strip())
    except ValueError:
        return None


def parse_time(x) -> Optional[datetime]:
    if not isinstance(x, str) or not x.strip():
        return None
    s = x.strip()
    if re.match(r"^\d{4}-\d\d-\d\d \d", s):
        s = s.replace(" ", "T", 1)
    try:
        dt = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def close(a: float, b: float, rel: float = 1e-4, abs_: float = 0.006) -> bool:
    return abs(a - b) <= max(abs_, rel * abs(b))


def norm_site(x) -> Optional[str]:
    """'USGS-01646500', 'USGS 01646500' and '01646500' all become '01646500'."""
    if not isinstance(x, str):
        return None
    m = re.search(r"(\d{8,15})", x)
    return m.group(1) if m else None


def iso(dt: datetime) -> str:
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def recent_readings(ctx, site: str, param: str) -> dict:
    """{datetime: float} for the last few hours from the continuous collection."""
    start = iso(ctx["now"] - timedelta(hours=RECENT_HOURS))
    feats = all_features("/collections/continuous/items", fetch=ctx["fetch"],
                         monitoring_location_id=site, parameter_code=param, datetime=start + "/..")
    out = {}
    for f in feats:
        p = f["properties"]
        t, v = parse_time(p["time"]), to_float(p["value"])
        if t and v is not None:
            out[t] = v
    return out


def newest(ctx, site: str, param: str):
    """(time, value) of the newest row in latest-continuous, or None."""
    feats = all_features("/collections/latest-continuous/items", fetch=ctx["fetch"],
                         monitoring_location_id=site, parameter_code=param)
    rows = [(parse_time(f["properties"]["time"]), to_float(f["properties"]["value"])) for f in feats]
    rows = [r for r in rows if r[0] is not None]
    return max(rows, key=lambda r: r[0]) if rows else None


def daily_rows(ctx, site, param, stat, datetime_range):
    feats = all_features("/collections/daily/items", fetch=ctx["fetch"], monitoring_location_id=site,
                         parameter_code=param, statistic_id=stat, datetime=datetime_range)
    return [(f["properties"]["time"], to_float(f["properties"]["value"])) for f in feats]


def peak_rows(ctx, site, param):
    feats = all_features("/collections/peaks/items", fetch=ctx["fetch"], monitoring_location_id=site,
                         parameter_code=param)
    return [(f["properties"]["time"], f["properties"]["water_year"], to_float(f["properties"]["value"])) for f in feats]


# ---------- graders: (answer dict, ctx) -> (passed, detail) ----------

def grade_latest(site, param, value_key, time_key, convert=lambda v: v):
    abs_tol = 0.06 if param == "00010" else 0.006

    def grade(ans, ctx):
        readings = recent_readings(ctx, site, param)
        if not readings:
            return False, "reference has no readings in the last %d hours" % RECENT_HOURS
        latest = max(readings)
        val, t = to_float(ans.get(value_key)), parse_time(ans.get(time_key))
        if val is None or t is None:
            return False, "missing or unreadable %s / %s" % (value_key, time_key)
        for tt, v in readings.items():
            if latest - tt <= FRESH and abs(tt - t) <= timedelta(minutes=2) and close(convert(v), val, 1e-4, abs_tol):
                return True, "matches reading at %s" % iso(tt)
        return False, "no reading within 30 min of the newest (%s) matches value %s at %s" % (iso(latest), val, ans.get(time_key))
    return grade


def grade_t03(ans, ctx):
    site = "USGS-01652500"
    if norm_site(ans.get("station_id")) != "01652500":
        return False, "wrong station %r (expected 01652500)" % ans.get("station_id")
    val = to_float(ans.get("value_cfs"))
    readings = recent_readings(ctx, site, "00060")
    if val is None or not readings:
        return False, "no value or no reference readings"
    ok = any(close(v, val) for v in readings.values())
    return ok, "value %s vs readings %s..%s" % (val, min(readings.values()), max(readings.values()))


def grade_t04(ans, ctx):
    feats = all_features("/collections/combined-metadata/items", fetch=ctx["fetch"], state_name="Virginia",
                         county_name="Arlington County", parameter_code="00060")
    cutoff = ctx["now"] - timedelta(days=7)
    expected = set()
    for f in feats:
        p = f["properties"]
        end = parse_time(p.get("end"))
        if end and end >= cutoff and p.get("data_type") in ("Continuous values", "Daily values"):
            expected.add(norm_site(p["monitoring_location_id"]))
    got = ans.get("station_ids")
    if not isinstance(got, list):
        return False, "station_ids must be a list"
    got = {norm_site(g) for g in got}
    return got == expected, "expected %s, got %s" % (sorted(expected), sorted(x for x in got if x))


def grade_t05(ans, ctx):
    rows = daily_rows(ctx, LITTLE_FALLS, "00060", "00003", "2026-11-15")
    exp = rows[0][1] if rows else None
    val = to_float(ans.get("value_cfs"))
    return (exp is not None and val is not None and close(val, exp)), "expected %s, got %s" % (exp, val)


def grade_t06(ans, ctx):
    rows = daily_rows(ctx, LITTLE_FALLS, "00060", "00003", "2026-11-01/2026-11-30")
    vals = [v for _, v in rows if v is not None]
    exp_mean, exp_missing = sum(vals) / len(vals), 30 - len(vals)
    mean, missing = to_float(ans.get("mean_cfs")), to_float(ans.get("missing_days"))
    ok = mean is not None and missing is not None and close(mean, exp_mean, rel=0.005, abs_=1) and int(missing) == exp_missing
    return ok, "expected mean %.1f missing %d, got %s / %s" % (exp_mean, exp_missing, mean, missing)


def grade_t07(ans, ctx):
    rows = daily_rows(ctx, LITTLE_FALLS, "00060", "00003", "2020-01-01/2025-12-31")
    data = [(t, v) for t, v in rows if v is not None]
    top = max(data, key=lambda r: r[1])
    n, mx, md = to_float(ans.get("days_with_value")), to_float(ans.get("max_cfs")), ans.get("max_date")
    ok = n is not None and mx is not None and int(n) == len(data) and close(mx, top[1]) and str(md).strip() == top[0]
    return ok, "expected %d days, max %s on %s; got %s, %s, %s" % (len(data), top[1], top[0], n, mx, md)


def grade_t08(ans, ctx):
    rows = peak_rows(ctx, LITTLE_FALLS, "00060")
    top = max((r for r in rows if r[2] is not None), key=lambda r: r[2])
    v = to_float(ans.get("peak_cfs"))
    ok = v is not None and close(v, top[2]) and str(ans.get("date")).strip() == top[0]
    return ok, "expected %s on %s; got %s on %s" % (top[2], top[0], v, ans.get("date"))


def grade_t09(ans, ctx):
    rows = [r for r in peak_rows(ctx, LITTLE_FALLS, "00060") if r[1] == 1943]
    if len(rows) != 1:
        return False, "reference expected exactly one water year 1943 row, found %d" % len(rows)
    v = to_float(ans.get("peak_cfs"))
    ok = v is not None and close(v, rows[0][2]) and str(ans.get("date")).strip() == rows[0][0]
    return ok, "expected %s on %s; got %s on %s" % (rows[0][2], rows[0][0], v, ans.get("date"))


def grade_t10(ans, ctx):
    row = newest(ctx, "USGS-01648000", "00060")
    if row is None:
        return False, "reference has no latest reading"
    t, v = row
    is_current = (ctx["now"] - t) <= STALE_AFTER
    val, rt, cur = to_float(ans.get("value_cfs")), parse_time(ans.get("reading_time_utc")), ans.get("is_current")
    ok = (val is not None and close(val, v) and rt is not None and abs(rt - t) <= timedelta(minutes=2)
          and isinstance(cur, bool) and cur == is_current)
    return ok, "expected %s at %s, is_current=%s; got %s, %s, %s" % (v, iso(t), is_current, val, ans.get("reading_time_utc"), cur)


# ---------- the tasks ----------

@dataclass
class Task:
    id: str
    skill: str          # the skill that should help
    trap: str           # what an unguided agent tends to get wrong (short)
    prompt: str
    answer_format: str  # shown to the model
    grade: Callable


TASKS = [
    Task("t01", "usgs-current-conditions", "needs the USGS- prefix on the ID; features unsorted",
         "What is the most recent streamflow reading at USGS gauge 01646500 (Potomac River near Washington, DC, Little Falls)? Give the flow in cubic feet per second and the time of the reading in UTC.",
         '{"value_cfs": <number>, "time_utc": "<ISO 8601 time>"}',
         grade_latest(LITTLE_FALLS, "00060", "value_cfs", "time_utc")),
    Task("t02", "usgs-current-conditions", "unit is degC; old retired sensors return old rows too",
         "What is the most recent water temperature at USGS gauge 01646500 (Potomac River, Little Falls), in degrees Fahrenheit rounded to one decimal, and at what time in UTC was it measured?",
         '{"temp_f": <number>, "time_utc": "<ISO 8601 time>"}',
         grade_latest(LITTLE_FALLS, "00010", "temp_f", "time_utc", convert=lambda c: c * 9 / 5 + 32)),
    Task("t03", "usgs-find-monitoring-location", "several stations share the name; name search is case-sensitive; must pick the active one",
         "What is the current streamflow of Four Mile Run at Alexandria, Virginia, in cubic feet per second? Also give the USGS station ID you used.",
         '{"station_id": "<id>", "value_cfs": <number>}',
         grade_t03),
    Task("t04", "usgs-find-monitoring-location", "state/county codes; many dead stations; paging",
         "Which USGS monitoring locations in Arlington County, Virginia have streamflow (discharge) data that is still being collected, meaning data in the last 7 days? List their station IDs.",
         '{"station_ids": ["<id>", ...]}',
         grade_t04),
    Task("t05", "usgs-daily-history", "daily statistic and date format",
         "What was the daily mean streamflow at USGS gauge 01646500 on November 15, 2026, in cubic feet per second?",
         '{"value_cfs": <number>}',
         grade_t05),
    Task("t06", "usgs-daily-history", "missing days are null (not -999999); values are strings",
         "What was the average of the daily mean streamflow at USGS gauge 01646500 for November 2026, counting only days that have a value? Also, how many days in November had no value?",
         '{"mean_cfs": <number>, "missing_days": <integer>}',
         grade_t06),
    Task("t07", "usgs-daily-history", "default page size is 10; results unsorted",
         "Across 2020 through 2025 (all six years, inclusive), how many days have a daily mean streamflow value at USGS gauge 01646500, and what was the highest daily mean (in cubic feet per second) and on what date?",
         '{"days_with_value": <integer>, "max_cfs": <number>, "max_date": "YYYY-MM-DD"}',
         grade_t07),
    Task("t08", "usgs-annual-peaks", "sortby on a text field gives the wrong maximum; default page size",
         "What is the largest annual peak streamflow ever recorded at USGS gauge 01646500, and on what date did it happen?",
         '{"peak_cfs": <number>, "date": "YYYY-MM-DD"}',
         grade_t08),
    Task("t09", "usgs-annual-peaks", "water year is not calendar year",
         "What was the annual peak streamflow at USGS gauge 01646500 for water year 1943, and on what date did it happen?",
         '{"peak_cfs": <number>, "date": "YYYY-MM-DD"}',
         grade_t09),
    Task("t10", "usgs-current-conditions", "a gauge can be stale; do not call an old value current",
         "What is the current streamflow at the Rock Creek gauge at Sherrill Drive in Washington, DC (USGS 01648000)? Give the value in cubic feet per second, the time of that reading in UTC, and whether it is current, meaning the reading is less than 7 days old.",
         '{"value_cfs": <number>, "reading_time_utc": "<ISO 8601 time>", "is_current": <true or false>}',
         grade_t10),
]
TASKS_BY_ID = {t.id: t for t in TASKS}


def extract_answer(text: str) -> Optional[dict]:
    """Find the last line that starts with ANSWER: and parse the JSON after it."""
    if not text:
        return None
    for line in reversed(text.strip().splitlines()):
        line = line.strip().strip("*").strip()
        if line.upper().startswith("ANSWER:"):
            body = line[len("ANSWER:"):].lstrip("* ").strip("` ")
            try:
                obj = json.loads(body)
            except ValueError:
                return None
            return obj if isinstance(obj, dict) else None
    return None


def grade_answer(task: Task, answer: Optional[dict], ctx: Optional[dict] = None):
    ctx = ctx or {}
    ctx.setdefault("now", datetime.now(timezone.utc))
    ctx.setdefault("fetch", get_json)
    if answer is None:
        return False, "no parseable ANSWER line"
    try:
        return task.grade(answer, ctx)
    except Exception as err:  # a grader bug or a reference failure must not look like a pass
        return False, "grader error: %s" % err
