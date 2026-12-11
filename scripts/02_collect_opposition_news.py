"""Collect opposition news for continental European schemes and tag issues (UK taxonomy).

Relevance guard: an item counts for a site only if it has a data-centre term or the operator name.
Contested = at least one relevant item matches an opposition term. Issues are tagged from opposition-matched items only.

Inputs : data/tidy/eu_pipeline_raw.json
Outputs: data/tidy/eu_pipeline_enriched.json, data/raw/news_cache/ (RSS cache)
"""
import json, re, time, hashlib, threading, unicodedata
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.parse import quote_plus
from concurrent.futures import ThreadPoolExecutor

import requests

ROOT = Path(__file__).resolve().parent.parent
RAW, TIDY = ROOT / "data/raw", ROOT / "data/tidy"
CACHE = RAW / "news_cache"
CACHE.mkdir(parents=True, exist_ok=True)
UK_JSON = Path("/home/parth/analysis-projects/projects/Slough datacentre/uk_opposition_map/site/data/uk_dc_dashboard.json")
UA = {"User-Agent": "Mozilla/5.0 (research; eu-datacentre-map)"}
TOP_N, TIMEOUT, GAP, WORKERS = 10, 8, 0.2, 6
DCD_URL = "https://www.datacenterdynamics.com/en/rss/"

# Same 9 issues as UK (ids and keyword_regex taken from the UK dashboard), plus native-language extensions.
NATIVE = {
    "green_belt_countryside": r"peltomaa|maatalous|metsa|landbrug|grunflache|grunland|ackerland|landwirtschaft|naturschutz|terreno agricol|suelo rust|zona verde|campagna|jordbruk|akermark|landbruk|peltometsa|landbouw|terres agricoles|zone verte|espacio verde|huerta|flache|fladen|jord\b|suelo|tierra|terre\b|terres|landbouw|landbruk|farmland",
    "ecology_wildlife": r"ymparist|luonto|natur\b|natura 2000|naturaleza|biodiversidad|biodiversit|biotop|fauna|flora|natuurgebied|naturreservat|luonto|elain|vogelschutz|ymparist|miljo|natur\b|stikstof|ekolog|ecologist",
    "flood_risk": r"hochwasser|uberschwemm|inundaci|inondation|alluvion|oversvamn|flom|tulva|oversvomm|wateroverlast",
    "water_scarcity": r"grundvand|vandforsyn|wasser|agua|sequia|acqua|siccita|\beau\b|secheresse|vatten|vann|vesi|kuivuus|torke|grundwasser|vand\b|vannet",
    "grid_energy_bills": r"sahko|elverk|energ|stromnetz|strom|netz|energie|electricidad|red electrica|energia|rete elettrica|elnat|elforsy|strom|nettet|sahko|electricite|reseau electrique|stroom",
    "air_fossil_pollution": r"emission|abgas|kohle|contaminaci|contaminacion|inquinamento|luftforurening|saaste|pollution|fumees|gasturbin|fossil|braunkohle|lignite|kolkraft",
    "noise": r"larm|ruido|rumore|bruit|buller|stoy|stoj|støj|melu|meluhaitta|geluid|laerm",
    "housing_displacement": r"wohn|vivienda|abitazion|logement|bostad|bolig|asunto|residenc",
}
# Opposition signals (user list; water-words moved to issue keywords since they are not opposition).
# Opposition/conflict terms, EN/DE/NL/FR/ES/IT/SV/NO/FI. Matched on accent-stripped lowercase text, word-start anchored.
OPP_RE = re.compile(r"\b(?:protest|oppos|object|reject|refus|block|cancel|withdraw|moratori|activist|backlash|lawsuit|appeal|"
                    r"critici|stop |widerspruch|gegen\b|tegen\b|bezwaar|contre\b|dites non|petition|discorde|derang|contra\b|"
                    r"protesta|corteo|comitato|motstand|kritik|nej till|vastust|kiista|valitus|modstand|klage|widerstand|"
                    r"burgerinitiativ|einwend|recours|verzet|ecologist|recurso|alegacion|opposant|contest|mobilis|petitie|"
                     r"vastusta|vastustaj|kansalais|asukas|protesteer|bezwaren|buurtbewon|vecino|rechaz|s.oppos|modstander|borgerinitiativ|naboer|hoering|horing|"
                    r"vastustus|protesti|huoli|asukkaat|asukkas|kaavoit|anwohner|umweltsch|bedenken|streit|stopp|ablehnung|kritik|bekymr|"
                    r"omwonend|bewoner|zorgen|riverain|habitant|collectif|vecin|plataforma|denuncia|queja|preocup|objector|residents|concern|campaign)", re.I)
