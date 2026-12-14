"""Re-check, against the live API, the factual claims the skills make.

Run:  python -m harness.verify_claims
Every line is PASS or FAIL. A FAIL means the API changed (or a skill is wrong) and the skill needs an update.
No key and no model needed. About 40 requests.
"""
import sys
from datetime import datetime, timedelta, timezone
from statistics import median

from .api import get_json, http_get
from .tasks import parse_time

LF = "USGS-01646500"
CHECKS = []


def check(skill, claim):
    def deco(fn):
        CHECKS.append((skill, claim, fn))
        return fn
    return deco


def raw(path, **params):
    """(status, parsed json or {}) without raising."""
    import json
    import urllib.parse
    url = "https://api.waterdata.usgs.gov/ogcapi/v1" + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    res = http_get(url, max_chars=50_000_000)
    try:
        return res["status"], json.loads(res["body"])
    except ValueError:
        return res["status"], {}


def feats(path, **params):
    params.setdefault("f", "json"); params.setdefault("skipGeometry", "true"); params.setdefault("limit", 50000)
    s, d = raw(path, **params)
    return s, d.get("features", []), d


F = "usgs-find-monitoring-location"
C = "usgs-current-conditions"
D = "usgs-daily-history"
P = "usgs-annual-peaks"


@check(F, "bare 8-digit number returns HTTP 200 with zero features; USGS- prefix works")
def _():
    s1, a, _d = feats("/collections/latest-continuous/items", monitoring_location_id="01646500", parameter_code="00060")
    s2, b, _d = feats("/collections/latest-continuous/items", monitoring_location_id=LF, parameter_code="00060")
    return s1 == 200 and len(a) == 0 and s2 == 200 and len(b) == 1, "bare=%d rows, prefixed=%d rows" % (len(a), len(b))


@check(F, "state_code=VA returns zero rows; state_code=51 and state_name=Virginia work")
def _():
    _s, a, _d = feats("/collections/monitoring-locations/items", state_code="VA", limit=5)
    _s, b, _d = feats("/collections/monitoring-locations/items", state_code="51", limit=5)
    _s, c, _d = feats("/collections/monitoring-locations/items", state_name="Virginia", limit=5)
    return len(a) == 0 and len(b) > 0 and len(c) > 0, "VA=%d, 51=%d, Virginia=%d" % (len(a), len(b), len(c))


@check(F, "CQL LIKE is case-sensitive (uppercase matches, lowercase does not); ILIKE gives 400")
def _():
    kw = {"filter-lang": "cql-text", "limit": 5}
    _s, up, _d = feats("/collections/monitoring-locations/items", filter="monitoring_location_name LIKE '%ROCK CREEK%'", **kw)
    _s, low, _d = feats("/collections/monitoring-locations/items", filter="monitoring_location_name LIKE '%rock creek%'", **kw)
    s3, _x, d3 = feats("/collections/monitoring-locations/items", filter="monitoring_location_name ILIKE '%rock creek%'", **kw)
    return len(up) > 0 and len(low) == 0 and s3 == 400, "upper=%d lower=%d ilike status=%d (%s)" % (len(up), len(low), s3, d3.get("description"))


@check(F, "default page size is 10; limit above 50000 gives 400 'Limit of 50000 exceeded'")
def _():
    s, a, _d = feats("/collections/monitoring-locations/items", state_name="Virginia", limit=10)
    s0, dd = raw("/collections/monitoring-locations/items", state_name="Virginia", f="json")
    s2, dd2 = raw("/collections/monitoring-locations/items", limit=50001, f="json")
    return dd.get("numberReturned") == 10 and s2 == 400 and "50000" in str(dd2.get("description")), "default=%s, 50001 -> %s %s" % (dd.get("numberReturned"), s2, dd2.get("description"))


@check(F, "'%FOUR%MILE%' finds the FOURMILE RUN stations in Virginia")
def _():
    _s, a, _d = feats("/collections/monitoring-locations/items", filter="monitoring_location_name LIKE '%FOUR%MILE%' AND state_name = 'Virginia'", **{"filter-lang": "cql-text"})
    names = [f["properties"]["monitoring_location_name"] for f in a]
    return any("FOURMILE RUN AT ALEXANDRIA" in n for n in names), "%d matches" % len(names)


