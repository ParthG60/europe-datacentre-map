"""Merge GB + continental EU layers into the site bundle: site/data/eu_dc_dashboard.json.

Inputs : data/tidy/eu_pipeline_enriched.json, eu_operational_sites.json, eu_operational_clusters.json,
         eu_country_grid_stats.json, eu_policy_zones.json, eu_fiscal_capture.json,
         UK uk_dc_dashboard.json (taxonomy, council rates, campaigns, petitions, timeline, GB outcome_group)
Output : site/data/eu_dc_dashboard.json  (shape matches what site/app.js reads)
"""
import importlib.util, json, re, time
import xml.etree.ElementTree as ET
import unicodedata
from collections import Counter
from datetime import date
from email.utils import parsedate_to_datetime
from math import asin, cos, radians, sin, sqrt
from pathlib import Path
from urllib.parse import quote
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
TIDY, SITE = ROOT / "data/tidy", ROOT / "site/data"
SITE.mkdir(parents=True, exist_ok=True)
TR_CACHE = ROOT / "data/raw/quote_translations.json"
NEAR_KM = 15
EN_LANGS = ("EN", "GB", "IE")
UK_JSON = Path("/home/parth/analysis-projects/projects/Slough datacentre/uk_opposition_map/site/data/uk_dc_dashboard.json")
ISSUES = ["green_belt_countryside", "ecology_wildlife", "flood_risk", "water_scarcity", "grid_energy_bills",
          "air_fossil_pollution", "noise", "housing_displacement", "low_local_benefit", "visual_heritage", "governance_process"]
# EU grievance extraction (folded text: accents stripped, lowercase). Applied only to contested sites with no issue tags.
ISSUE_PAT = {
    "grid_energy_bills": r"power|grid|electricit|substation|energy|strom|netz|energie|sahko|verkko|energia|energi|red electrica|reseau",
    "water_scarcity": r"water|cooling|drought|aquifer|wasser|kuhlung|grundwasser|vesi|jaahdyt|vand|agua|aigua|\beau\b",
    "noise": r"noise|acoustic|generator|\bhum\b|larm|melu|stoj|ruido|bruit|geluid",
    "green_belt_countryside": r"greenbelt|green belt|\bland\b|farmland|forest|zoning|b-plan|bebauungsplan|kaava|planning|flachen|wald|acker|grunland|maankaytto|metsa|pelto|countryside",
    "air_fossil_pollution": r"climate|carbon|emission|diesel|fossil|co2|klima|kohle|ilmasto|paasto|fossiil|pollut",
    "visual_heritage": r"visual|height|landscape|heritage|skyline|landschaft|denkmal|maisema|paysage|monument",
    "governance_process": r"governance|transparen|democra|consultation|appeal|lawsuit|klage|valitus|burgerinitiative|petition|objection|inspraak|kuuleminen",
}
TAX_EXTRA = [dict(id="visual_heritage", label="Visual / Heritage", keyword_regex=ISSUE_PAT["visual_heritage"],
                  rule="EU opposition text only (quote, translation, site name, source titles)"),
             dict(id="governance_process", label="Governance / Process", keyword_regex=ISSUE_PAT["governance_process"],
                  rule="EU opposition text only (quote, translation, site name, source titles)")]
NEWS_CACHE = ROOT / "data/raw/news_cache"
GENERIC_NAME = {"data", "centre", "center", "datacenter", "datacentre", "campus", "site", "the", "and", "ltd", "gmbh", "oy", "bv",
                "plc", "llc", "inc", "project", "park", "dc", "group", "sa", "ab", "as"}
