# Europe Datacentre Buildout Tracker

Interactive map of announced and operational data centres, local tax capture, and community opposition across eight core European markets.

**Live:** https://parthgoyal.uk/europe-datacentre-map/

## What is mapped

- **Pipeline:** 435 announced schemes.
- **Operational:** 484 live facilities at 5 MW or more, or major hubs, across:
  - GB, DE, FR, IE, NL, ES, FI, DK
- **Opposition:** local campaigns and objections, tagged from news coverage. Translated where the source is not English.
- **Grid context:** national electricity mix and data-centre share of demand, plus water-stress baselines for each market.

## Local tax methodology

Local tax capture uses one council-aware method across all markets: statutory municipal property and business tax schedules, mapped to the council or municipality where each site sits. The GB rows were validated against audited local council bills.

Denmark is treated separately. Local value is captured in kind through district heating where it applies, not as a cash tax, and is shown as its own category.

Capacity is disclosed where stated. Otherwise it is an estimate from site footprint, operator, or project type. Jobs are developer claims.

## Data sources

- DataCentreWatch, DataCentreMap, MapOfDataCenters, DataCenterDispatch
- PeeringDB (facility records)
- Google News RSS (opposition coverage)
- Ember (national electricity mix, 2025)
- IEA and national statistics for data-centre electricity share (CSO Ireland 2024)
- WRI Aqueduct (water stress)
- UK Valuation Office Agency and UK Parliament petitions (GB rows)
- Statutory municipal tax schedules

## Repo layout

- `docs/`: the static site served by GitHub Pages (`main`, `/docs`).
- `docs/data/eu_dc_dashboard.json`: the bundle the site reads.
- `scripts/`: the Python pipeline (`01` to `07`), `refresh_all.py`, and `smoke_app.js`, a browser smoke test for the site.

The scripts read the GB slice from the sibling UK project (https://github.com/ParthG60/uk-datacentre-map) through hard-coded local paths. Edit those paths before re-running. Raw caches and logs are not committed.

## Running locally

Serve `docs/` with any static server:

    python3 -m http.server --directory docs 8000

Then open http://localhost:8000.

## Caveats

- Opposition tagging is based on news coverage and may miss local campaigns that were not reported.
- Footprint-implied capacity is an estimate, not a disclosed figure.
- Developer job claims are reported as claims.
