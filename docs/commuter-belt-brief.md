# Task: add a commuter belt version to my London housing map

Live site: https://2cmdpt5zsb-source.github.io/London-housing-map/
You are working in my existing repository for this site.

## Goal
Extend the map beyond Greater London to places with a realistic rail
commute. Reuse the current design, filters, scoring and features.

## Rules
1. Work on a new branch and open a pull request. Never merge or publish
   without my approval.
2. The current London figures, rankings and links must not change.
3. Never invent or silently estimate data. Show "No data" if missing.
4. Do not scrape Google Maps, Citymapper, Rightmove, Zoopla or RingGo.
5. Keep passwords, keys and personal details out of the repository.
6. Check each dataset's licence. Record its link, period, licence and
   download date in `data/SOURCES.md`.
7. If a link fails or the data differs from this brief, stop and tell me.
8. Do not commit large raw downloads.

## Step 1: Inspect and plan
Report how the site is built, how data is processed, and what is
London-only. Give me a short plan, then WAIT for approval.

## Step 2: Choose areas by rule
Include a station if:
- it is in England, outside Greater London
- a normal Tuesday to Thursday train reaches a London terminus between
  07:00 and 09:30
- the train journey is 90 minutes or less, with at most one change,
  including waiting time

Then include postcode districts that contain a qualifying station, or
whose centre is within 10 km of one. Label the second group "Travel to
station needed". Include districts the current map omits for being mostly
outside Greater London, if they qualify. No district may appear twice.

Test: Petersfield to London Waterloo must be included.

Show me the station and district lists, plus stations between 85 and 95
minutes, then WAIT for approval.

## Step 3: Build one line first
Build only the Waterloo to Portsmouth line via Petersfield, as far as the
90-minute rule allows.

Add an area switch: London | Commuter belt | Both.
- London: exactly as now.
- Commuter belt: the same features for the new areas.
- Both: rank only on layers using the same source, period and method on
  both sides. Where London uses a London-only source, process the national
  source for London too and use it in this view only.
- Label journey times clearly, because the methods differ.

Add a maximum train time filter: 30, 45, 60, 75 or 90 minutes.

### Journey times
Door to door = travel to station + train + onward travel in London.
- Travel to station: estimated walk under 2 km, otherwise estimated drive.
  State the assumptions and allow time to park and reach the platform.
- Train: median morning peak time, not the fastest train of the day.
- Onward: TfL Journey Planner from the terminus to the destinations the
  map already offers, including time to change.
- Match the existing 08:45 and 13:00 arrivals.
- Show train time separately from door-to-door time.
- For each station show peak trains per hour, longest peak gap, last train
  home, and whether it is direct.

### Costs
- Use rail season tickets. Annual price = 40 x weekly price.
- Add onward TfL travel where needed. Never count it twice.
- Show station parking only where a checked price exists.
- If a required cost is missing, say so and leave the area out of the
  monthly cost ranking.

### Data notes
- Sale prices: same rules and year as London, ending 30 September 2026.
- Rents: outside London, label "local authority average". Never rank these
  against London postcode district rents.
- Price per square metre: check the non-commercial terms first.
- Crime: use the same months and population source on both sides.
- Keep the current small-sample warnings.

WAIT while I check this line.

## Step 4: Add "Compare with home"
Let the user choose any area as home. Every other area then shows the
difference in monthly cost, door-to-door time and yearly travel hours.

Yearly hours = one-way door-to-door minutes x 2 x office days per week
x working weeks / 60

Default to 3 office days and 46 weeks, both editable. Keep these choices
on the user's device, not in analytics or shared links. Show no cost
difference if either area's total is incomplete.

## Step 5: Add the other lines
Add one line at a time, using the same checks.

## Step 6: Test
- Confirm that London results are identical before and after.
- Check 10 new areas by hand against the source files. Show me the results.
- Check for missing or overlapping postcode outlines.
- Test costs, missing data, mobile, keyboard use and page speed.
- Update the About page with sources, dates, methods and limitations.

Open a pull request listing what works, what is missing and any
assumptions.

## Sources
- Sale prices: https://www.gov.uk/government/statistical-data-sets/price-paid-data-downloads
- Price per square metre: https://data.london.gov.uk/dataset/house-price-per-square-metre-in-england-and-wales-epo9w
- Rents: https://www.ons.gov.uk/economy/inflationandpriceindices/datasets/priceindexofprivaterentsukmonthlypricestatistics
- Council tax: https://www.gov.uk/government/statistical-data-sets/live-tables-on-council-tax
- Schools: https://www.gov.uk/government/statistics/state-funded-schools-inspections-and-outcomes-as-at-31-august-2026
- Nurseries: https://www.gov.uk/government/statistics/childcare-providers-and-inspections-as-at-31-august-2026
- Supermarkets: https://ratings.food.gov.uk/open-data/
- Parks: https://www.ons.gov.uk/economy/environmentalaccounts/datasets/accesstogardensandpublicgreenspaceingreatbritain
- Stations and bus stops: https://beta-naptan.dft.gov.uk/download
- Crime: https://data.police.uk/data/
- Flood risk: https://www.data.gov.uk/dataset/flood-risk-postcode-search-tool-data
- Road noise: https://www.data.gov.uk/dataset/38b1444f-47a0-42ca-a358-0d145fcf7d5c/road-noise-all-metrics-england-round-4
- Rail noise: https://data.gov.uk/dataset/6747d18d-b43e-4b0e-a45f-e8bc542d657c/rail-noise-all-metrics-england-round-4
- Air quality: https://uk-air.defra.gov.uk/data/modelling-data
- Rail timetable: https://www.raildeliverygroup.com/our-services/rail-data/timetable-data.html
- Rail fares guide: https://wiki.openraildata.com/index.php/Fares_Data
- Season ticket price check: https://www.nationalrail.co.uk/tickets-railcards-and-offers/ticket-types/season-ticket-calculator
- Postcode directory: https://ckan.publishing.service.gov.uk/dataset/1c1d4c8e-ca33-4159-8cb7-2ff44c302168
- Postcode outlines: https://github.com/missinglink/uk-postcode-polygons
- Local authority outlines: https://www.data.gov.uk/dataset/e2f256dc-9313-487b-8190-46b0da8c2798/local-authority-districts-december-2025-boundaries-uk-bgc

Use the newest edition of the rents dataset and postcode directory.

Start with Step 1 only.