CANON_LIFE = ["Early / Pre-app", "In Planning / Appeal", "Approved (not built)", "Under Construction", "Refused / Withdrawn"]
# raw labels (after stripping " (verify)") that are not canonical; pure "Operating" rows are live-layer only and excluded
LIFE_MAP = {
    "Planned": "Early / Pre-app", "Operating / Planned": "Early / Pre-app", "Planned / Operating": "Early / Pre-app",
    "Unknown": "Early / Pre-app", "Moratorium area": "Early / Pre-app",
    "Operating / Under Construction": "Under Construction", "Operating / Expanding": "Under Construction",
    "Planned / Under Construction": "Under Construction", "Under Construction, appealed": "Under Construction",
    "Refused by South Dublin County Council": "Refused / Withdrawn",
}
CORE = ["GB", "DE", "FR", "IE", "NL", "ES", "FI", "DK"]  # Europe v2 scope
TAX_LABEL = {"green_belt_countryside": "Land use / countryside / farmland"}  # display rename only; id unchanged
# Moratorium flags are metadata only (no map circles in v2). Source: 03 policy-zone brief entries.
MORATORIUM = {
    "IE": (True, "Dublin: EirGrid connection constraint on new DC grid connections (verify current text)"),
    "NL": (True, "Amsterdam / Haarlemmermeer: municipal DC moratorium (verify current text)"),
}
FISC_KEYS = ["local_tax_instrument", "local_retention_tier", "local_retention_note", "waste_heat_rule", "env_regulator", "confidence"]
BEN_KEYS = ["benchmark_type", "basis", "explainer_text", "formula_note", "council_variance_note", "tax_instrument", "gross_per_mw_usd_ppp",
            "local_per_mw_usd_ppp", "national_per_mw_usd_ppp", "local_retention_pct", "local_low_usd_ppp", "local_high_usd_ppp",
            "gross_low_usd_ppp", "gross_high_usd_ppp", "in_kind_per_mw_usd_ppp", "in_kind_label", "in_kind_note", "council_driver", "currency"]
NATION = {"E": "England", "S": "Scotland", "W": "Wales", "N": "Northern Ireland"}  # ONS LAD code prefix
EU_AVG_DC_SHARE = 3.0


def load_03():
    spec = importlib.util.spec_from_file_location("s03", ROOT / "scripts/03_spatial_reality_checks.py")
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m); return m


def rj(name):
    return json.loads((TIDY / name).read_text(encoding="utf-8"))


def canon_life(raw):
    s = re.sub(r"\s*\(verify\)\s*$", "", raw or "").strip()
    if s in CANON_LIFE:
        return s
    if s == "Operating":
        return None
    return LIFE_MAP[s]  # KeyError on an unseen label: fail loudly


def scale_tier(s):
    mw = s.get("disclosed_mw") if s.get("disclosed_mw") is not None else s.get("implied_mw")
    if mw is None: return "Undisclosed"
    if mw >= 100: return "Hyperscale (≥100 MW)"
    if mw >= 20: return "Large (20–99 MW)"
    if mw >= 5: return "Mid (5–19 MW)"
    return "Sub-5 MW"


def outcome_group(s, life, uk_outcome):
    if s["country_code"] == "GB" and uk_outcome.get(s["site_id"]):
        return uk_outcome[s["site_id"]]  # UK rule incl. Ministerial Override from decision text
    if life == "Refused / Withdrawn": return "Resolved: Refused / Withdrawn"
    if life in ("Approved (not built)", "Under Construction"): return "Resolved: Approved"
    return "Open Fight"  # Early / Pre-app and In Planning / Appeal (matches UK rule)


def news_date(d):
    try:
        return parsedate_to_datetime(d).strftime("%-d %B %Y")  # same format as UK timeline dates
    except (TypeError, ValueError):
        return None


def hav_km(a, b):
    la1, lo1, la2, lo2 = map(radians, (a["lat"], a["lon"], b["lat"], b["lon"]))
    h = sin((la2 - la1) / 2) ** 2 + cos(la1) * cos(la2) * sin((lo2 - lo1) / 2) ** 2
    return 2 * 6371 * asin(sqrt(h))


def add_spatial(sites, op_sites):
    """Symmetric 15 km context for every pipeline and operational site (self excluded)."""
    for s in sites + op_sites:
        near_p = [t for t in sites if t is not s and hav_km(s, t) <= NEAR_KM]
        near_o = [o for o in op_sites if o is not s and hav_km(s, o) <= NEAR_KM]
        s["nearby_pipeline_n"] = len(near_p)
        s["nearby_pipeline_mw"] = round(sum(t.get("disclosed_mw") or 0 for t in near_p), 1)
        s["nearby_ops_n"] = len(near_o)


