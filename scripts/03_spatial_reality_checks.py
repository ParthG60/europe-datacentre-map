"""Grid reality checks, water-stress lookup, and policy zones for 16 countries (GB + 15 EU/EEA).

Ember: the brief's yearly_full_release_long_format.csv URL is deprecated (Ember redirect notice);
this script uses files.ember-energy.org release_generation_yearly_global.csv (same long format).
Cache: /tmp/opencode/eu_dc/ember_yearly.csv (fallback URL used if the cache is missing).

Outputs: data/tidy/eu_country_grid_stats.json, data/tidy/eu_policy_zones.json
"""
import csv, json, math, subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIDY = ROOT / "data/tidy"
TIDY.mkdir(parents=True, exist_ok=True)
EMBER_CACHE = Path("/tmp/opencode/eu_dc/ember_yearly.csv")
EMBER_URLS = ["https://files.ember-energy.org/public-downloads/generation/outputs/release_generation_yearly_global.csv",
              "https://storage.googleapis.com/emb-prod-bkt-publicdata/public-downloads/yearly_full_release_long_format.csv"]
UK_BUNDLE = Path("/home/parth/analysis-projects/projects/Slough datacentre/uk_opposition_map/site/data/uk_dc_dashboard.json")

COUNTRIES = {  # ISO3 -> (ISO2, name); Europe v2 core 8 markets only
    "GBR": ("GB", "United Kingdom"), "DEU": ("DE", "Germany"), "FRA": ("FR", "France"), "IRL": ("IE", "Ireland"),
    "NLD": ("NL", "Netherlands"), "ESP": ("ES", "Spain"), "FIN": ("FI", "Finland"), "DNK": ("DK", "Denmark"),
}
CORE = {v[0] for v in COUNTRIES.values()}
# Cited DC share of national electricity (from brief; NOT re-verified in this run). None = not sourced.
DC_SHARE = {
    "IE": (21.0, "CSO Ireland 2024"), "NL": (5.1, "CBS / IEA"), "DK": (4.5, "IEA"), "DE": (3.5, "Borderstep / IEA"),
    "GB": (2.5, "NESO / IEA"), "FR": (2.2, "IEA"), "ES": (1.5, "IEA"), "FI": (2.5, "IEA"),
}
EU_AVG_DC_SHARE = (3.0, "IEA Electricity 2025")

# WRI Aqueduct 4.0 baseline water stress, coarse regional centres (approximate; per brief).
WATER_LEVELS = {"Extremely High (>80%)": 4, "High (40-80%)": 3, "Medium-High (20-40%)": 2, "Low (<10%)": 0}
WATER_REGIONS = [  # (country, region label, lat, lon, category)
    ("ES", "Madrid", 40.42, -3.70, "Extremely High (>80%)"),
    ("ES", "Aragon", 41.65, -0.88, "Extremely High (>80%)"),
    ("ES", "Castilla-La Mancha", 39.50, -3.00, "Extremely High (>80%)"),
    ("ES", "Andalusia", 37.40, -4.80, "Extremely High (>80%)"),
    ("ES", "Catalonia", 41.60, 1.60, "High (40-80%)"),
    ("IT", "Lombardy / Milan", 45.46, 9.19, "High (40-80%)"),
    ("IT", "Emilia-Romagna / Bologna", 44.50, 11.30, "High (40-80%)"),
    ("FR", "Provence / Marseille", 43.30, 5.37, "High (40-80%)"),
    ("BE", "Belgium (all regions)", 50.85, 4.35, "High (40-80%)"),
    ("GB", "South East England", 51.50, -0.60, "High (40-80%)"),
    ("GB", "London / Slough", 51.51, -0.25, "High (40-80%)"),
    ("GB", "North West England", 53.48, -2.24, "Medium-High (20-40%)"),
    ("GB", "Wales", 51.55, -3.20, "Low (<10%)"),
    ("GB", "Scotland", 55.86, -3.97, "Low (<10%)"),
    ("NL", "Amsterdam / North Holland", 52.37, 4.90, "Medium-High (20-40%)"),
    ("DE", "Frankfurt / Rhein-Main", 50.11, 8.68, "Medium-High (20-40%)"),
    ("DE", "Bavaria / Munich", 48.14, 11.58, "Medium-High (20-40%)"),
    ("DE", "Berlin / Brandenburg", 52.52, 13.40, "Medium-High (20-40%)"),
    ("FR", "Paris / Île-de-France", 48.86, 2.35, "Medium-High (20-40%)"),
    ("PL", "Warsaw / Mazovia", 52.23, 21.01, "Medium-High (20-40%)"),
    ("IE", "Ireland (all)", 53.35, -6.26, "Low (<10%)"),
    ("SE", "Stockholm / Sweden", 59.33, 18.07, "Low (<10%)"),
    ("NO", "Oslo / Norway", 59.91, 10.75, "Low (<10%)"),
    ("FI", "Helsinki / Finland", 60.17, 24.94, "Low (<10%)"),
    ("DK", "Copenhagen / Denmark", 55.68, 12.57, "Low (<10%)"),
    ("AT", "Vienna / Austria", 48.21, 16.37, "Low (<10%)"),
    ("CH", "Zurich / Switzerland", 47.38, 8.54, "Low (<10%)"),
    ("PT", "Lisbon / Portugal", 38.72, -9.14, "Medium-High (20-40%)"),
]
COUNTRY_WATER_DEFAULT = {"ES": "High (40-80%)", "IT": "High (40-80%)", "FR": "Medium-High (20-40%)",
                         "BE": "High (40-80%)", "GB": "High (40-80%)", "NL": "Medium-High (20-40%)",
                         "DE": "Medium-High (20-40%)", "PL": "Medium-High (20-40%)", "IE": "Low (<10%)",
                         "SE": "Low (<10%)", "NO": "Low (<10%)", "FI": "Low (<10%)", "DK": "Low (<10%)",
                         "AT": "Low (<10%)", "CH": "Low (<10%)", "PT": "Medium-High (20-40%)"}


