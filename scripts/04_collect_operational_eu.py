"""Operational data centres: GB (imported from UK v1 bundle) + 15 continental EU countries.

Sources (cached in data/raw/, delete a cache file to re-fetch):
  - UK v1 bundle: uk_dc_dashboard.json -> operational_sites (102 sites, VOA fields preserved)
  - PeeringDB  https://www.peeringdb.com/api/fac?country=<CC>&depth=0  (anonymous throttle: ~1 burst then 59 min lock)
  - DataCenterDispatch  https://www.map.datacenterdispatch.org/regions/<slug>.html (MW, operator, city, PDB id, JSON-LD geo)
  - MapOfDataCenters  https://mapofdatacenters.com/country/<slug>/ (Operating rows + Power MW); detail pages
    (data/raw/mapofdc_detail/) supply JSON-LD lat/lon so Operating rows can be geo-deduped (0.5 km) and added

Filter: drop '(closed)' and exchange-only records; keep lat/lon inside Europe box. No size/operator gate:
all geocoded PeeringDB + DCD + MapOfDC Operating facilities are kept. Flag mw_threshold_pass = mw>=5 (flag only).
Outputs: data/tidy/eu_operational_sites.json, data/tidy/eu_operational_clusters.json
"""
import json, re, subprocess, sys
from collections import Counter, defaultdict
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW, TIDY = ROOT / "data/raw", ROOT / "data/tidy"
TIDY.mkdir(parents=True, exist_ok=True)
UK_BUNDLE = Path("/home/parth/analysis-projects/projects/Slough datacentre/uk_opposition_map/site/data/uk_dc_dashboard.json")

COUNTRIES = {  # code -> (name, dispatch/mapofdc slug); Europe v2 continental core (GB via UK v1 passthrough)
    "IE": ("Ireland", "ireland"), "NL": ("Netherlands", "netherlands"), "DE": ("Germany", "germany"),
    "FR": ("France", "france"), "ES": ("Spain", "spain"), "FI": ("Finland", "finland"), "DK": ("Denmark", "denmark"),
}
MIN_MW = 5.0
DEDUPE_KM = 0.5
HUB_CITY_RE = re.compile(r"frankfurt|berlin|munich|m.nchen|hamburg|d.sseldorf|paris|marseille|lyon|strasbourg|"
                         r"bordeaux|toulouse", re.I)
MAJOR_OPS = re.compile(r"equinix|digital realty|ntt|global switch|interxion|telehouse|cyrusone|iron mountain|data4|"
                       r"atnorth|verne|green mountain|microsoft|google|amazon|aws|meta|oracle|stack infra|vantage|"
                       r"nscale|nebius|kao data|pure dc|colt|centersquare|virtus|start campus|ark data|sigma|"
                       r"northern data|ovh|hetzner|leaseweb|stackpath|telecity|maincubes|noris", re.I)

# Hub centres (lat, lon, radius km). Nearest centre within radius wins.
HUBS = {
    "London / Slough": (51.51, -0.25, 40), "Frankfurt / Rhein-Main": (50.11, 8.68, 40),
    "Amsterdam / North Holland": (52.37, 4.90, 40), "Paris / Île-de-France": (48.86, 2.35, 45),
    "Dublin": (53.35, -6.26, 30), "Madrid": (40.42, -3.70, 35), "Milan / Lombardy": (45.46, 9.19, 45),
    "Stockholm": (59.33, 18.07, 35), "Warsaw": (52.23, 21.01, 30), "Zurich": (47.38, 8.54, 35),
    "Marseille": (43.30, 5.37, 30), "Helsinki": (60.17, 24.94, 30), "Oslo": (59.91, 10.75, 30),
    "Brussels": (50.85, 4.35, 30), "Vienna": (48.21, 16.37, 30), "Lisbon": (38.72, -9.14, 30),
    "Munich": (48.14, 11.58, 30), "Berlin": (52.52, 13.40, 30), "Copenhagen": (55.68, 12.57, 30),
    "Newport / Cardiff": (51.55, -3.04, 30), "Manchester": (53.48, -2.24, 30),
}
EU_BOX = lambda la, lo: la is not None and lo is not None and 34 <= la <= 72 and -12 <= lo <= 35