DC_RE = re.compile(r"data ?cent|datacenter|rechenzentr|centros? de datos|centros? de dados|datasenter|datacentre|hyperscal|cloud campus|"
                   r"centres? de donn|datakeskus|konesali", re.I)
GENERIC_OP = {"data", "center", "centre", "centers", "centres", "datacenter", "datacentre", "group", "gmbh", "ltd", "limited",
              "inc", "sa", "bv", "nv", "ab", "as", "oy", "spa", "srl", "sl", "sas", "ag", "llc", "the", "and", "de", "dc",
              "digital", "cloud", "services", "solutions", "technologies", "technology", "international", "europe", "network",
              "networks", "infrastructure", "infra", "company", "holding", "holdings", "se", "sarl", "kg", "co", "of"}
WASTE_RE = re.compile(r"waste heat|district heat|heat network|fernwarme|fjernvarme|kaukolampo|chaleur fatale|heat reuse|warmte", re.I)
S106_RE = re.compile(r"community fund|community benefit|s106|section 106|gemeinde|fondo comunitario", re.I)


def op_tokens(operator):
    first = re.split(r"[;,/]", operator or "")[0]
    return [t for t in re.findall(r"[a-z0-9]{3,}", strip_acc(first)) if t not in GENERIC_OP][:3]

LANG_TAG = {"IE": "EN"}  # Europe v2 lang tag: DE, FR, ES, NL, FI, DK, EN
LANG = {"IE": ("en", "IE"), "NL": ("nl", "NL"), "DE": ("de", "DE"), "CH": ("de", "CH"), "AT": ("de", "AT"),
        "FR": ("fr", "FR"), "BE": ("fr", "BE"), "ES": ("es", "ES"), "PT": ("pt", "PT"), "IT": ("it", "IT"),
        "SE": ("sv", "SE"), "NO": ("no", "NO"), "FI": ("fi", "FI"), "PL": ("pl", "PL"), "DK": ("da", "DK")}
DC_TERM = {"en": '"data centre" OR "data center"', "nl": "datacenter", "de": "Rechenzentrum OR Rechenzentren",
           "es": '"centro de datos"', "fr": '"data center" OR datacenter', "pt": '"centro de dados"',
           "it": '"data center"', "sv": "datacenter", "no": "datasenter", "fi": "datakeskus OR konesali",
           "pl": "centrum danych", "da": 'datacenter OR "data center" OR datacentre'}
OPP_TERM = {"en": "protest OR opposition OR objection OR refused OR moratorium OR backlash OR appeal OR residents OR campaign",
            "nl": "protest OR bezwaar OR verzet OR tegen OR petitie", "de": "Protest OR Widerstand OR Bürgerinitiative OR Klage OR Einwendung OR Kritik OR Bedenken OR Streit OR Stopp OR Ablehnung OR Anwohner OR Umweltschutz",
            "es": "protesta OR oposición OR recurso OR alegaciones OR ecologistas", "fr": "opposition OR contestation OR opposants OR pétition OR recours OR moratoire OR contre",
            "pt": "protesto OR oposição", "it": "protesta OR comitato", "sv": "protest OR motstånd",
            "no": "motstand OR protest", "fi": "vastustus OR protesti OR kiista OR valitus OR huoli OR asukkaat OR kaavoitus", "pl": "protest OR sprzeciw",
            "da": "protest OR modstand OR kritik OR klage OR naboer OR borgerinitiativ"}

ISSUE_TERM = {"en": "noise OR water OR grid OR farmland OR objection", "nl": "stikstof OR water OR stroom OR landbouw OR bezwaar",
              "de": "Wasser OR Lärm OR Strom OR Fläche OR Klage OR Bürgerinitiative OR Stromverbrauch OR Wasserverbrauch OR Flächenverbrauch OR Abwärme OR Bebauungsplan", "es": "agua OR sequía OR energía OR suelo OR ecologistas OR recurso",
              "fr": "eau OR bruit OR énergie OR terre OR pétition OR contre", "fi": "vesi OR melu OR sähkö OR ympäristö OR kiista OR valitus",
              "da": "vand OR støj OR strøm OR natur OR klage OR modstand"}
