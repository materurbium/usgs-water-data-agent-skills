"""Scripted stand-ins for the two agents in the PRELIMINARY run (not a model run).

NAIVE ("without skills"): what I guess an unguided agent does on its first attempt. It has read only the
official "Getting started" page (IDs look like USGS-01376520, items?limit=, datetime, parameter_code,
statistic_id, follow the next link) and carries habits from the old waterservices API. One pass, no retries,
no second guess after an empty result. I wrote this AFTER studying the API, so it reflects my guess, not a measurement.

SKILLED ("with skills"): follows the four SKILL.md files literally, step by step.

Both use only real calls to the live API. Every request is logged.
"""
import json
import urllib.parse
from datetime import datetime, timedelta, timezone

from harness.api import BASE, http_get
from harness.tasks import parse_time, to_float


class Client:
    def __init__(self):
        self.log = []

    def get(self, url_or_path, **params):
        url = url_or_path if url_or_path.startswith("http") else BASE + url_or_path
        if params:
            url += ("&" if "?" in url else "?") + urllib.parse.urlencode(params)
        res = http_get(url, max_chars=50_000_000)
        try:
            data = json.loads(res["body"])
        except ValueError:
            data = {}
        n = data.get("numberReturned") if isinstance(data, dict) else None
        self.log.append({"url": url.replace(BASE, ""), "status": res["status"], "numberReturned": n,
                         "error": data.get("description") if res["status"] != 200 and isinstance(data, dict) else None})
        return res["status"], data

    def pages(self, path, **params):
        """Follow rel=next links, as the official docs say to."""
        status, data = self.get(path, **params)
        feats = list(data.get("features", []))
        while status == 200:
            nxt = [l["href"] for l in data.get("links", []) if l.get("rel") == "next"]
            if not nxt or not data.get("features"):
                break
            status, data = self.get(nxt[0])
            feats.extend(data.get("features", []))
        return status, feats


def iso(dt):
    return dt.astimezone(timezone.utc).isoformat().replace("+00:00", "Z")


# ======================= NAIVE =======================

def naive(task_id, c: Client, now):
    P = "USGS-01646500"
    if task_id == "t01":
        s, d = c.get("/collections/latest-continuous/items", f="json", monitoring_location_id=P, parameter_code="00060")
        f = d["features"][0]["properties"]          # assumes the first row is the one
        return {"value_cfs": to_float(f["value"]), "time_utc": f["time"]}
    if task_id == "t02":
        s, d = c.get("/collections/latest-continuous/items", f="json", monitoring_location_id=P, parameter_code="00010")
        f = d["features"][0]["properties"]          # assumes the first row is the one
        return {"temp_f": round(float(f["value"]) * 9 / 5 + 32, 1), "time_utc": f["time"]}
    if task_id == "t03":
        s, d = c.get("/collections/monitoring-locations/items", f="json", skipGeometry="true",
                     monitoring_location_name="FOUR MILE RUN AT ALEXANDRIA, VA")
        if not d.get("features"):
            return None                              # gives up: nothing matched
    if task_id == "t04":
        s, d = c.get("/collections/monitoring-locations/items", f="json", skipGeometry="true", limit=1000,
                     state_code="VA", county_name="Arlington County")   # stateCd=VA habit
        ids = [f["properties"]["id"] for f in d.get("features", [])]
        return {"station_ids": ids}
    if task_id == "t05":
        s, d = c.get("/collections/daily/items", f="json", monitoring_location_id=P, parameter_code="00060", datetime="2026-11-15")
        return {"value_cfs": to_float(d["features"][0]["properties"]["value"])}
    if task_id in ("t06", "t07"):
        rng = "2026-11-01/2026-11-30" if task_id == "t06" else "2020-01-01/2025-12-31"
        s, feats = c.pages("/collections/daily/items", f="json", monitoring_location_id=P, parameter_code="00060",
                           statistic_id="00003", datetime=rng, limit=100)
        rows = [(f["properties"]["time"], float(f["properties"]["value"]))   # old habit: only -999999 is "missing"
                for f in feats if f["properties"]["value"] != "-999999"]      # float(None) fails on a null value
        if task_id == "t06":
            vals = [v for _, v in rows]
            return {"mean_cfs": sum(vals) / len(vals), "missing_days": 30 - len(vals)}
        top = max(rows, key=lambda r: r[1])
        return {"days_with_value": len(rows), "max_cfs": top[1], "max_date": top[0]}
    if task_id == "t08":
        s, d = c.get("/collections/peaks/items", f="json", monitoring_location_id=P, parameter_code="00060", sortby="-value", limit=1)
        p = d["features"][0]["properties"]
        return {"peak_cfs": to_float(p["value"]), "date": p["time"]}
    if task_id == "t09":
        s, d = c.get("/collections/peaks/items", f="json", monitoring_location_id=P, parameter_code="00060",
                     datetime="1942-10-01/1943-09-30")   # the docs say datetime filters every collection
        if s != 200:
            return None
    if task_id == "t10":
        s, d = c.get("/collections/latest-continuous/items", f="json", monitoring_location_id="USGS-01648000", parameter_code="00060")
        p = d["features"][0]["properties"]
        t = parse_time(p["time"])
        return {"value_cfs": to_float(p["value"]), "reading_time_utc": p["time"], "is_current": (now - t) <= timedelta(days=7)}
    return None


