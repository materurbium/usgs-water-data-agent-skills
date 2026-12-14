---
name: usgs-current-conditions
description: Get the latest reading (streamflow, river height, water temperature) at one or more USGS stream gauges from the USGS Water Data OGC API at api.waterdata.usgs.gov, with correct units, timestamps and stale-gauge checks. Use for questions like "how high is the river right now" or "what is the flow at gauge 01646500".
---

# Current conditions at a USGS gauge

Base URL: `https://api.waterdata.usgs.gov/ogcapi/v1` (light use works with no key; see usgs-find-monitoring-location for limits). Use the `latest-continuous` collection: it holds the single most recent value for each sensor series.

If you only have a place name or a bare site number, use the usgs-find-monitoring-location skill first. The ID must be the full `USGS-` form.

## The call

```
GET /collections/latest-continuous/items?f=json&skipGeometry=true
    &monitoring_location_id=USGS-01646500,USGS-01638500
    &parameter_code=00060,00065
```

Both filters accept comma-separated lists. Add `skipGeometry=true` to drop coordinates.

## Parameter codes and units

| Code | Meaning | `unit_of_measure` in the data |
|---|---|---|
| 00060 | Discharge (streamflow) | `ft^3/s` (cubic feet per second) |
| 00065 | Gage height (river stage) | `ft` |
| 00010 | Water temperature | `degC` (degrees Celsius) |

Look up any other code with `GET /collections/parameter-codes/items?f=json&id=00045` (that one is precipitation, inches).

Careful: the USGS "Getting started" page calls 00065 "stream discharge" in one example. That is wrong. 00060 is discharge and 00065 is gage height (confirmed through the parameter-codes collection).

Conversions when the user wants other units: °F = °C × 9/5 + 32. 1 ft³/s = 0.0283168 m³/s.

## What the response looks like

Each feature's `properties` holds `monitoring_location_id`, `parameter_code`, `statistic_id` (00011 = instantaneous), `time`, `value`, `unit_of_measure`, `approval_status`, `qualifier`.

- **`value` is a string** (`"7740"`). Convert it to a number. Missing data is `null`, not -999999 (that was the old service).
- **`time` is UTC** (`2026-12-14T00:50:00+00:00`). If the user wants local time, convert it. Washington, DC is UTC-5 in winter (EST) and UTC-4 in summer (EDT). The station's own zone is `time_zone_abbreviation` in the monitoring-locations collection.
- **`approval_status` is usually "Provisional"** for live data. Say so when reporting, because provisional values can be revised.

## Gotchas

1. **Empty result (`numberReturned: 0`) with HTTP 200** usually means the ID is missing its `USGS-` prefix or the site does not measure that parameter. It is not a server error.
2. **You can get several rows for one site and parameter.** Old, retired sensors keep their last value. For example water temperature at `USGS-01646500` returned five rows: one current (2026-12-14) and four from 2019. Sort by `time` and take the newest, and say which one you used.
3. **A gauge can be stale.** `USGS-01648000` (Rock Creek at Sherrill Drive, DC) returned a discharge from 2026-03-19, months old. Compare `time` with the current time. If it is old, report the value together with its date and say the gauge is not currently reporting. Do not present it as "current".
4. **Do not use ISO durations in `datetime`.** The docs say `datetime=P7D` works, but on December 13, 2026 the live API answered HTTP 400 "Unknown string format: P7D" (same for `PT6H`). Use an explicit interval.
5. **Features are not sorted by time.** Never assume the first feature is the newest.

## Recent history (last few hours)

Use the `continuous` collection with an explicit open-ended interval:

```
GET /collections/continuous/items?f=json&skipGeometry=true&limit=1000
    &monitoring_location_id=USGS-01646500&parameter_code=00060
    &datetime=2026-12-13T12:00:00Z/..
```

One feature per reading. At `USGS-01646500` readings are 5 minutes apart (73 readings for a six-hour window including both ends). `continuous` rejects windows longer than 1100 days. Sort with `sortby=time` (oldest first) or `sortby=-time` (newest first). Sorting on `time` works. Do not sort on `value` (see usgs-annual-peaks).

## Worked example (live, December 13, 2026)

Question: "What is the flow of the Potomac at Little Falls, and how does it compare with Point of Rocks upstream?" Site numbers are 01646500 and 01638500.

```
GET /collections/latest-continuous/items?f=json&skipGeometry=true
    &monitoring_location_id=USGS-01646500,USGS-01638500&parameter_code=00060
```

Returned (trimmed):
- `USGS-01646500`, 00060, time 2026-12-14T00:50:00+00:00, value "7740", ft^3/s, Provisional
- `USGS-01638500`, 00060, time 2026-12-14T00:55:00+00:00, value "6760", ft^3/s, Provisional

Answer: "Potomac River near Washington DC (Little Falls) was 7,740 cubic feet per second at 7:50 PM EST on December 13, 2026 (provisional). Upstream at Point of Rocks it was 6,760 ft³/s five minutes later. The Little Falls flow was about 980 ft³/s higher."