def get_text(url, cache):
    if not cache.exists() or cache.stat().st_size == 0:
        subprocess.run(["curl", "-sL", "-m", "60", url, "-o", str(cache)], check=False)
    return cache.read_text(errors="ignore")


def strip(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", s)).replace("&amp;", "&").strip()


def mw_num(txt):
    m = re.search(r"([\d,]*\.?\d+)", txt or "")
    return float(m.group(1).replace(",", "")) if m else None


def haversine(a, b):
    la1, lo1, la2, lo2 = map(radians, [a[0], a[1], b[0], b[1]])
    d = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(d))


def hub_of(lat, lon):
    best, bd = "", 1e9
    for name, (hl, ho, r) in HUBS.items():
        d = haversine((lat, lon), (hl, ho))
        if d <= r and d < bd:
            best, bd = name, d
    return best


def fetch_pdb(cc):
    cache = RAW / f"peeringdb_{cc}.json"
    if not cache.exists():
        subprocess.run(["curl", "-sL", "-m", "60", f"https://www.peeringdb.com/api/fac?country={cc}&depth=0", "-o", str(cache)])
    try:
        raw = json.loads(cache.read_text())
    except (json.JSONDecodeError, FileNotFoundError):
        raw = {}
    if "data" not in raw:
        cache.unlink(missing_ok=True)
        return None
    return {f["id"]: f for f in raw["data"] if f.get("country") == cc and f.get("status") == "ok"}


def parse_dispatch(cc):
    html = get_text(f"https://www.map.datacenterdispatch.org/regions/{COUNTRIES[cc][1]}.html", RAW / f"dispatch_{cc}.html")
    geo = {}
    for block in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        try:
            obj = json.loads(block)
            for node in obj.get("@graph", [obj]):
                for it in node.get("itemListElement", []):
                    p = it.get("item", {}); g = p.get("geo")
                    if g:
                        geo[p.get("name", "")] = (float(g["latitude"]), float(g["longitude"]))
        except (json.JSONDecodeError, KeyError, TypeError):
            pass
    out = []
    for table in re.findall(r"<table.*?</table>", html, re.S):
        heads = [strip(h).lower() for h in re.findall(r"<th[^>]*>(.*?)</th>", table, re.S)]
        if "mw" not in heads:
            continue
        ix = {k: heads.index(k) for k in ("name", "operator", "city", "mw", "type")}
        for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table, re.S):
            cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
            if len(cells) < len(heads):
                continue
            pid = re.search(r"#peeringdb/(\d+)", cells[ix["name"]]); name = strip(cells[ix["name"]])
            out.append(dict(name=name, pdb_id=int(pid.group(1)) if pid else None, operator=strip(cells[ix["operator"]]),
                            city=strip(cells[ix["city"]]), net_count=None, mw=mw_num(strip(cells[ix["mw"]])),
                            dtype=strip(cells[ix["type"]]), geo=geo.get(name)))
    return out


def parse_mapofdc(cc):
    html = get_text(f"https://mapofdatacenters.com/country/{COUNTRIES[cc][1]}/", RAW / f"mapofdc_{cc}.html")
    rows = []
    for row in re.findall(r"<tr>(.*?)</tr>", html, re.S):
        if "Operating" not in row:
            continue
        cells = re.findall(r"<td[^>]*>(.*?)</td>", row, re.S)
        if len(cells) < 5:
            continue
        href = re.search(r'href="([^"]+)"', cells[0])
        rows.append(dict(name=strip(cells[0]), city=strip(cells[1]), operator=strip(cells[2]),
                         mw=mw_num(strip(cells[4])), href=href.group(1) if href else None))
    return rows