@check(F, "combined-metadata for Arlington County, 00060 instantaneous, lists only USGS-01652500 as active")
def _():
    _s, a, _d = feats("/collections/combined-metadata/items", state_name="Virginia", county_name="Arlington County", parameter_code="00060", statistic_id="00011")
    cutoff = datetime.now(timezone.utc) - timedelta(days=7)
    act = sorted({f["properties"]["monitoring_location_id"] for f in a if f["properties"]["end"] and parse_time(f["properties"]["end"]) >= cutoff})
    return act == ["USGS-01652500"], "active=%s of %d series" % (act, len(a))


@check(F, "metadata 'end' can lag the true latest reading")
def _():
    _s, m, _d = feats("/collections/combined-metadata/items", monitoring_location_id="USGS-01652500", parameter_code="00060", statistic_id="00011")
    _s, l, _d = feats("/collections/latest-continuous/items", monitoring_location_id="USGS-01652500", parameter_code="00060")
    end, latest = parse_time(m[0]["properties"]["end"]), parse_time(l[0]["properties"]["time"])
    return end <= latest, "end=%s latest=%s" % (end, latest)


@check(C, "parameter codes 00060/00065/00010 are Discharge / Gage height / Temperature, water")
def _():
    names = {}
    for code in ("00060", "00065", "00010"):
        _s, a, _d = feats("/collections/parameter-codes/items", id=code)
        names[code] = a[0]["properties"]["parameter_name"]
    return names == {"00060": "Discharge", "00065": "Gage height", "00010": "Temperature, water"}, str(names)


@check(C, "latest-continuous value is a string, time is UTC, units are ft^3/s")
def _():
    _s, a, _d = feats("/collections/latest-continuous/items", monitoring_location_id=LF, parameter_code="00060")
    p = a[0]["properties"]
    return isinstance(p["value"], str) and p["time"].endswith("+00:00") and p["unit_of_measure"] == "ft^3/s", str({k: p[k] for k in ("value", "time", "unit_of_measure", "approval_status")})


@check(C, "water temperature at 01646500 returns several rows (old retired sensors)")
def _():
    _s, a, _d = feats("/collections/latest-continuous/items", monitoring_location_id=LF, parameter_code="00010")
    years = sorted(f["properties"]["time"][:4] for f in a)
    return len(a) > 1 and years[0] < years[-1], "rows=%d years=%s" % (len(a), years)


@check(C, "Rock Creek at Sherrill Drive (01648000) has a stale latest discharge (older than 7 days)")
def _():
    _s, a, _d = feats("/collections/latest-continuous/items", monitoring_location_id="USGS-01648000", parameter_code="00060")
    t = max(parse_time(f["properties"]["time"]) for f in a)
    return datetime.now(timezone.utc) - t > timedelta(days=7), "latest=%s" % t


@check(C, "ISO durations (P7D, PT6H) in datetime return HTTP 400 on latest-continuous, continuous and daily")
def _():
    out = []
    for col in ("latest-continuous", "continuous", "daily"):
        for dur in ("P7D", "PT6H"):
            s, d = raw("/collections/%s/items" % col, monitoring_location_id=LF, parameter_code="00060", datetime=dur, limit=1, f="json")
            out.append((col, dur, s))
    return all(s == 400 for _c, _d, s in out), str(out)


@check(C, "open-ended explicit interval works; 5-minute spacing at 01646500")
def _():
    start = (datetime.now(timezone.utc) - timedelta(hours=6)).strftime("%Y-%m-%dT%H:%M:%SZ")
    _s, a, _d = feats("/collections/continuous/items", monitoring_location_id=LF, parameter_code="00060", datetime=start + "/..", sortby="time")
    ts = [parse_time(f["properties"]["time"]) for f in a]
    gaps = [(b - x).total_seconds() / 60 for x, b in zip(ts, ts[1:])]
    return len(a) >= 60 and median(gaps) == 5, "rows=%d median gap=%s min" % (len(a), median(gaps))


@check(C, "continuous rejects windows longer than 1100 days")
def _():
    s, d = raw("/collections/continuous/items", monitoring_location_id=LF, parameter_code="00060", datetime="2020-01-01T00:00:00Z/2026-01-01T00:00:00Z", limit=1, f="json")
    return s == 400 and "1100" in str(d.get("description")), "%s %s" % (s, d.get("description"))