def add_translations(sites):
    """translation_en on every opposition quote. Non-English quotes go through the gtx endpoint, cached by original text.
    Network failure (incl. 429) stops further calls this run; failed quotes keep translation_en None."""
    cache = json.loads(TR_CACHE.read_text(encoding="utf-8")) if TR_CACHE.exists() else {}
    online, new = True, 0
    for s in sites:
        for q in s.get("opposition_quotes") or []:
            txt = q.get("quote") or ""
            if q.get("lang") in EN_LANGS:
                q["translation_en"] = txt or None
                continue
            if txt not in cache and online and txt:
                url = "https://translate.googleapis.com/translate_a/single?client=gtx&sl=auto&tl=en&dt=t&q=" + quote(txt)
                try:
                    with urlopen(url, timeout=8) as r:
                        cache[txt] = "".join(seg[0] for seg in json.load(r)[0] if seg and seg[0])
                    new += 1
                except Exception as e:
                    online = False
                    print("translate offline:", type(e).__name__, e)
                time.sleep(0.4)
            q["translation_en"] = cache.get(txt) or None
    TR_CACHE.parent.mkdir(parents=True, exist_ok=True)
    TR_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1), encoding="utf-8")
    qs = [q for s in sites for q in s.get("opposition_quotes") or [] if q.get("lang") not in EN_LANGS]
    return new, len(qs), sum(bool(q.get("translation_en")) for q in qs)