def mapofdc_geo(href):
    if not href:
        return None, None
    slug = href.strip("/").split("/")[-1]
    cache = RAW / "mapofdc_detail" / f"{slug}.html"
    cache.parent.mkdir(parents=True, exist_ok=True)
    url = href if href.startswith("http") else "https://mapofdatacenters.com" + href
    html = get_text(url, cache)
    m = re.search(r'"latitude":\s*([-\d.]+),\s*"longitude":\s*([-\d.]+)', html)
    return (float(m.group(1)), float(m.group(2))) if m else (None, None)


def norm(s):
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


def map_mw(map_op, name):
    key = norm(name)
    for k, v in map_op.items():
        if len(k) >= 8 and (k in key or key in k) and v:
            return v
    return None


def operational(f):
    # 1B: keep mw >= 5; unknown mw kept only for major operators or 5+ IX/networks; drop confirmed < 5 MW
    if f["mw"] is not None:
        return f["mw"] >= MIN_MW
    return bool(f.get("major_operator") or (f.get("net_count") or 0) >= 5)


def build_eu_country(cc):
    pdb = fetch_pdb(cc)
    disp = parse_dispatch(cc)
    map_op = parse_mapofdc(cc)
    pdb_status = "ok" if pdb is not None else "THROTTLED (skipped; rerun after lock clears)"
    pdb = pdb or {}
    dispatch_pids = {d["pdb_id"] for d in disp if d["pdb_id"] is not None}
    facs = {}
    for d in disp:
        key = d["pdb_id"] if d["pdb_id"] is not None else f"dispatch:{d['name']}"
        p = pdb.get(d["pdb_id"], {}) if d["pdb_id"] is not None else {}
        lat = p.get("latitude") or (d["geo"][0] if d["geo"] else None)
        lon = p.get("longitude") or (d["geo"][1] if d["geo"] else None)
        facs[key] = dict(name=d["name"], operator=d["operator"] or p.get("org_name", ""), city=d["city"] or p.get("city", ""),
                         lat=lat, lon=lon, mw=d["mw"], mw_source="DataCenterDispatch" if d["mw"] else "",
                         pdb_id=d["pdb_id"], net_count=p.get("net_count"), website=p.get("website", ""), dtype=d["dtype"],
                         sources=["dispatch"] + (["peeringdb"] if p else []))
    for pid, p in pdb.items():
        if pid in dispatch_pids:
            continue
        facs[pid] = dict(name=p["name"], operator=p.get("org_name", ""), city=p.get("city", ""),
                         lat=p.get("latitude"), lon=p.get("longitude"), mw=None, mw_source="", pdb_id=pid,
                         net_count=p.get("net_count"), website=p.get("website", ""), dtype="", sources=["peeringdb"])
    pdb_pts = [(f["lat"], f["lon"]) for f in facs.values() if f["pdb_id"] is not None and f["lat"] is not None]
    for key in [k for k, f in facs.items() if f["pdb_id"] is None and k.startswith("dispatch:") and f["lat"] is not None]:
        if any(haversine((facs[key]["lat"], facs[key]["lon"]), p) <= DEDUPE_KM for p in pdb_pts):
            del facs[key]
    map_rows = parse_mapofdc(cc)
    map_op = {norm(r["name"]): r["mw"] for r in map_rows}
    for f in facs.values():
        if f["mw"] is None:
            m = map_mw(map_op, f["name"])
            if m:
                f["mw"], f["mw_source"] = m, "MapOfDataCenters"
    # MapOfDC Operating rows not already matched by name: geocode via detail page, add unless within 0.5 km of an existing site
    placed = [(f["lat"], f["lon"]) for f in facs.values() if f["lat"] is not None]
    names = [norm(f["name"]) for f in facs.values()]
    added = dup = unplaced = 0
    for r in map_rows:
        k = norm(r["name"])
        if len(k) >= 8 and any(k in n or n in k for n in names):
            continue
        lat, lon = mapofdc_geo(r["href"])
        if not EU_BOX(lat, lon):
            unplaced += 1
            continue
        if any(haversine((lat, lon), p) <= DEDUPE_KM for p in placed):
            dup += 1
            continue
        key = f"mapofdc:{r['href']}"
        facs[key] = dict(name=r["name"], operator=r["operator"], city=r["city"], lat=lat, lon=lon,
                         mw=r["mw"], mw_source="MapOfDataCenters" if r["mw"] else "", pdb_id=None,
                         net_count=None, website="", dtype="", sources=["mapofdc"])
        placed.append((lat, lon)); names.append(k); added += 1
    print(cc, "mapofdc rows", len(map_rows), "added", added, "dup<0.5km", dup, "no-geo/outside", unplaced, flush=True)
    kept = []
    for f in facs.values():
        if f["lat"] is None and f["lon"] is None:
            continue
        if re.search(r"\(closed\)", f["name"], re.I):
            continue
        if re.search(r"\bIX\b|internet exchange", f["name"], re.I) and not f["mw"]:
            continue
        if not EU_BOX(f["lat"], f["lon"]):
            continue
        f.update(country_code=cc, country=COUNTRIES[cc][0], hub=hub_of(f["lat"], f["lon"]),
                 mw_threshold_pass=f["mw"] is not None and f["mw"] >= MIN_MW, pdb_status=pdb_status,
                 major_operator=bool(MAJOR_OPS.search(f["operator"] or "")), throttle_fallback=False)
        if not operational(f):
            continue
        kept.append(f)
    return kept, pdb_status, len(disp), len(pdb)