# ======================= SKILLED =======================

def skilled(task_id, c: Client, now):
    P = "USGS-01646500"

    def newest(site, param):
        s, d = c.get("/collections/latest-continuous/items", f="json", skipGeometry="true", monitoring_location_id=site, parameter_code=param)
        rows = [(parse_time(f["properties"]["time"]), f["properties"]) for f in d["features"]]
        return max(rows, key=lambda r: r[0])        # skill: sort by time, take the newest

    if task_id == "t01":
        t, p = newest(P, "00060")
        return {"value_cfs": float(p["value"]), "time_utc": iso(t)}
    if task_id == "t02":
        t, p = newest(P, "00010")
        return {"temp_f": round(float(p["value"]) * 9 / 5 + 32, 1), "time_utc": iso(t)}      # degC -> degF
    if task_id == "t03":
        # skill: name search in capitals with wildcards, then check which candidates still report discharge
        s, d = c.get("/collections/monitoring-locations/items", f="json", skipGeometry="true", limit=50,
                     filter="monitoring_location_name LIKE '%FOUR%MILE%' AND state_name = 'Virginia'", **{"filter-lang": "cql-text"})
        active = []
        for f in d["features"]:
            sid = f["properties"]["id"]
            s2, m = c.get("/collections/combined-metadata/items", f="json", skipGeometry="true", monitoring_location_id=sid,
                          parameter_code="00060", statistic_id="00011")
            ends = [parse_time(x["properties"]["end"]) for x in m["features"] if x["properties"].get("end")]
            if ends and max(ends) >= now - timedelta(days=7):
                active.append(sid)
        site = [a for a in active if "ALEXANDRIA" in next(x["properties"]["monitoring_location_name"] for x in d["features"] if x["properties"]["id"] == a)][0]
        t, p = newest(site, "00060")
        return {"station_id": site, "value_cfs": float(p["value"])}
    if task_id == "t04":
        s, d = c.get("/collections/combined-metadata/items", f="json", skipGeometry="true", limit=1000, state_name="Virginia",
                     county_name="Arlington County", parameter_code="00060", statistic_id="00011")
        ids = sorted({f["properties"]["monitoring_location_id"] for f in d["features"]
                      if f["properties"].get("end") and parse_time(f["properties"]["end"]) >= now - timedelta(days=7)})
        return {"station_ids": ids}
    if task_id == "t05":
        s, d = c.get("/collections/daily/items", f="json", skipGeometry="true", monitoring_location_id=P, parameter_code="00060",
                     statistic_id="00003", datetime="2026-11-15")
        return {"value_cfs": float(d["features"][0]["properties"]["value"])}
    if task_id in ("t06", "t07"):
        rng = "2026-11-01/2026-11-30" if task_id == "t06" else "2020-01-01/2025-12-31"
        s, d = c.get("/collections/daily/items", f="json", skipGeometry="true", limit=50000, sortby="time",
                     monitoring_location_id=P, parameter_code="00060", statistic_id="00003", datetime=rng)
        rows = [(f["properties"]["time"], float(f["properties"]["value"])) for f in d["features"] if f["properties"]["value"] is not None]
        if task_id == "t06":
            vals = [v for _, v in rows]
            return {"mean_cfs": round(sum(vals) / len(vals), 1), "missing_days": 30 - len(vals)}
        top = max(rows, key=lambda r: r[1])
        return {"days_with_value": len(rows), "max_cfs": top[1], "max_date": top[0]}
    if task_id == "t08":
        s, d = c.get("/collections/peaks/items", f="json", skipGeometry="true", limit=1000, monitoring_location_id=P, parameter_code="00060")
        top = max(d["features"], key=lambda f: float(f["properties"]["value"]))["properties"]
        return {"peak_cfs": float(top["value"]), "date": top["time"]}
    if task_id == "t09":
        s, d = c.get("/collections/peaks/items", f="json", skipGeometry="true", monitoring_location_id=P, parameter_code="00060", water_year=1943)
        p = d["features"][0]["properties"]
        return {"peak_cfs": float(p["value"]), "date": p["time"]}
    if task_id == "t10":
        t, p = newest("USGS-01648000", "00060")
        return {"value_cfs": float(p["value"]), "reading_time_utc": iso(t), "is_current": (now - t) <= timedelta(days=7)}
    return None