def fold(s):
    s = unicodedata.normalize("NFKD", (s or "").replace("ß", "ss")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def load_news_index():
    """RSS link -> title + description, from the cached news XML (02). Used to check MW claims in matched coverage."""
    idx = {}
    for f in NEWS_CACHE.glob("*.xml"):
        try:
            root = ET.fromstring(f.read_text(encoding="utf-8"))
        except ET.ParseError:
            continue
        for it in root.iter("item"):
            link = (it.findtext("link") or "").strip()
            if link and link not in idx:
                desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
                idx[link] = f"{it.findtext('title') or ''} {desc}"
    return idx


def mw_from_news(s, idx):
    """Recover MW only if the operator (len>=4) or a distinctive site name appears in the SAME title/snippet as the MW figure.
    Town name alone never qualifies (avoids city-wide leaks). Returns a single unambiguous value or None."""
    GEN_OP = GENERIC_NAME | {"datacenters", "centers", "centres", "trust", "properties", "development", "developments", "company", "holdings", "europe"}
    ops = [" ".join(t for t in re.findall(r"[a-z0-9]+", part) if t not in GEN_OP) for part in re.split(r"[;/,&+]| and ", fold(s.get("operator")))]
    ops = [o for o in ops if len(o) >= 4]
    town = set(fold(s.get("city") or s.get("where")).split(",")[0].split())
    toks = [t for t in re.findall(r"[a-z0-9]+", fold(s.get("site_name"))) if t not in GENERIC_NAME and t not in town and t not in " ".join(ops).split()]
    name = " ".join(toks) if len(" ".join(toks)) >= 4 else ""
    vals = set()
    for src in s.get("sources") or []:
        txt = fold(idx.get(src.get("url"), "") + " " + (src.get("title") or ""))
        if not txt or not (any(re.search(rf"\b{re.escape(o)}\b", txt) for o in ops) or (name and re.search(rf"\b{re.escape(name)}\b", txt))):
            continue
        for num, unit in re.findall(r"(\d+(?:[.,]\d+)?)\s*(mw|gw)\b", txt):
            v = float(num.replace(",", ".")) * (1000 if unit == "gw" else 1)
            if 1 <= v <= 2000:
                vals.add(round(v))
    return vals.pop() if len(vals) == 1 else None


def extract_issues(s):
    """Tags for contested sites with empty issues: regex over EN translation, quote, site name, source titles."""
    txt = fold(" ".join([s.get("site_name") or ""] + [q.get("translation_en") or q.get("quote") or "" for q in s.get("opposition_quotes") or []]
                        + [src.get("title") or "" for src in s.get("sources") or [] if isinstance(src, dict)]))
    return [i for i, pat in ISSUE_PAT.items() if re.search(pat, txt)]


def norm_op(s):
    return re.sub(r"[^a-z0-9]", "", fold(s))


def median(xs):
    xs = sorted(xs); n = len(xs)
    return xs[n // 2] if n % 2 else (xs[n // 2 - 1] + xs[n // 2]) / 2


def estimate_mw(pipe):
    """disclosed -> footprint_implied -> estimated_operator (median of >=3 disclosed) -> estimated_type. Never enters headline GW."""
    disc = [s for s in pipe if s.get("disclosed_mw") is not None]
    by_op, by_cc = {}, {}
    for s in disc:
        by_op.setdefault(norm_op(s.get("operator")), []).append(s["disclosed_mw"])
        by_cc.setdefault(s["country_code"], []).append(s["disclosed_mw"])
    for s in pipe:
        s["estimated_mw"] = None
        if s.get("disclosed_mw") is not None:
            s["mw_basis"] = "disclosed"; continue
        if s.get("implied_mw") is not None:
            s["mw_basis"] = "footprint_implied"; continue
        op_vals = by_op.get(norm_op(s.get("operator")), [])
        text = fold(" ".join(str(s.get(k) or "") for k in ("site_name", "size_text", "footprint_text", "applicant", "stage", "status")))
        if norm_op(s.get("operator")) and len(op_vals) >= 3:
            s["estimated_mw"], s["mw_basis"] = round(median(op_vals)), "estimated_operator"
        elif re.search(r"hyperscale|campus", text):
            s["estimated_mw"], s["mw_basis"] = 120, "estimated_type"
        elif re.search(r"colocation|colo\b|\bedge\b", text):
            s["estimated_mw"], s["mw_basis"] = 40, "estimated_type"
        else:
            s["estimated_mw"], s["mw_basis"] = round(median(by_cc[s["country_code"]])), "estimated_type"


def municipal_match(s, text, muni):
    """Longest folded town key of the same country found as a whole word in text. Returns row or None."""
    t = fold(text)
    hits = [k for k, r in muni.items() if r["country"] == s["country_code"] and re.search(rf"\b{re.escape(k)}\b", t)]
    return muni[max(hits, key=len)] if hits else None


def attach_fiscal(s, text, muni, country):
    row = municipal_match(s, text, muni)
    if row:
        s["site_local_tax_usd_ppp"], s["site_local_tax_basis"] = row["local_cash_usd_ppp"], "municipality_rate"
        s["site_council_rate_note"] = f'{row["town"]} ({row["rate_label"]})'
    else:
        c = country[s["country_code"]]
        s["site_local_tax_usd_ppp"], s["site_local_tax_basis"] = c["local_per_mw_usd_ppp"], "country_typical"
        s["site_council_rate_note"] = (f'Country typical council (range {c["local_low_usd_ppp"]:,}–{c["local_high_usd_ppp"]:,} USD PPP/MW)')


def main():
    m03 = load_03()
    pipe = rj("eu_pipeline_enriched.json")["sites"]
    ops = rj("eu_operational_sites.json")["sites"]
    clusters = rj("eu_operational_clusters.json")
    grid = rj("eu_country_grid_stats.json")
    fiscal_doc = rj("eu_fiscal_capture.json")
    fiscal, muni = fiscal_doc["countries"], fiscal_doc["municipal_rates"]
    uk = json.loads(UK_JSON.read_text(encoding="utf-8"))
    gridc = {c["country_code"]: c for c in grid["countries"]}
    fisc = {c["country_code"]: c for c in fiscal}
    uk_outcome = {s["site_id"]: s.get("outcome_group") for s in uk["sites"]}
    benefit = {c["country_code"]: c["benefit"] for c in fiscal if "benefit" in c}

    dropped, operating_excluded = [], []

    def enrich(s, where_key):
        cc, lat, lon = s["country_code"], s.get("lat"), s.get("lon")
        if lat is None or lon is None:
            dropped.append(dict(id=s.get("site_id") or s.get("id"), name=s.get("site_name") or s.get("name"), reason="null coords"))
            return None
        g, f = gridc.get(cc, {}), fisc.get(cc, {})
        s["grid_carbon_g_kwh"], s["clean_elec_pct"] = g.get("grid_carbon_g_kwh"), g.get("clean_elec_pct")
        s["dc_elec_share_pct"] = g.get("dc_elec_share_pct")
        s["water_stress"] = m03.get_water_stress(cc, lat, lon, s.get(where_key) or s.get("city"))
        s["fiscal_regime"], s["env_regulator"] = f.get("local_retention_tier"), f.get("env_regulator")
        s["country"] = cc  # app.js keys everything on the 2-letter code
        s["country_name"] = s.get("country_name") or g.get("country_name", cc)
        return s

    sites = []
    for s in pipe:
        life = canon_life(s.get("lifecycle"))
        if life is None:  # operating-only rows sit in the live layer, not the pipeline
            operating_excluded.append(s.get("site_id")); continue
        if s["country_code"] == "GB":
            s["nation"] = s.get("country")  # GB rows carry England/Scotland/Wales/Northern Ireland here
        if not enrich(s, "where"):
            continue  # null coords, logged in dropped
        s["lifecycle"] = life
        s["contested"] = bool(s.get("contested"))
        s["opposition_status"] = "Contested" if s["contested"] else "No recorded opposition"
        s["issues"] = (s.get("issues") or []) if s["contested"] else []
        s["issues_extracted"] = False
        if s["contested"] and not s["issues"]:
            s["issues"] = extract_issues(s)
            s["issues_extracted"] = bool(s["issues"])
        s["scale_tier"] = scale_tier(s)
        s["outcome_group"] = outcome_group(s, life, uk_outcome)
        sites.append(s)

    op_sites = []
    for o in ops:
        if not enrich(o, "city"):
            continue
        cc = o["country_code"]
        o["nation"] = NATION.get((o.get("lad_code") or " ")[0]) if cc == "GB" else None
        o["country_name"] = gridc.get(cc, {}).get("country_name", cc)
        op_sites.append(o)

    for c in clusters:  # app.js reads facility_count_ge5mw
        c.setdefault("facility_count_ge5mw", c.get("facility_count_mw_pass"))

    idx, n_recovered = load_news_index(), 0
    for s in sites:  # EU only: MW from matched coverage, only when operator/site name sits in the same snippet
        if s["country_code"] != "GB" and s.get("disclosed_mw") is None:
            mw = mw_from_news(s, idx)
            if mw is not None:
                s["disclosed_mw"], s["mw_source_note"] = mw, "Extracted from matched press coverage"
                n_recovered += 1
    estimate_mw(sites)
    for s in sites:
        attach_fiscal(s, f'{s.get("where") or ""} {s.get("city") or ""}', muni, benefit)
    for o in op_sites:
        attach_fiscal(o, f'{o.get("city") or ""} {o.get("where") or ""}', muni, benefit)
    add_spatial(sites, op_sites)
    n_new, n_qnonen, n_qtr = add_translations(sites)

    eu = [s for s in sites if s["country_code"] != "GB"]
    gb = [s for s in sites if s["country_code"] == "GB"]
    tagged = [s for s in sites if s["contested"] and s["issues"]]
    mw_gw = sum((s.get("disclosed_mw") or 0) for s in sites) / 1000
    counts = dict(
        pipeline_total=len(sites), pipeline_gb=len(gb), pipeline_eu=len(eu),
        pipeline_operating_excluded=len(operating_excluded),
        contested_total=sum(s["contested"] for s in sites), contested_eu=sum(s["contested"] for s in eu),
        no_recorded_opposition_total=sum(not s["contested"] for s in sites),
        contested_tagged_total=len(tagged), contested_tagged_eu=sum(1 for s in eu if s["contested"] and s["issues"]),
        contested_untagged_eu=sum(1 for s in eu if s["contested"] and not s["issues"]),
        contested_tags_extracted_eu=sum(1 for s in eu if s["issues_extracted"]),
        contested_tags_extracted_fi=sum(1 for s in eu if s["issues_extracted"] and s["country_code"] == "FI"),
        contested_tags_extracted_de=sum(1 for s in eu if s["issues_extracted"] and s["country_code"] == "DE"),
        mw_basis_counts=dict(Counter(s["mw_basis"] for s in sites)), mw_recovered_from_press=n_recovered,
        estimated_extra_gw_total=round(sum(s["estimated_mw"] or 0 for s in sites) / 1000, 2),
        municipality_matched_pipeline=sum(s["site_local_tax_basis"] == "municipality_rate" for s in sites),
        municipality_matched_operational=sum(o["site_local_tax_basis"] == "municipality_rate" for o in op_sites),
        eu_sites_with_source=sum(bool(s.get("sources")) for s in eu),
        operational_total=len(op_sites), operational_gb=sum(s["country_code"] == "GB" for s in op_sites),
        operational_eu=sum(s["country_code"] != "GB" for s in op_sites),
        disclosed_gw_total=round(mw_gw, 2), dropped_null_coords=len(dropped),
        quotes_non_english=n_qnonen, quotes_translated=n_qtr, translations_new_this_run=n_new,
    )

    # Country table: app.js keys by `code` and reads flat fields (fiscal flattened, water_stress_baseline)
    countries = []
    for cc, g in gridc.items():
        if cc not in CORE:
            continue
        f = fisc.get(cc, {})
        rec = dict(g)
        rec.update(code=cc, name=g.get("country_name", cc), iso3=g.get("iso3"),
                   water_stress_baseline=g.get("water_stress_default"),
                   fiscal={k: v for k, v in f.items()})
        rec.update({k: f.get(k) for k in FISC_KEYS})
        rec.update({k: benefit.get(cc, {}).get(k) for k in BEN_KEYS})
        countries.append(rec)
    country_codes = {c["code"] for c in countries}
    assert {s["country"] for s in sites + op_sites} <= country_codes, "site country missing from countries"

    country_summary = []
    for cc in CORE:
        ps = [s for s in sites if s["country"] == cc]
        g = gridc.get(cc, {})
        b = benefit.get(cc, {})
        mor_on, mor_note = MORATORIUM.get(cc, (False, None))
        country_summary.append(dict(
            country_code=cc, country=g.get("country_name", cc),
            pipeline=len(ps), contested=sum(s["contested"] for s in ps), stated_issue=sum(s["contested"] and bool(s["issues"]) for s in ps),
            estimated_extra_gw=round(sum(s["estimated_mw"] or 0 for s in ps) / 1000, 2),
            local_low_usd_ppp=b.get("local_low_usd_ppp"), local_high_usd_ppp=b.get("local_high_usd_ppp"),
            in_kind_per_mw_usd_ppp=b.get("in_kind_per_mw_usd_ppp"), in_kind_label=b.get("in_kind_label"),
            council_driver=b.get("council_driver"),
            live_ops=sum(o["country"] == cc for o in op_sites),
            disclosed_gw=round(sum((s.get("disclosed_mw") or 0) for s in ps) / 1000, 2),
            pipeline_gw=round(sum((s.get("disclosed_mw") or 0) for s in ps) / 1000, 2),
            contested_pct=round(sum(s["contested"] for s in ps) / len(ps), 3) if ps else None,  # fraction, as local_retention_pct
            gross_per_mw_usd_ppp=b.get("gross_per_mw_usd_ppp"), local_retention_pct=b.get("local_retention_pct"),
            local_per_mw_usd_ppp=b.get("local_per_mw_usd_ppp"), national_per_mw_usd_ppp=b.get("national_per_mw_usd_ppp"),
            benefit_basis=b.get("basis"), benchmark_type=b.get("benchmark_type"), formula_note=b.get("formula_note"),
            explainer_text=b.get("explainer_text"), council_variance_note=b.get("council_variance_note"),
            tax_instrument=b.get("tax_instrument"), waste_heat_rule=b.get("waste_heat_rule"),
            news_coverage_pct=round(100 * sum(bool(s.get("sources")) for s in ps) / len(ps)) if ps else None,
            grid_carbon_g_kwh=g.get("grid_carbon_g_kwh"), clean_elec_pct=g.get("clean_elec_pct"),
            dc_elec_share_pct=g.get("dc_elec_share_pct"), fiscal_regime=fisc.get(cc, {}).get("local_retention_tier"),
            moratorium_active=mor_on, moratorium_note=mor_note,
        ))

    # Issue frequency (denominator = stated-issue sites) and P(col|row) co-occurrence
    def freq(ss):
        ss = [s for s in ss if s["contested"] and s["issues"]]
        den = len(ss)
        c = Counter(i for s in ss for i in s["issues"])
        return dict(denominator=den, counts={i: c.get(i, 0) for i in ISSUES},
                    share={i: round(c.get(i, 0) / den, 3) if den else None for i in ISSUES})

    def cooc(ss):
        st = [set(s["issues"]) for s in ss if s["contested"] and s["issues"]]
        out = {}
        for r in ISSUES:
            nr = sum(r in x for x in st)
            out[r] = {c: (round(sum(r in x and c in x for x in st) / nr, 3) if nr else None) for c in ISSUES}
        return out

    aggregate_stats = dict(
        issue_frequency=dict(all=freq(sites), eu=freq(eu), gb=freq(gb)),
        cooccurrence_P_col_given_row=dict(all=cooc(sites), eu=cooc(eu)),
        note="Denominator = contested sites with >=1 issue tag (contested == True). Co-occurrence is P(col | row) over the same set.",
    )

    # Timeline: UK dated events + EU site news items (sources list, kind=news)
    timeline = list(uk["timeline"])
    seen = set()
    for s in eu:
        for src in (s.get("sources") if isinstance(s.get("sources"), list) else []):
            if src.get("kind") != "news" or not src.get("url") or not src.get("title"): continue
            d = news_date(src.get("date"))
            if not d or (s["site_id"], src["url"]) in seen: continue
            seen.add((s["site_id"], src["url"]))
            timeline.append(dict(site_id=s["site_id"], date=d, text=src["title"], source_urls=[src["url"]],
                                 is_objection=False, source_ids=[], source_type="news"))
    counts["timeline_eu_news"] = len(seen)

    bundle = dict(
        generated=date.today().isoformat(),
        taxonomy=[dict(t, label=TAX_LABEL.get(t["id"], t["label"])) for t in uk["taxonomy"]] + TAX_EXTRA, issue_taxonomy=ISSUES,
        council_rates_summary=uk["council_rates_summary"], uk_council_rates=uk["council_rates_summary"],
        eu_avg_dc_elec_share=dict(value=EU_AVG_DC_SHARE, source="Constant set in 06_build_eu_bundle.py; confirm source before publishing"),
        campaigns=uk["campaigns"], national_petitions=uk["national_petitions"], timeline=timeline,
        counts=counts, country_summary=country_summary, aggregate_stats=aggregate_stats,
        sites=sites, operational_sites=op_sites, operational_clusters=clusters, countries=countries,
        dropped=dropped,
        meta=dict(headline_gw="disclosed MW only (GB footprint-implied shown separately, as before)",
                  estimated_extra_gw=counts["estimated_extra_gw_total"], mw_basis_counts=counts["mw_basis_counts"],
                  mw_recovered_from_press=n_recovered,
                  estimate_method="estimated_operator = median disclosed MW of same operator (n>=3); estimated_type = hyperscale/campus 120, colocation/edge 40, else country median disclosed",
                  fiscal_method="site_local_tax_usd_ppp = Hebesatz-based municipal cash where matched, else country typical local per MW"),
        ember_year=grid.get("ember_year"),
    )
    (SITE / "eu_dc_dashboard.json").write_text(json.dumps(bundle, ensure_ascii=False, indent=1), encoding="utf-8")
    print("counts", counts)
    print("dropped", dropped)
    print("operating-only pipeline rows excluded (live layer):", len(operating_excluded))
    print("bundle ->", SITE / "eu_dc_dashboard.json")


if __name__ == "__main__":
    main()
