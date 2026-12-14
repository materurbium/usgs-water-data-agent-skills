# What I saw in the live API (December 13 to 14, 2026)

Every claim in the skills has a matching check in harness/verify_claims.py. Run it again any time: python -m harness.verify_claims. The output of my run is in results/live-claim-check.txt.

Base URL: https://api.waterdata.usgs.gov/ogcapi/v1. No key was used. Examples use the Potomac River at Little Falls (USGS-01646500).

## Things that differ from the documentation

- Durations in datetime. The Getting Started page says datetime=P7D returns the last seven days and that any ISO 8601 duration works. On latest-continuous, continuous and daily, P7D and PT6H returned HTTP 400 "Unknown string format". Explicit intervals such as 2026-12-10T00:00:00Z/.. worked. This may be fixed later. The check will start failing if it is.
- One example on that page calls parameter code 00065 "stream discharge". The parameter-codes collection says 00065 is Gage height and 00060 is Discharge.
- The migration guide says continuous allows three years per query. The live error says "limit to 1100 day(s) or less".
- The docs describe a section called "How can I query for multiple monitoring locations..." that is listed on the migration page but has no text yet. Comma-separated lists do work (monitoring_location_id=USGS-01646500,USGS-01638500, and parameter_code=00060,00065).

## Silent failures (HTTP 200, no rows)

- monitoring_location_id=01646500 (no USGS- prefix).
- state_code=VA (it is a FIPS number: 51).
- CQL LIKE with lowercase text when the stored name is uppercase.
- statistic_id=00001 (max) for discharge at a site that only has the daily mean.
- An old retired sensor can also make a lookup return extra old rows (water temperature at 01646500 returned 5 rows, 4 from 2019).

## Loud failures (the API tells you)

- limit above 50000: 400 "Limit of 50000 exceeded".
- ILIKE: 400 "Bad CQL text".
- datetime on peaks: 400 "datetime query not supported".
- Bad api_key: 403 API_KEY_INVALID.
- continuous over 1100 days: 400 "time envelope is too large".

## Data behavior

- Page size defaults to 10. next link appears when more rows exist.
- Row order is not by date. sortby=time and sortby=-time work.
- sortby on value sorts as text, because value is a string. peaks sorted by -value put 97600 ahead of 484000.
- Missing daily values are null. The old service used -999999. Example: 2026-11-07 at 01646500 (I compared the old and new services for November 1 to 10, 2026 and the numbers matched except for this marker).
- peaks has one row per water year per parameter. Water year 1943 starts 1942-10-01, and the peak for water year 1943 was on 1942-10-17.
- Metadata "end" for a series can be many hours behind the real latest reading (combined-metadata said 15:50 UTC while latest-continuous had 01:20 UTC the next day).
- A gauge can be stale. Rock Creek at Sherrill Drive (USGS-01648000) last reported discharge on 2026-03-19.

## What I did not verify

- The exact rate limit without a key. I did not try to hit it.
- Whether any of the above stays the same after USGS updates the service. The date stamp on every example is the reason.
- Data other than streamflow, gage height, temperature, daily values and peaks. I did not test field measurements, groundwater, water quality or the statistics API.