DK_TERMS = "protest OR modstand OR kritik OR klage OR naboer OR borgerinitiativ OR vand OR strøm OR støj OR lokalplan"
DK_FALLBACK = "site:dr.dk OR site:tv2.dk OR site:ing.dk"

_lock, _last = threading.Lock(), [0.0]


def strip_acc(s):
    return "".join(c for c in unicodedata.normalize("NFKD", s) if not unicodedata.combining(c)).lower()


def polite_wait():
    with _lock:
        wait = _last[0] + GAP - time.time()
        if wait > 0:
            time.sleep(wait)
        _last[0] = time.time()


def cached_get(url, key, polite=True):
    f = CACHE / f"{key}.xml"
    if f.exists():
        return f.read_text(encoding="utf-8")
    if polite:
        polite_wait()
    r = requests.get(url, headers=UA, timeout=TIMEOUT)
    r.raise_for_status()
    f.write_text(r.text, encoding="utf-8")
    return r.text


def parse_items(xml_text):
    out = []
    for it in ET.fromstring(xml_text).iter("item"):
        desc = re.sub(r"<[^>]+>", " ", it.findtext("description") or "")
        out.append(dict(title=(it.findtext("title") or "").strip(), url=(it.findtext("link") or "").strip(),
                        date=(it.findtext("pubDate") or "").strip(), snippet=re.sub(r"\s+", " ", desc).strip()[:300]))
    return out


def gnews_url(q, hl=None, gl=None):
    url = f"https://news.google.com/rss/search?q={quote_plus(q)}"
    return url + (f"&hl={hl}&gl={gl}&ceid={gl}:{hl}" if hl else "")


def fetch_items(url):
    try:
        return parse_items(cached_get(url, hashlib.md5(url.encode()).hexdigest()))[:TOP_N]
    except Exception:
        return []


def news_for(site):
    """City-anchored queries: opposition terms (native) + native issue terms. DK: one combined query, Danish-outlet fallback if <2 items."""
    cc, city = site["country_code"], site["city"]
    if cc == "DK":  # Google News has no valid da/DK edition: plain query only
        dc = DC_TERM["da"]
        items = fetch_items(gnews_url(f'"{city}" ({dc}) ({DK_TERMS})'))
        if len(items) < 2:
            items += fetch_items(gnews_url(f'"{city}" ({dc}) ({DK_FALLBACK})'))
        urls_items = items
    else:
        hl, gl = LANG.get(cc, ("en", "GB"))
        urls_items = []
        for terms in (OPP_TERM[hl], ISSUE_TERM[hl]):
            urls_items += fetch_items(gnews_url(f'"{city}" ({DC_TERM[hl]}) ({terms})', hl, gl))
    out, seen = [], set()
    for it in urls_items:
        if it["url"] not in seen:
            it["kind"] = "news"; out.append(it); seen.add(it["url"])
    return out


SITE_STOP = {"campus", "denmark", "danmark", "deutschland", "germany", "france", "ireland", "spain", "espana", "finland", "suomi",
             "netherlands", "nederland", "region", "east", "west", "north", "south", "phase", "centre", "center"}


def local_anchors(site):
    """Local tokens an item must mention: city phrase, city words (len>=4), distinctive site_name words (len>=5)."""
    city = strip_acc(site.get("city") or "")
    toks = {t for t in re.findall(r"[a-z0-9]{4,}", city)}
    skip = GENERIC_OP | set(op_tokens(site.get("operator"))) | SITE_STOP
    toks |= {t for t in re.findall(r"[a-z0-9]{5,}", strip_acc(site.get("site_name") or "")) if t not in skip}
    return city, toks


def has_anchor(site, text):
    city, toks = local_anchors(site)
    if city and re.search(rf"\b{re.escape(city)}\b", text):
        return True
    return any(re.search(rf"\b{re.escape(t)}\b", text) for t in toks)


