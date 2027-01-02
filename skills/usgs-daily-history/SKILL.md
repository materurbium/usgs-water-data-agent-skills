---
name: usgs-daily-history
description: Pull and summarize daily statistics (daily mean, minimum, maximum) for USGS stream gauges and other stations from the USGS Water Data OGC API at api.waterdata.usgs.gov. Handles date ranges, missing days, paging and unsorted results. Use for questions like "what was the average flow in November" or "how many days above X cfs".
---

# Daily values from the USGS Water Data API

Base URL: `https://api.waterdata.usgs.gov/ogcapi/v1`. Collection: `daily`. One feature per site, parameter, statistic and day. You need the full ID (`USGS-01646500`). A bare number does not return an error: it returns HTTP 200 with zero rows. If you get no rows for a site you know exists, add the prefix. See usgs-find-monitoring-location if you only have a name or a bare number.

## The call

```
GET /collections/daily/items?f=json&skipGeometry=true&limit=50000
    &monitoring_location_id=USGS-01646500
    &parameter_code=00060
    &statistic_id=00003
    &datetime=2026-11-01/2026-11-30
    &sortby=time
```

- **`statistic_id`**: 00003 = mean, 00001 = maximum, 00002 = minimum. If you leave it out you get every statistic the site has, mixed together, and totals will be wrong. Water temperature at `USGS-01646500` has all three (so three rows per day). Discharge at that site has only the daily mean (00003). Asking for 00001 returns HTTP 200 with no rows. That is not an error. It means that statistic does not exist there. Check what exists with the combined-metadata collection (see usgs-find-monitoring-location).
- **`datetime`**: a date range with a slash, both ends included: `2026-11-01/2026-11-30`. Open ends use `..` (`2026-12-01/..`, `../2026-01-01`). A single date (`2026-11-15`) returns just that day. The `time` in each feature is the calendar date as a plain string (`"2026-11-15"`), in the station's local day.
- **Do not use ISO durations** such as `P7D`. The documentation says they work, but on December 13, 2026 the live API returned HTTP 400 "Unknown string format: P7D". Compute the dates yourself.

## Gotchas

1. **Default page size is 10 rows.** A year of data silently looks like ten days. Either set `limit` (maximum 50000, otherwise 400 "Limit of 50000 exceeded"; a 6-year daily series is about 2,200 rows) or follow the `rel="next"` link until there is none. Always count what you got and compare with the number of days you asked for.
2. **Results are not in date order.** Without `sortby` the order looked arbitrary (a November request came back starting 2026-11-28, then 2026-11-27, then 2026-11-06). Add `sortby=time` (or `sortby=-time` for newest first) and still do not rely on position for "first" or "last".
3. **Missing days have `value: null`.** The old service used -999999. This one does not. Example: daily mean discharge at `USGS-01646500` on 2026-11-07 is `null`. Drop nulls before you average or take a max, and tell the user how many days were missing. Do not treat null as zero.
4. **`value` is a string.** Convert before you do math. Units are in `unit_of_measure` (`ft^3/s` for discharge).
5. **Recent days are provisional.** Check `approval_status` (`Approved` or `Provisional`) if the user cares.
6. **Do not sort on `value`.** Values are text, so "97600" sorts above "484000". Fetch the rows and take max or min in your own code.
7. A series can end or start in the middle of your range. A short result can mean the station did not exist or measure yet, so look at the first and last `time` you got.

## Worked example (live, December 13, 2026)

Question: "What was the average daily flow of the Potomac at Little Falls (site 01646500) in November 2026?"

1. Call as above with `datetime=2026-11-01/2026-11-30&sortby=time`. 30 rows come back, one has `value: null` (2026-11-07).
2. Convert the 29 other values to numbers. Their mean is 4040.7 cubic feet per second (minimum 1520, maximum 29,600).
3. Answer: "Mean of the daily mean flows for the 29 days with data in November 2026 was about 4,041 ft³/s. One day (November 7) had no value. All values are provisional."

If the user asks for the mean of daily means, say that is what you computed. The API does not provide a monthly mean here.
