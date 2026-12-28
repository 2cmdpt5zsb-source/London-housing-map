# London housing map: handover notes

Live site: https://2cmdpt5zsb-source.github.io/London-housing-map/ (GitHub Pages, `main` branch, repository root).

Explain choices in plain English, test before pushing, and never merge or publish without the owner's approval.

## How the site is built

- The live site is one self-contained file, `index.html` (about 3.8 MB). Leaflet, the styles and all data are inlined, so it works on any browser with no build step on the server.
- `src/index.html` is the source page. It loads `areas.json`, `points.json` and `sales.json` from the same folder.
- `build/mkstandalone.py` inlines Leaflet and the three JSON files into the single live `index.html`.
- There is no framework. State lives in one `state` object, saved to `localStorage` under `lhm-state-v2` and shared through a `?s=` link.

To change the page: edit `src/index.html`, run `build/mkstandalone.py`, run `build/stress.py`, copy the output to the root `index.html`, commit.

## Paths need changing first

Every script was written in a temporary cloud workspace and has hard-coded paths:

- `/home/claude/london-housing-map/` is `src/` here.
- `/home/claude/data/` is `build/intermediate/` here.
- `/home/claude/data/raw/` held the raw downloads. They are not in this repository (too large). See the sources below.
- `/home/claude/github/index.html` is the standalone output.
- `/home/claude/vendor/package/dist/` held Leaflet 1.9.4 (`npm pack leaflet@1.9.4`).

Replace these with repository-relative paths before running anything.

## Data pipeline

`build/build.py` produces `areas.json` and `points.json`. It reads the raw downloads plus the files in `build/intermediate/`.

| Script | Produces |
|---|---|
| `ppfilter.py` | `pp_YYYY.csv`: Land Registry rows for London and Essex postcode areas |
| `ppaddr.py` | `sales.json`: recent sales with address and tenure |
| `schools.py`, `nurseries.py`, `geocode.py` | `schools_geo.json`, `nurs_geo.json` |
| `fsa.py`, `sup.py` | `sup_geo.json`: main supermarket chains |
| `commute.py` | `commute.json`: TfL journey times, 266 districts to 10 hubs, peak and off-peak |
| `env.py` | `env.json`, `env_hex.json`: flood, air, noise, crime |
| `bedtype.py` | `bedtype.json`: median price by bedrooms and property type |
| `build.py` | `areas.json`, `points.json` |
| `mkstandalone.py` | the single-file site |
| `stress.py` | the test suite (Playwright with Chrome) |

### Steps with no saved script

These files in `build/intermediate/` were made with one-off code that was not kept. The method is described so they can be rebuilt:

- `sqm.json`: price per square metre, floor areas and bedroom estimates from the house-price-per-square-metre dataset, 2023 and 2024 sales. Rules: rooms at least 1, floor area 15 to 600 m², price per m² £500 to £50,000, bedrooms = rooms minus 1, capped at 4 and floored at 1. `bedtype.py` uses the same rules and reproduces 932 of 970 figures exactly; the rest differ by one sale.
- `energy.json`: yearly energy estimate from the median energy rating and floor area. `ECF = (100 − SAP) / 13.95`, or `10 ** ((117 − SAP) / 121)` when SAP is under 51.2. `£/yr = ECF × (area + 45) / 0.42 × (10.96 / 3.48) + 308`.
- `zones.json`: fare zone = median zone of the three stations nearest the district centre.
- `ctax.json`: council tax bands A to H, 2026-27, from the London Datastore.

## Rules the figures follow

- Prices: resales only, full market value, types D, S, T, F. Years run 1 October to 30 September. Latest year ends 30 September 2026.
- Like-for-like change: type-weighted change in medians, needing 20 sales per type in both years and 60% coverage.
- Small samples (under 30 sales) are flagged, never hidden silently.
- Commute limits allow a fifth of leeway, rounded up to 5 minutes. The user can turn this off.
- "Another station" journeys are fetched from the TfL API in the visitor's browser and cached in `localStorage` under `lhm-live-v1`. They are not in the data files.
- Rent "Any" means any whole home from a studio up.

## Sources

| Data | Source | Period |
|---|---|---|
| Sale prices | HM Land Registry Price Paid Data | 2015 to Sept 2026, file of 27 Nov 2026 |
| Rents | ONS private rental market statistics, London | Apr 2025 to Mar 2026 |
| Floor area, bedrooms, energy rating | House price per square metre dataset (London Datastore) | 2023 and 2024 sales |
| Schools, nurseries | Ofsted | as at 31 Aug 2026 |
| Supermarkets | FSA food hygiene ratings API | Dec 2026 |
| Stations, journeys | TfL StopPoint and Journey Planner APIs | Tuesday 12 Jan 2027 timetable |
| Bus stops | NaPTAN, area 490 | Dec 2026 |
| Parks | ONS access to public green space, LSOA tables | latest edition |
| Flood, air, noise | GLA Green Infrastructure Framework hex grid | latest edition |
| Crime | Met Police LSOA crime | May 2025 to Apr 2026, mid-2014 populations |
| Council tax | London Datastore | 2026-27 |
| Boundaries | radoi90/housequest-data, missinglink/uk-postcode-polygons | |

Licences have not been formally recorded. Check each one before adding `data/SOURCES.md`, which the commuter belt brief requires.

## Known gaps

- No gyms. No routed walking times (walk minutes are estimated from straight-line distance). No service frequency.
- Postcode sectors appear as a table, not as map shapes.
- Crime rates use 2014 resident numbers.
- Untested by the builder: Safari, a real phone, Rightmove links for multi-word boroughs.

## Next piece of work

`docs/commuter-belt-brief.md` is the owner's brief for a commuter belt version. Status on 28 December 2026:

- Nothing built. Step 1 (inspect and plan) is not yet reported.
- Blocker: rail timetable and fares data. New sign-ups to the National Rail Data Portal are closed; the owner was directed to the Rail Data Marketplace (raildata.org.uk). Whether fares are available there for free is not confirmed.
- Transitland has a GTFS copy of the national rail timetable (feed `f-uk~rail`) but downloads need a paid plan.
- Journey planner websites must not be scraped: their terms forbid it.
- TfL Journey Planner returned no journey from Petersfield in one test, so it does not appear to cover the belt.

## Testing

`build/stress.py` checks: the guided search, 300 random searches against an independent restatement of the filter rules, every suggested relaxation delivering the count it promises, all-in monthly cost recomputed for every district, two-person scoring, random use at desktop and phone widths, share-link round trip, old saved settings, and the standalone file. It must print `ALL PASSED` before any push.