GLOSS = {  # keyword gloss for non-English opposition/issue terms (tags, not a translation)
    "protest": "protest", "protesta": "protest", "protesti": "protest", "widerstand": "resistance", "verzet": "resistance",
    "klage": "legal complaint", "valitus": "appeal", "recurso": "appeal", "recours": "appeal", "modstand": "opposition",
    "vastustus": "opposition", "vastust": "opposition", "kiista": "dispute", "opposition": "opposition", "oppos": "opposition",
    "opposant": "opposition", "contest": "contestation", "bezwaar": "objection", "einwend": "objection", "tegen": "against",
    "contre": "against", "petition": "petition", "petitie": "petition", "pétition": "petition", "burgerinitiativ": "citizens' initiative",
    "ecologist": "environmentalists", "alegacion": "objections", "mobilis": "mobilisation", "stikstof": "nitrogen",
    "water": "water", "wasser": "water", "agua": "water", "vesi": "water", "vand": "water", "eau": "water", "sequ": "drought",
    "energ": "energy", "strom": "electricity", "stroom": "electricity", "sahko": "electricity", "electric": "electricity",
    "larm": "noise", "ruido": "noise", "stoj": "noise", "stoy": "noise", "melu": "noise", "bruit": "noise", "noise": "noise",
    "natur": "nature", "terre": "land", "suelo": "land", "flache": "land", "landbouw": "farmland", "ymparist": "environment",
    "miljo": "environment", "klimat": "climate", "wetland": "wetland",
}


def gloss_en(text):
    return sorted({v for k, v in GLOSS.items() if re.search(rf"\b{re.escape(k)}", text)})


def tag_site(site, items, op_toks):
    """Relevance guard (DC term or operator AND local anchor) -> opposition match -> issue tags."""
    rel, seen = [], set()
    for it in items:
        if it["url"] in seen:
            continue
        text = strip_acc(f'{it["title"]} {it["snippet"]}')
        if (DC_RE.search(text) or any(re.search(rf"\b{re.escape(t)}\b", text) for t in op_toks)) and has_anchor(site, text):
            rel.append((it, text)); seen.add(it["url"])
    opp = [(it, t) for it, t in rel if OPP_RE.search(t)]
    issues = set()
    for _, text in opp:
        issues |= {iid for iid, rx in ISSUE_RE.items() if rx.search(text)}
    ordered = [it for it, _ in opp] + [it for it, _ in rel if it["url"] not in {o["url"] for o, _ in opp}]
    sources = [dict(url=it["url"], title=it["title"], date=it["date"], kind="news") for it in ordered[:5]]
    lang = LANG_TAG.get(site["country_code"], site["country_code"])
    quotes = []
    for it, text in opp:
        g = gloss_en(text)
        quotes.append(dict(quote=it["title"], quote_original=it["title"], lang=lang,
                           quote_en=it["title"] if lang == "EN" else f"[{site['country_code']}] " + (", ".join(g) or "opposition (no keyword gloss)"),
                           url=it["url"], date=it["date"]))
    contested = bool(opp)
    blob = " ".join(t for _, t in rel)
    site.update(
        contested=contested, issues=sorted(issues) if contested else [], sources=sources, opposition_quotes=quotes,
        source_url=quotes[0]["url"] if quotes else None,
        opposition_status=("Contested (issues stated)" if contested and issues else
                           "Contested (reasons unstated)" if contested else "No opposition recorded"),
        has_waste_heat=bool(WASTE_RE.search(blob)), has_s106_community=bool(S106_RE.search(blob)),
        news_items_matched=len(rel), opposition_items=len(opp),
    )
    return site


# Extra multilingual keywords per issue (word-start anchored; "$" marks whole-word end)
EXTRA = {
    "water_scarcity": "agua|sequia|acqua|eau$|wasser|droogte|vatten|vann",
    "grid_energy_bills": "energ|strom|grid|red electrica|reseau|netcongestie|consum|puissance|elektr|kraft$",
    "green_belt_countryside": "land$|agri|suelo|terre$|natur|forest|bois$|bosque|grun|farmland",
    "ecology_wildlife": "wildlife|biodiv|ecolog|natura|wetland|bird$|species|umwelt|environnement|medio ambiente",
    "flood_risk": "flood|inund|inond|hochwasser|overstrom",
    "noise": "noise|bruit|larm|ruido|rumore|stoy|buller",
    "air_fossil_pollution": "diesel|carbon|co2$|emission|climate|clima|klimat|air quality|backup gen",
    "housing_displacement": "housing|woning|logement|vivienda|wohnung|evict",
    "low_local_benefit": "local benefit|few jobs|tax break|subsid|colonial|colonizzazione|extractive|peu d'emplois",
}


