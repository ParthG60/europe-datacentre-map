"""Gate 1 deterministic audit on site/data/eu_dc_dashboard.json. Exits 1 if any hard invariant fails.

Hard : coords in Europe + every null-coord input logged | GB parity (164 / 102 / VOA 2026/27 = GBP 172.2m)
       | uncontested => no issues | contested EU => source_url + opposition quote
Soft : duplicate pipeline sites within 1.5 km (reported only)
"""
import json, re, sys
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data/tidy/eu_pipeline_raw.json"
B = ROOT / "site/data/eu_dc_dashboard.json"
EU_BOX = lambda la, lo: la is not None and lo is not None and 34 <= la <= 72 and -12 <= lo <= 35
GENERIC = {"data", "centre", "center", "datacenter", "datacentre", "the", "and", "group", "ltd", "gmbh", "inc"}

fails, warns = [], []


def check(name, ok, detail=""):
    print(f'[{"PASS" if ok else "FAIL"}] {name}' + (f" :: {detail}" if detail else ""))
    if not ok:
        fails.append(name)


def haversine_km(a, b):
    la1, lo1, la2, lo2 = map(radians, [a[0], a[1], b[0], b[1]])
    d = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(d))


def main():
    b = json.loads(B.read_text(encoding="utf-8"))
    sites, ops, drop = b["sites"], b["operational_sites"], b["dropped"]
    raw = json.loads(RAW.read_text(encoding="utf-8"))["sites"]
    null_raw = [s for s in raw if s.get("lat") is None or s.get("lon") is None]

    # 1. coordinates
    bad = [s for s in sites + ops if not EU_BOX(s.get("lat"), s.get("lon"))]
    check("1 coords: all bundle sites in Europe box", not bad, f"{len(bad)} bad of {len(sites) + len(ops)}")
    check("1b null-coord inputs all logged as dropped", len(null_raw) == len(drop),
          f"raw null={len(null_raw)} logged={len(drop)} ({', '.join(d['name'] or '?' for d in drop)})")

    # 2. GB parity
    gb_pipe = sum(s["country_code"] == "GB" for s in sites)
    gb_ops = sum(s["country_code"] == "GB" for s in ops)
    voa = next(r for r in b["uk_council_rates"]["rates_annual"] if r["fy"] == "2026/27")["gross_rates_gbp"]
    check("2a GB pipeline schemes = 164", gb_pipe == 164, str(gb_pipe))
    check("2b GB operational sites = 84 (1B filter: 18 confirmed < 5 MW dropped)", gb_ops == 84, str(gb_ops))
    check("2c VOA 2026/27 gross = GBP 172.2m", round(voa / 1e6, 1) == 172.2, f"GBP {voa / 1e6:.2f}m")

    # 3. uncontested => no issues
    bad3 = [s for s in sites if not s["contested"] and s["issues"]]
    check("3 uncontested sites carry no issue tags", not bad3, f"{len(bad3)} violations")

    # 4. contested EU => source_url + opposition quote
    eu_c = [s for s in sites if s["country_code"] != "GB" and s["contested"]]
    bad4 = [s["site_id"] for s in eu_c if not s.get("source_url") or not s.get("opposition_quotes")
            or not all(q.get("url") and q.get("quote") for q in s["opposition_quotes"])]
    check("4 contested EU sites have source_url + opposition quote", not bad4,
          f"{len(eu_c) - len(bad4)}/{len(eu_c)} ok" + (f"; bad: {bad4[:5]}" if bad4 else ""))

    # 4b. Europe v2 scope, bundle shape, benefit model, quote fields
    CORE = {"GB", "DE", "FR", "IE", "NL", "ES", "FI", "DK"}
    cs = {c["country_code"]: c for c in b["country_summary"]}
    check("4b-1 country_summary = 8 core markets", set(cs) == CORE, f"{sorted(cs)}")
    check("4b-2 all sites + operational sites within core 8", all(x["country_code"] in CORE for x in sites) and
          all(x["country_code"] in CORE for x in ops), "")
    check("4b-3 policy_zones removed from bundle", "policy_zones" not in b)
    mor = {k for k, c in cs.items() if c["moratorium_active"]}
    check("4b-4 moratorium_active only IE + NL, with note", mor == {"IE", "NL"} and all(cs[k]["moratorium_note"] for k in mor),
          f"active={sorted(mor)}")
    tl = next(t for t in b["taxonomy"] if t["id"] == "green_belt_countryside")["label"]
    check("4b-5 taxonomy green_belt label renamed", tl == "Land use / countryside / farmland", tl)
    keys = {"pipeline_gw", "contested_pct", "local_per_mw_usd_ppp", "gross_per_mw_usd_ppp", "local_retention_pct",
            "moratorium_active", "moratorium_note"}
    check("4b-6 country_summary carries Europe v2 fields", all(keys <= set(c) for c in cs.values()), "")
    bad_ben = [k for k, c in cs.items() if c["gross_per_mw_usd_ppp"] is None or
               abs(c["local_retention_pct"] * c["gross_per_mw_usd_ppp"] - c["local_per_mw_usd_ppp"]) > 1 or
               c["local_per_mw_usd_ppp"] > c["gross_per_mw_usd_ppp"]]
    check("4b-7 benefit identity: retention x gross = local <= gross (per country)", not bad_ben, str(bad_ben))
    eu_q = [q for x in sites if x["country_code"] not in ("GB",) for q in (x.get("opposition_quotes") or [])]
    bad_q = [q for q in eu_q if not q.get("quote_original") or not q.get("quote_en")]
    check("4b-8 EU opposition quotes carry quote_original + quote_en", not bad_q, f"{len(bad_q)}/{len(eu_q)} missing")

    # 4c. binary opposition taxonomy; estimates never enter headline GW
    bad_st = [s for s in sites if s["opposition_status"] != ("Contested" if s["contested"] else "No recorded opposition")]
    check("4c-1 opposition_status binary (Contested / No recorded opposition)", not bad_st, f"{len(bad_st)} violations")
    head = sum((s.get("disclosed_mw") or 0) for s in sites) / 1000
    check("4c-2 headline GW = disclosed only (estimated_mw excluded)", abs(head - b["counts"]["disclosed_gw_total"]) < 0.01,
          f"{head:.2f} vs {b['counts']['disclosed_gw_total']}")

    # 5. duplicates (soft)
    def key(s):
        op = re.findall(r"[a-z0-9]+", (s.get("operator") or "").lower())
        return next((t for t in op if t not in GENERIC and len(t) >= 3), None)
    dups = []
    pts = [s for s in sites if s.get("lat") is not None]
    for i, a in enumerate(pts):
        for c in pts[i + 1:]:
            if haversine_km((a["lat"], a["lon"]), (c["lat"], c["lon"])) > 1.5:
                continue
            same_op = key(a) is not None and key(a) == key(c)
            same_name = re.sub(r"[^a-z0-9]", "", (a.get("site_name") or a.get("name") or "").lower()) == \
                        re.sub(r"[^a-z0-9]", "", (c.get("site_name") or c.get("name") or "").lower())
            if same_op or same_name:
                dups.append((a.get("site_id") or a.get("id"), c.get("site_id") or c.get("id"), a.get("operator"), c.get("operator")))
    check("5 duplicate pipeline sites within 1.5 km (soft, reported)", True,
          f"{len(dups)} pairs" + ("".join(f"\n      {d}" for d in dups[:10]) if dups else ""))

    # 6. country table
    print(f'\n{"Country":<8}{"Pipeline":>9}{"Contested":>10}{"Stated":>8}{"LiveOps":>9}{"DiscGW":>8}{"gCO2/kWh":>10}')
    for c in sorted(b["country_summary"], key=lambda x: -x["pipeline"]):
        print(f'{c["country_code"]:<8}{c["pipeline"]:>9}{c["contested"]:>10}{c["stated_issue"]:>8}{c["live_ops"]:>9}'
              f'{c["disclosed_gw"]:>8.2f}{(c["grid_carbon_g_kwh"] or 0):>10.0f}')
    t = b["counts"]
    print(f'{"TOTAL":<8}{t["pipeline_total"]:>9}{t["contested_total"]:>10}{t["contested_tagged_total"]:>8}'
          f'{t["operational_total"]:>9}{t["disclosed_gw_total"]:>8.2f}')

    print(f"\nRESULT: {'PASS' if not fails else 'FAIL'} ({len(fails)} hard failures)")
    if fails:
        print("failed:", fails)
        sys.exit(1)


if __name__ == "__main__":
    main()
