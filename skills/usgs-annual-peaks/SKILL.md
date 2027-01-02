---
name: usgs-annual-peaks
description: Look up annual peak streamflow or peak gage height (flood records) for a USGS stream gauge from the USGS Water Data OGC API at api.waterdata.usgs.gov. Handles water years, mixed parameters, string values and ranking. Use for questions like "what was the biggest flood on record" or "what was the peak flow in water year 1943".
---

# Annual peaks at a USGS gauge

Base URL: `https://api.waterdata.usgs.gov/ogcapi/v1`. Collection: `peaks`. It has one row per year for the highest instantaneous reading, from the station's peak-flow record. You need the full ID (`USGS-01646500`, not `01646500`). A bare number does not return an error: it returns HTTP 200 with zero rows. If you get no rows for a site you know exists, add the prefix. See usgs-find-monitoring-location.

## The call

```
GET /collections/peaks/items?f=json&skipGeometry=true&limit=1000
    &monitoring_location_id=USGS-01646500
    &parameter_code=00060
```

Fields in each feature's `properties`: `time` (date of the peak, `"1936-03-19"`), `water_year` (integer), `year`, `month`, `day`, `time_of_day` (often null), `value` (string), `unit_of_measure` (`ft^3/s`), `qualifier` (list like `["REVISED"]` or null), `parameter_code`, `peak_since`.

## Gotchas

1. **Water year is not calendar year.** A water year runs October 1 to September 30 and is named for the year it ends in. Water year 1943 began on 1942-10-01. At `USGS-01646500` the water year 1943 peak happened on **1942-10-17**. If the question says "water year", filter on `water_year` (`&water_year=1943`). If it says "calendar year" or "in 1942", use the date in `time`.
2. **Discharge and gage height come back as separate rows.** Without `parameter_code` you get both mixed (192 rows instead of 96 at this site). Always set `parameter_code`: `00060` = peak discharge in cubic feet per second, `00065` = peak gage height in feet.
3. **Never use `sortby=-value` to find the biggest.** `value` is text, so it sorts as text: "97600" comes before "484000". At `USGS-01646500`, `sortby=-value&limit=1` returned 97,600 cfs. The true maximum is 484,000 cfs. Fetch all rows with a big `limit` and take the max in code after converting to numbers.
4. **Default page is 10 rows.** There are 96 discharge rows at this station. Set `limit=1000` or follow the `next` link.
5. **Rows come back unsorted.** Sort by `water_year` or `time` yourself.
6. **`datetime` is not supported on `peaks`.** It returns HTTP 400 "datetime query not supported". Filter with `water_year`, or fetch everything and filter by `time` in code.
7. **Peaks are instantaneous peaks.** They are not the same as the highest daily mean in the `daily` collection. Say which one you are reporting.
8. **Qualifiers matter.** A row can be `REVISED`, `ESTIMATED`, `HISTORIC` and so on. Mention an estimated or revised peak when it is the answer.
9. **The current water year is not final.** A peak for the running year can still be beaten.

## Worked example (live, December 13, 2026)

Question: "What is the biggest flood on record at the Potomac at Little Falls (01646500), and what was the peak in water year 1943?"

1. `GET .../peaks/items?f=json&skipGeometry=true&limit=1000&monitoring_location_id=USGS-01646500&parameter_code=00060` returns 96 rows (1931 to 2026).
2. Convert `value` to numbers and take the max: **484,000 ft³/s on 1936-03-19** (water year 1936). The next largest is 447,000 ft³/s on 1942-10-17, which belongs to water year 1943.
3. For water year 1943, add `&water_year=1943`. One row: 447,000 ft³/s on 1942-10-17.

Answer: "The largest annual peak on record is 484,000 cubic feet per second on March 19, 1936. For water year 1943 (October 1942 to September 1943) the peak was 447,000 cubic feet per second on October 17, 1942."