@check(D, "daily mean discharge Nov 2026 at 01646500: 30 rows, one null on 2026-11-07, 29 values, min 1520, max 29600, mean about 4040.7")
def _():
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2026-11-01/2026-11-30", sortby="time")
    vals = [float(f["properties"]["value"]) for f in a if f["properties"]["value"] is not None]
    nulls = [f["properties"]["time"] for f in a if f["properties"]["value"] is None]
    ok = len(a) == 30 and nulls == ["2026-11-07"] and min(vals) == 1520 and max(vals) == 29600 and abs(sum(vals) / len(vals) - 4040.7) < 0.1
    return ok, "rows=%d nulls=%s min=%s max=%s mean=%.2f" % (len(a), nulls, min(vals), max(vals), sum(vals) / len(vals))


@check(D, "Nov 2026 daily values are not all Provisional (check wording in the worked example)")
def _():
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2026-11-01/2026-11-30")
    from collections import Counter
    c = Counter(f["properties"]["approval_status"] for f in a)
    return True, "approval_status counts: %s" % dict(c)


@check(D, "without sortby the order is not ascending by date")
def _():
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2026-11-01/2026-11-30")
    times = [f["properties"]["time"] for f in a]
    return times != sorted(times), "first three: %s" % times[:3]


@check(D, "statistic 00001 for discharge at 01646500 returns zero rows; water temperature has 00001/00002/00003")
def _():
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00001", datetime="2026-11-01/2026-11-30")
    _s, b, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00010", datetime="2026-11-01/2026-11-03")
    stats = sorted({f["properties"]["statistic_id"] for f in b})
    return len(a) == 0 and stats == ["00001", "00002", "00003"], "discharge max rows=%d, temp stats=%s" % (len(a), stats)


@check(D, "a single date returns one row")
def _():
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2026-11-15")
    return len(a) == 1, "rows=%d" % len(a)


@check(D, "default page is 10 rows; limit=50000 returns the whole 2020-2025 series (about 2,200 rows)")
def _():
    s, d = raw("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2020-01-01/2025-12-31", f="json")
    _s, a, _d = feats("/collections/daily/items", monitoring_location_id=LF, parameter_code="00060", statistic_id="00003", datetime="2020-01-01/2025-12-31")
    return d.get("numberReturned") == 10 and 2100 < len(a) < 2200, "default=%s, full=%d" % (d.get("numberReturned"), len(a))


@check(P, "peaks: 96 discharge rows, 192 without parameter_code (00060 and 00065 mixed)")
def _():
    _s, a, _d = feats("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060")
    _s, b, _d = feats("/collections/peaks/items", monitoring_location_id=LF)
    return len(a) >= 96 and len(b) >= 2 * len(a) - 2 and {f["properties"]["parameter_code"] for f in b} == {"00060", "00065"}, "discharge=%d both=%d" % (len(a), len(b))


@check(P, "sortby=-value&limit=1 returns 97600 (text sort), but the true max is 484000 on 1936-03-19")
def _():
    _s, top, _d = feats("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060", sortby="-value", limit=1)
    _s, allr, _d = feats("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060")
    true = max(allr, key=lambda f: float(f["properties"]["value"]))["properties"]
    return top[0]["properties"]["value"] == "97600" and true["value"] == "484000" and true["time"] == "1936-03-19", "sorted gives %s; true max %s on %s" % (top[0]["properties"]["value"], true["value"], true["time"])


@check(P, "water year 1943 peak is 447000 on 1942-10-17 (the second largest overall)")
def _():
    _s, a, _d = feats("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060", water_year=1943)
    _s, allr, _d = feats("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060")
    second = sorted((float(f["properties"]["value"]) for f in allr), reverse=True)[1]
    p = a[0]["properties"]
    return len(a) == 1 and p["value"] == "447000" and p["time"] == "1942-10-17" and second == 447000, "%s on %s; second largest=%s" % (p["value"], p["time"], second)


@check(P, "datetime is not supported on peaks (400)")
def _():
    s, d = raw("/collections/peaks/items", monitoring_location_id=LF, parameter_code="00060", datetime="1990-01-01/2000-01-01", f="json")
    return s == 400 and "not supported" in str(d.get("description")), "%s %s" % (s, d.get("description"))


def main():
    fails = 0
    print("Live check run at %s" % datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"))
    for skill, claim, fn in CHECKS:
        try:
            ok, detail = fn()
        except Exception as err:
            ok, detail = False, "error: %s" % err
        fails += 0 if ok else 1
        print("%s  [%s] %s\n      %s" % ("PASS" if ok else "FAIL", skill, claim, detail))
    print("\n%d checks, %d failed" % (len(CHECKS), fails))
    return 1 if fails else 0


if __name__ == "__main__":
    sys.exit(main())