def haversine_km(la1, lo1, la2, lo2):
    la1, lo1, la2, lo2 = map(math.radians, [la1, lo1, la2, lo2])
    d = math.sin((la2 - la1) / 2) ** 2 + math.cos(la1) * math.cos(la2) * math.sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * math.asin(math.sqrt(d))


def get_water_stress(country_code, lat=None, lon=None, where=None):
    """WRI Aqueduct 4.0 baseline water stress class for a location.
    Matches `where` (region label) first, then nearest regional centre in the same country (<=400 km),
    else country default. Coarse lookup: replace with Aqueduct raster extraction for production use."""
    if where:
        for cc, label, _, _, cat in WATER_REGIONS:
            if cc == country_code and label.lower() in where.lower():
                return cat
    if lat is not None and lon is not None:
        cands = [(haversine_km(lat, lon, r[2], r[3]), r[4]) for r in WATER_REGIONS
                 if r[0] == country_code and haversine_km(lat, lon, r[2], r[3]) <= 400]
        if cands:
            return min(cands)[1]
    return COUNTRY_WATER_DEFAULT.get(country_code, "Medium-High (20-40%)")


def load_ember():
    if not EMBER_CACHE.exists() or EMBER_CACHE.stat().st_size < 1_000_000:
        for url in EMBER_URLS:
            subprocess.run(["curl", "-sL", "-m", "300", url, "-o", str(EMBER_CACHE)])
            if EMBER_CACHE.exists() and EMBER_CACHE.stat().st_size > 1_000_000:
                break
    return list(csv.DictReader(open(EMBER_CACHE, encoding="utf-8")))


def grid_stats(rows):
    have = {(r["ISO 3 code"], r["Year"]) for r in rows if r["Electricity source"] == "Total generation"}
    year = max(int(y) for y in {yr for _, yr in have} if all((c, y) in have for c in COUNTRIES))
    idx = {}
    for r in rows:
        if r["ISO 3 code"] in COUNTRIES and r["Year"] == str(year):
            idx[(r["ISO 3 code"], r["Electricity source"])] = r
    out = []
    for iso3, (cc, name) in COUNTRIES.items():
        g = lambda src, f: idx[(iso3, src)][f] if (iso3, src) in idx and idx[(iso3, src)][f] != "" else None
        f = lambda v: round(float(v), 2) if v is not None else None
        dc, dc_src = DC_SHARE[cc]
        out.append(dict(country_code=cc, iso3=iso3, country_name=name, year=year,
                        grid_carbon_g_kwh=f(g("Total generation", "Emissions intensity (gCO2e/kWh)")),
                        clean_elec_pct=f(g("Clean", "Share of generation (%)")),
                        renewables_pct=f(g("Renewables", "Share of generation (%)")),
                        total_demand_twh=f(g("Demand", "Generation (TWh)")),
                        dc_elec_share_pct=dc, dc_elec_share_source=dc_src,
                        water_stress_default=get_water_stress(cc)))
    return year, out