def gb_from_uk():
    uk = json.loads(UK_BUNDLE.read_text())["operational_sites"]
    out = []
    for s in uk:
        if s.get("mw") is not None and s["mw"] < MIN_MW:  # symmetric 1B: drop confirmed < 5 MW
            continue
        r = dict(s)
        r.update(country_code="GB", country="United Kingdom", source="uk_v1_bundle",
                 mw_threshold_pass=s.get("mw") is not None and s["mw"] >= MIN_MW,
                 uk_hub=s.get("hub", ""), hub=hub_of(s["lat"], s["lon"]), major_operator=bool(MAJOR_OPS.search(s.get("operator") or "")))
        out.append(r)
    return out


def main():
    sites = gb_from_uk()
    stats = {"GB": len(sites)}
    status = {}
    for cc in COUNTRIES:
        kept, st, nd, npdb = build_eu_country(cc)
        status[cc] = dict(peeringdb=st, dispatch_rows=nd, peeringdb_rows=npdb)
        stats[cc] = len(kept)
        sites += kept
        print(cc, len(kept), st, nd, npdb, flush=True)
    for s in sites:
        s.setdefault("source", "scraped")
        s.setdefault("net_count", None)
    for i, s in enumerate(sites):
        s["id"] = s.get("id") or f"{s['country_code']}-{i:04d}"
    for s in sites:
        s["cluster_key"] = s["hub"] or f"{s['country']} (other)"
    (TIDY / "eu_operational_sites.json").write_text(json.dumps(dict(
        counts_by_country=stats, total=len(sites), source_status=status, sites=sites), indent=1, ensure_ascii=False))

    clusters = defaultdict(list)
    for s in sites:
        clusters[s["cluster_key"]].append(s)
    out = []
    for hub, items in sorted(clusters.items(), key=lambda kv: -len(kv[1])):
        mws = [i["mw"] for i in items if i.get("mw")]
        centre = HUBS.get(hub)
        out.append(dict(hub=hub, country_codes=sorted({i["country_code"] for i in items}),
                        lat=centre[0] if centre else None, lon=centre[1] if centre else None,
                        facility_count=len(items), facility_count_mw_pass=sum(bool(i["mw_threshold_pass"]) for i in items),
                        disclosed_mw_facilities=len(mws), disclosed_mw_total=round(sum(mws), 1),
                        operators=sorted({i["operator"] for i in items if i["operator"]})))
    (TIDY / "eu_operational_clusters.json").write_text(json.dumps(out, indent=1, ensure_ascii=False))
    print("TOTAL", len(sites), "| clusters", len(out))


if __name__ == "__main__":
    main()
