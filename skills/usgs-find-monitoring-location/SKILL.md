---
name: usgs-find-monitoring-location
description: Find the right USGS monitoring location (stream gauge or other station) ID by name, state, county, or map box using the USGS Water Data OGC API at api.waterdata.usgs.gov, and check which stations actually have live data. Use before any other USGS water data lookup when you only have a place or station name, or when the user gives a bare 8-digit site number.
---

# Find a USGS monitoring location

Use the new USGS Water Data API: `https://api.waterdata.usgs.gov/ogcapi/v1`. Light use works with no key. USGS says heavier use gets HTTP 429 (too many requests); a free key from api.data.gov, sent as the `X-Api-Key` header or `api_key` parameter, raises the limit. On a 429, wait and retry slowly. USGS also asks automated tools not to crawl the `items` endpoints, so send deliberate, filtered queries and do not walk every page of a big collection. The older `waterservices.usgs.gov` is scheduled to be shut down on February 22, 2027 (USGS announcement), so do not build on it.

Every other collection (latest values, daily values, peaks) is keyed by **monitoring_location_id**. Get that ID right first.

## Rules that are easy to get wrong

1. **IDs have an agency prefix.** The ID is `USGS-01646500`, not `01646500`. A bare number does not return an error. It returns HTTP 200 with zero features. If you get an empty result for a site you know exists, add the prefix.
2. **State and county filters use codes or full names, not abbreviations.** `state_code` is the two-digit FIPS code (`51` = Virginia, `11` = DC, `24` = Maryland). `state_code=VA` also returns HTTP 200 with zero features. Or use `state_name=Virginia` (full name). `county_name` is the full name with the word "County" (`Arlington County`). `county_code` is a three-digit string (`013`).
3. **Name search is case-sensitive, mostly uppercase, and spelled the USGS way.** Station names are stored in capitals ("ROCK CREEK AT SHERRILL DRIVE WASHINGTON, DC"). Use a CQL filter with `LIKE` and uppercase text: `filter=monitoring_location_name LIKE '%ROCK CREEK%'` plus `filter-lang=cql-text`. Lowercase text returns zero rows. Spelling can differ from common usage: people write "Four Mile Run" but the station is "FOURMILE RUN AT ALEXANDRIA, VA". Use short fragments with a wildcard between them (`'%FOUR%MILE%'`) rather than the whole phrase. `ILIKE` is rejected with HTTP 400 "Bad CQL text".
4. **Default page size is 10.** Set `limit` (maximum 50000; above that the API returns 400 "Limit of 50000 exceeded"), or follow the `rel="next"` link until it is gone.
5. **A station existing does not mean it has data.** Many stations are wells, historical sites or discontinued gauges. A name often matches several stations on one river (for example three Fourmile Run stations in Arlington County; only one reports discharge today). Check the `combined-metadata` collection (below) before you choose.
6. **Do not use `end` in metadata as the exact latest reading time.** It only tells you if a series is still running. It can be hours behind the real latest value. For the real latest value use the `latest-continuous` collection (see the usgs-current-conditions skill).

## Recipes

Search by name inside a state:

```
GET /collections/monitoring-locations/items?f=json&skipGeometry=true&limit=50
    &filter=monitoring_location_name LIKE '%FOURMILE RUN%' AND state_name = 'Virginia'
    &filter-lang=cql-text
    &properties=id,monitoring_location_name,county_name,site_type_code
```

(URL-encode spaces and quotes if your client does not.) Useful fields: `id`, `monitoring_location_name`, `state_name`, `county_name`, `site_type_code` (`ST` = stream), `drainage_area` (square miles), `hydrologic_unit_code`.

Search by a map box (west,south,east,north in decimal degrees): `bbox=-77.15,38.93,-77.10,38.97`.

Check which stations in an area have a given kind of data, and whether it is still running:

```
GET /collections/combined-metadata/items?f=json&skipGeometry=true&limit=100
    &state_name=Virginia&county_name=Arlington County
    &parameter_code=00060&statistic_id=00011
    &properties=monitoring_location_id,monitoring_location_name,begin,end
```

`parameter_code=00060` is discharge (streamflow), `00065` is gage height, `00010` is water temperature. `statistic_id=00011` is "instantaneous", which is how continuous sensor data is recorded. Without `statistic_id` you also get daily, peak and field-measurement series. `data_type` tells them apart ("Continuous values", "Daily values", "Peaks", "Field measurements"). Treat a series as active if `end` is within the last few days.

## Worked example (live, December 13, 2026)

Question: which stations in Arlington County, Virginia are streamflow gauges that are currently reporting?

1. Ask `combined-metadata` as above with `parameter_code=00060&statistic_id=00011`.
2. Result: one row, `USGS-01652500` (FOURMILE RUN AT ALEXANDRIA, VA), `end` = 2026-12-13T15:50:00+00:00.
3. The other Fourmile Run stations (`USGS-01652370`, `USGS-01652507`) are in `monitoring-locations` but their discharge series ended decades ago, so they are not answers.

Final answer: `USGS-01652500`. Hand that exact ID, with prefix, to the next call.