def circle_polygon(lat, lon, r_km, n=64):
    ring = []
    for i in range(n + 1):
        b = 2 * math.pi * i / n
        dlat = r_km / 111.2 * math.cos(b)
        dlon = r_km / (111.2 * math.cos(math.radians(lat))) * math.sin(b)
        ring.append([round(lon + dlon, 5), round(lat + dlat, 5)])
    return ring


def policy_zones():
    zones = []
    for feat in json.loads(UK_BUNDLE.read_text())["aigz_zones"]["features"]:
        p = feat["properties"]
        ring = feat["geometry"]["coordinates"][0][0]
        lat, lon = p["label_lat"], p["label_lon"]
        r = max(haversine_km(lat, lon, c[1], c[0]) for c in ring)
        zones.append(dict(id=p["id"], name=p["name"], country_code="GB", type="pro_build", status=p["status"],
                          source="UK v1 AIGZ (GOV.UK-confirmed)", centre=[lat, lon], radius_km=round(r, 1),
                          geometry=dict(type="Polygon", coordinates=[circle_polygon(lat, lon, r)])))
    eu_pro = [  # EuroHPC AI Factories: approximate site coordinates (verify before publishing)
        ("bsc-barcelona", "Barcelona (BSC, MareNostrum AI)", "ES", 41.3887, 2.1133, 10),
        ("cineca-bologna", "Bologna (CINECA, Leonardo)", "IT", 44.4995, 11.2891, 10),
        ("hlrs-stuttgart", "Stuttgart (HLRS)", "DE", 48.7448, 9.1073, 10),
        ("lumi-kajaani", "Kajaani (LUMI, Finland)", "FI", 64.2228, 27.7400, 15),
        ("naiss-linkoping", "Linköping (NAISS, Sweden)", "SE", 58.4000, 15.6000, 10),
        ("meluxina-luxembourg", "Luxembourg (MeluXina, Bissen)", "LU", 49.7417, 6.0850, 10),
    ]
    for zid, name, cc, la, lo, r in eu_pro:
        zones.append(dict(id=zid, name=name, country_code=cc, type="pro_build", status="EuroHPC AI Factory",
                          source="EuroHPC JU (approx. site coords)", centre=[la, lo], radius_km=r,
                          geometry=dict(type="Polygon", coordinates=[circle_polygon(la, lo, r)])))
    morat = [  # Moratorium / planning constraint zones (brief-specified radii)
        ("dublin-eirgrid", "Dublin (EirGrid connection constraint)", "IE", 53.35, -6.26, 28),
        ("amsterdam-haarlemmermeer", "Amsterdam / Haarlemmermeer (municipal DC moratorium)", "NL", 52.31, 4.76, 24),
        ("frankfurt-rhein-main", "Frankfurt / Rhein-Main (regional DC zoning limits)", "DE", 50.05, 8.57, 22),
    ]
    for zid, name, cc, la, lo, r in morat:
        zones.append(dict(id=zid, name=name, country_code=cc, type="moratorium", status="Active grid / planning constraint",
                          source="Brief-specified; verify current policy text", centre=[la, lo], radius_km=r,
                          geometry=dict(type="Polygon", coordinates=[circle_polygon(la, lo, r)])))
    return zones


def main():
    rows = load_ember()
    year, stats = grid_stats(rows)
    (TIDY / "eu_country_grid_stats.json").write_text(json.dumps(dict(
        ember_year=year, ember_source="Ember yearly generation (global long format)",
        eu_avg_dc_elec_share=dict(value=EU_AVG_DC_SHARE[0], source=EU_AVG_DC_SHARE[1]),
        water_stress_levels=WATER_LEVELS, countries=stats), indent=1, ensure_ascii=False))
    zones = [z for z in policy_zones() if z["country_code"] in CORE]  # audit file only; not in the site bundle (Europe v2)
    (TIDY / "eu_policy_zones.json").write_text(json.dumps(dict(
        type="FeatureCollection", zones=len(zones),
        counts=dict(pro_build=sum(z["type"] == "pro_build" for z in zones), moratorium=sum(z["type"] == "moratorium" for z in zones)),
        features=[dict(type="Feature", properties={k: v for k, v in z.items() if k != "geometry"}, geometry=z["geometry"]) for z in zones]),
        indent=1, ensure_ascii=False))
    print("ember year", year)
    for s in stats:
        print(f"{s['country_code']}\t{s['grid_carbon_g_kwh']}\t{s['clean_elec_pct']}\t{s['renewables_pct']}\t{s['total_demand_twh']}\t{s['water_stress_default']}")
    print("zones", len(zones))


if __name__ == "__main__":
    main()