def _extra_pat(s):
    return "|".join(f"\\b{a[:-1]}\\b" if a.endswith("$") else f"\\b{a}" for a in s.split("|"))


tax = [t for t in json.loads(UK_JSON.read_text(encoding="utf-8"))["taxonomy"] if "keyword_regex" in t]
ISSUE_RE = {}
for t in tax:
    kw = t["keyword_regex"]
    if t["id"] == "noise":  # drop metaphorical "hum"/"humming" (EU precision fix)
        kw = kw.replace(r"\bhum\b|humming|", "")
    pat = strip_acc(kw) + ("|\\b(?:" + NATIVE[t["id"]] + ")" if t["id"] in NATIVE else "")
    if t["id"] in EXTRA:
        pat += "|" + _extra_pat(EXTRA[t["id"]])
    ISSUE_RE[t["id"]] = re.compile(pat, re.I)
print("issues compiled:", len(ISSUE_RE), list(ISSUE_RE))


def main():
    raw = json.loads((TIDY / "eu_pipeline_raw.json").read_text(encoding="utf-8"))
    sites = raw["sites"]
    eu = [s for s in sites if s["country_code"] != "GB"]
    print("EU sites to query:", len(eu))

    # DCD RSS: one fetch, matched per site on city + operator token
    dcd = []
    try:
        dcd = parse_items(cached_get(DCD_URL, "dcd_rss", polite=False))
        for it in dcd:
            it["kind"] = "news"
    except Exception as e:
        print("DCD fetch failed:", e)
    print("DCD items:", len(dcd))

    t0 = time.time()
    with ThreadPoolExecutor(max_workers=WORKERS) as ex:
        news = list(ex.map(news_for, eu))
    print(f"Google News fetched in {time.time() - t0:.1f}s; items total:", sum(len(n) for n in news))

    for s, items in zip(eu, news):
        op_toks = op_tokens(s.get("operator"))
        dcd_hits = [it for it in dcd if strip_acc(s["city"]) in strip_acc(it["title"] + " " + it["snippet"])
                    and any(re.search(rf"\b{re.escape(t)}\b", strip_acc(it["title"] + " " + it["snippet"])) for t in op_toks)]
        tag_site(s, items + dcd_hits, op_toks)
        s["dcd_items_matched"] = len(dcd_hits)

    # UK: pass through with dashboard fields; add opposition_status parity
    uk = [s for s in sites if s["country_code"] == "GB"]
    for s in uk:
        s["contested"] = bool(s.get("contested"))
        s["issues"] = s.get("issues") or []
        s["opposition_status"] = ("Contested (issues stated)" if s["contested"] and s["issues"] else
                                  "Contested (reasons unstated)" if s["contested"] else "No opposition recorded")

    all_sites = uk + eu
    (TIDY / "eu_pipeline_enriched.json").write_text(json.dumps(
        {"generated": date.today().isoformat(), "n_sites": len(all_sites), "sites": all_sites},
        ensure_ascii=False, indent=1), encoding="utf-8")
    summarise(all_sites)


def summarise(sites):
    from collections import Counter, defaultdict
    by = defaultdict(list)
    for s in sites:
        if s["country_code"] != "GB":
            by["EU (continental)"].append(s)
        by[s["country_code"]].append(s)
    print(f'\n{"group":18}{"sites":>6}{"contested":>10}{"issue":>7}{"MW_sites":>9}{"MW_total":>10}')
    for g, ss in sorted(by.items(), key=lambda x: -len(x[1])):
        mw = [s["disclosed_mw"] for s in ss if s.get("disclosed_mw")]
        print(f'{g:18}{len(ss):>6}{sum(s["contested"] for s in ss):>10}{sum(bool(s["issues"]) for s in ss):>7}'
              f'{len(mw):>9}{sum(mw):>10.0f}')
    for g in ("GB", "EU (continental)"):
        ss = [s for s in sites if (s["country_code"] == "GB") == (g == "GB")]
        c = Counter(i for s in ss for i in s["issues"])
        print(f"top issues {g}: {c.most_common()}")
    print("EU contested, reasons unstated:", sum(1 for s in sites if s["country_code"] != "GB" and s["opposition_status"] == "Contested (reasons unstated)"))
    print("EU sites with >=1 source:", sum(1 for s in sites if s["country_code"] != "GB" and s.get("sources")))


if __name__ == "__main__":
    main()
