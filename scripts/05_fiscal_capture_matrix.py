"""Country-level fiscal capture matrix (8 core markets) -> data/tidy/eu_fiscal_capture.json

One unified statutory method for every market:
  Native Gross/MW = Assessed base/MW x Municipal rate  (+ fixed fully-local amount, DE only)
  Native Local/MW = Gross x Local retention %          (effective after national pools / tariffs)
  USD PPP/MW      = Native / OECD PPP factor           (factor = native currency per USD PPP)
Low / typical / high scenarios vary the municipal rate, base and retention within sourced bands.
In-kind value (DK district heat) is kept separate from cash tax and never added to it.
Municipal rates for host towns live in MUNICIPAL_HEBESATZ; 06 matches sites against them.
Status: planning-grade model; calibrated to audited bills (validated in 05b), not a forecast. Verify before publishing.
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TIDY = ROOT / "data/tidy"
TIDY.mkdir(parents=True, exist_ok=True)
EED = "EU EED (2023/1791 Art. 26): DC operators >= 500 kW report energy/KPI data; waste-heat reuse assessment for new/large DCs"

ROWS = [
    ("GB", "United Kingdom", "Business rates (NDR); England 50% local share retained subject to tariff/top-up; Scotland/Wales national pool",
     "Moderate / capped", "England: 50% local share (pre-2026 reset baseline); Wales and Scotland: national pool redistributed by government. See UK v1 rates model.",
     "No mandate. Heat-network zoning (Energy Act 2023) is the nearest instrument; no DC reuse obligation.",
     "EA (England), SEPA (Scotland), Natural Resources Wales, NIEA (Northern Ireland); local planning authorities", "high"),
    ("IE", "Ireland", "Commercial rates (local authority, locally set poundage)",
     "High local", "County/city councils keep rates; poundage set locally, so hosts capture the levy directly.",
     "No mandate. Large-energy-user connection policy (CRU) requires on-site generation/flexibility, not heat reuse.",
     "EPA Ireland (IE licensing); local authorities for planning", "medium"),
    ("NL", "Netherlands", "Onroerendezaakbelasting (OZB) municipal property tax on non-residential property",
     "High local", "Municipal OZB on non-residential property (WOZ value); municipality keeps the levy.",
     "No mandate; Warmtewet covers heat suppliers; EED reporting applies.",
     "Omgevingsdienst (regional environmental service) + provincial authority", "medium"),
    ("DE", "Germany", "Gewerbesteuer (trade tax), municipal rate (Hebesatz); Grundsteuer on property",
     "Moderate / capped", "Municipality keeps its share of trade tax but pays Gewerbesteuerumlage (~30%) to federal/state pool; Hebesatz floor applies.",
     "EnEfG (Energy Efficiency Act 2023): new DCs must reuse heat (10% from 2026, 15% 2027, 20% 2028) via ERF; plus EED reporting.",
     "BImSchG permit by Länder authorities (e.g. Hesse RP Darmstadt); municipal planning", "high"),
    ("FR", "France", "CFE (local business property tax, municipality/EPCI); CVAE phased out 2023-2024; IFER on network installations",
     "Moderate / capped", "CFE local; CVAE (partly local) phased out; IFER is national and partly shared with local authorities.",
     "No mandate; EED reporting; ADEME incentives for heat reuse.",
     "DREAL / ICPE regime under préfecture; local planning (PLU)", "medium"),
    ("ES", "Spain", "IBI (municipal property tax) + IAE (economic activities tax, municipal)",
     "High local", "IBI and IAE are municipal taxes; municipality keeps the bulk. Regional (CCAA) tax incentives may apply.",
     EED, "MITECO (national) + CCAA regional environmental authorities; municipal licences", "medium"),
    ("IT", "Italy", "IMU municipal property tax (D-category: 7.6% State share, remainder municipal)",
     "High local", "Municipality keeps the bulk of IMU on D-category buildings; 7.6% goes to the State.",
     EED, "ARPA (regional agencies) + MASE (national)", "medium"),
    ("SE", "Sweden", "Fastighetsavgift (national property fee) distributed via municipal equalisation",
     "Low / national pool", "Property fee is national; municipalities receive shares via state equalisation, not per-site retention.",
     "No mandate; hosts often connect to municipal district heating (e.g. Stockholm Exergi).",
     "Naturvårdsverket (national) + länsstyrelsen (county board)", "medium"),
    ("NO", "Norway", "Eiendomsskatt (municipal property tax, optional and set by municipality within state bounds)",
     "Moderate / capped", "Municipality can levy; statutory caps and state rules limit rate and base.",
     "No mandate; EED reporting applies. District heating connection common in Oslo.",
     "Miljødirektoratet (national) + county governor", "medium"),
    ("FI", "Finland", "Kiinteistövero (municipal real-estate tax on business property, rate bounds set by state)",
     "High local", "Municipality sets rate within state maxima and keeps the revenue.",
     "No national mandate; municipal district-heating networks (e.g. Helsinki) actively take DC heat. Heat reuse voluntary but common.",
     "AVI / ELY Centre (regional state administrative agencies)", "medium"),
    ("PL", "Poland", "Podatek od nieruchomości (municipal property tax on non-residential buildings and land)",
     "High local", "Municipal property tax; municipality keeps revenue; state caps per-m2 rates.",
     EED, "Regional Environmental Protection Inspectorate (WIOŚ) + marshal's office", "medium"),
    ("CH", "Switzerland", "Cantonal corporate tax with municipal multipliers; municipal property tax (cantonal rules)",
     "Moderate / capped", "Cantonal rules set shares between canton and municipalities; municipal multiplier is local.",
     "No federal mandate; cantonal energy laws (e.g. Zurich) encourage heat reuse.",
     "FOEN/BAFU (federal) + cantonal environmental offices", "medium"),
    ("BE", "Belgium", "Precompte immobilier (regional property tax) + municipal surcharges (centimes additionnels)",
     "Moderate / capped", "Region levies the base; municipalities add surcharges; split varies by region.",
     EED, "Regional: VMM/OMGEVING (Flanders), IBGE (Brussels), SPW (Wallonia)", "low"),
    ("DK", "Denmark", "Grundskyld (municipal land-value levy) + state property taxes",
     "Moderate / capped", "Land-value levy is municipal; equalisation via Kommunernes Landsforening pool; state taxes national.",
     "Municipal heat planning (varmeplan) encourages DC heat to district heating; no national mandate.",
     "Miljøstyrelsen (national) + municipal environmental approval", "medium"),
    ("AT", "Austria", "Grundsteuer (municipal property tax, low base); Ertragsanteile pooled via Finanzausgleich",
     "Low / national pool", "Local property tax is small; main revenue shared via national fiscal equalisation (Finanzausgleich).",
     EED, "Umweltbundesamt + Landes-Umweltbehörden / Bezirkshauptmannschaft", "low"),
    ("PT", "Portugal", "IMI (municipal property tax; non-residential rate 0.3-0.45%) + IMT",
     "High local", "IMI is municipal and retained by the municipality.",
     EED, "APA (national) + CCDR regional coordination", "medium"),
]




CORE = ["GB", "DE", "FR", "IE", "NL", "ES", "FI", "DK"]
# base / rate / ret: (low, typical, high). fixed: native per MW, fully local (not subject to retention).
# factor: native currency per USD PPP (OECD PPP, from Slough workbook where sourced).
UNIFIED = {
    "GB": dict(ccy="GBP", factor=0.7015, instrument="Non-domestic rates: rateable value x multiplier (0.508, 2026/27 HVM)",
               base=(214200, 214200, 130000), rate=(0.508, 0.508, 0.508), ret=(0.158, 0.206, 1.0), fixed=(0, 0, 0), in_kind=0,
               driver="Local retention share (20.6% typical after tariff/top-up; up to 100% in Enterprise Zones) and regional VOA valuation",
               in_kind_label="Section 106 local agreements (not valued)",
               in_kind_note="Section 106 agreements can fund local community benefits negotiated site by site. Not valued here, so the in-kind figure is 0.",
               explainer="Business rates are charged on the rateable value of the building a data centre sits in, and servers are exempt in all 8 markets. A typical council keeps about a fifth of the money after the national tariff and top-up system. A council with an Enterprise Zone can keep all of it, so its local figure can be several times higher than a typical one.",
               variance="Retention is the main swing: typical councils keep about 21%, Enterprise Zone sites 100%. Low = a council paying a larger tariff; high = Enterprise Zone retention on a lower-valued site.",
               formula="Gross = RV/MW x 0.508 multiplier; local = gross x retention (typical 20.6%, low 15.8%, high 100%); USD PPP = GBP / 0.7015. Typical RV GBP 214k/MW from VOA list (Slough, 416 MW)."),
    "DE": dict(ccy="EUR", factor=0.71891, instrument="Trade tax (Gewerbesteuer): profit base x 3.5% x Hebesatz, plus Grundsteuer B",
               base=(507600, 507600, 507600), rate=(0.07, 0.1435, 0.203), ret=(0.79, 0.79, 0.79), fixed=(1400, 1400, 1400), in_kind=0,
               driver="Municipal Gewerbesteuer multiplier (Hebesatz: 200%-580% in the model; some towns 800%+)",
               in_kind_label="Waste-heat reuse mandate (EnEfG), not valued",
               in_kind_note="EnEfG requires new data centres to reuse waste heat (10% from 2026, 15% in 2027, 20% in 2028). Not monetised, because offtake contracts are site-specific.",
               explainer="Trade tax (Gewerbesteuer) is charged on a company's taxable profit, with each municipality setting its own multiplier (Hebesatz), and servers are exempt. The municipality keeps about 79% after a fixed transfer to federal and state pools, and a small property tax adds a local amount. Multipliers run from about 200% to over 800%, so the same operator can pay several times more in one town than in another.",
               variance="Multiplier is the main swing (Hebesatz 200%-580% in the model). Low/high flex the multiplier only; the 21% Umlage and property tax are fixed.",
               formula="Taxable base 507,600 EUR/MW (derived from Hanau at 458%) x 3.5% x Hebesatz; 79% retained after Umlage; + Grundsteuer B 1,400 EUR/MW fully local; USD PPP = EUR / 0.7189."),
    "FR": dict(ccy="EUR", factor=0.73, instrument="CFE + TFPB (commune / EPCI rates on assessed shell value)",
               base=(3500000, 3500000, 3500000), rate=(0.0078, 0.0117, 0.0178), ret=(0.75, 0.75, 0.75), fixed=(0, 0, 0), in_kind=0,
               driver="Commune-level property & business tax rates (TFPB + CFE, combined rate 0.78%-1.78%)",
               in_kind_label="None material",
               in_kind_note="No material in-kind local value identified. EED reporting and heat reuse are voluntary.",
               explainer="The local business property tax (CFE) and the property tax on built structures (TFPB) apply to the building, not the servers. About three quarters of the money goes to the commune and intercommunal body, with the rest going to the State. Combined rates differ by roughly two to three times across French communes, so the local figure depends on which commune hosts the site.",
               variance="Commune + EPCI combined rates vary about 2.3x (0.78%-1.78% effective in the model).",
               formula="Assessed shell 3.5M EUR/MW x effective TFPB+CFE rate; 75% retained by commune/EPCI; USD PPP = EUR / 0.73."),
    "IE": dict(ccy="EUR", factor=0.9039, instrument="Commercial rates: rateable valuation x annual rate on valuation (ARV)",
               base=(117500, 117500, 152000), rate=(0.20, 0.32, 0.32), ret=(1.0, 1.0, 1.0), fixed=(0, 0, 0), in_kind=0,
               driver="County council ARV (0.20-0.32) x rateable valuation (rural vs Dublin-area councils)",
               in_kind_label="None material",
               in_kind_note="No material in-kind local value identified.",
               explainer="Commercial rates are charged on a valuation of the building, multiplied by a rate each council sets (the annual rate on valuation). The council keeps all of it, and servers are exempt. Rural councils set lower rates than Dublin-area councils and valuations also differ, so the same site can pay a noticeably different amount depending on the county.",
               variance="ARV band 0.20 (rural) to 0.32 (Dublin-area) plus valuation differences; 100% council retention.",
               formula="Rateable valuation 117,500 EUR/MW x ARV; high uses a Dublin-area valuation of 152,000 EUR/MW; USD PPP = EUR / 0.9039."),
    "NL": dict(ccy="EUR", factor=0.78, instrument="Municipal property tax on non-residential property (OZB, on WOZ value)",
               base=(5500000, 5500000, 5500000), rate=(0.0025, 0.0045, 0.0075), ret=(1.0, 1.0, 1.0), fixed=(0, 0, 0), in_kind=0,
               driver="Municipal property tax rate (OZB: 0.25%-0.75% of WOZ value)",
               in_kind_label="None material",
               in_kind_note="No material in-kind local value identified. Heat networks are regional and not valued here.",
               explainer="The municipal property tax on non-residential buildings (OZB) is charged on the WOZ value of the property, and servers are exempt. The municipality keeps all of it. Non-residential OZB rates differ roughly threefold between municipalities, so the same building can pay very different amounts across the country.",
               variance="Non-residential OZB rates differ about threefold (0.25% to 0.75% of WOZ value in the model).",
               formula="WOZ value 5.5M EUR/MW x OZB rate; 100% retained by municipality; USD PPP = EUR / 0.78."),
    "ES": dict(ccy="EUR", factor=0.61, instrument="Municipal IBI + IAE + ICIO (annualised over 20 years)",
               base=(2000000, 2000000, 2000000), rate=(0.0061, 0.01075, 0.0166), ret=(0.9, 0.9, 0.9), fixed=(0, 0, 0), in_kind=0,
               driver="Municipal property tax (IBI: 0.4%-1.1%) & up to 95% local construction-tax waivers",
               in_kind_label="None material",
               in_kind_note="No material in-kind local value identified.",
               explainer="The municipal property tax (IBI) and economic activities tax (IAE) apply to the property and the business, with the construction levy (ICIO) spread over 20 years. Servers are exempt, and about 90% stays with the municipality. Councils often grant large rebates on IBI and ICIO, so the amount can fall sharply from one municipality to the next.",
               variance="Rebates (bonificaciones) of up to 95% on ICIO and IBI drive the low end; the high end reflects full IBI at the top of the band.",
               formula="Cadastral value 2.0M EUR/MW x effective rate (IBI + IAE + annualised ICIO); 90% retained; USD PPP = EUR / 0.61."),
    "FI": dict(ccy="EUR", factor=0.82, instrument="Kiinteistövero: municipal real-estate tax on business property",
               base=(2200000, 2200000, 2200000), rate=(0.0093, 0.0135, 0.0200), ret=(1.0, 1.0, 1.0), fixed=(0, 0, 0), in_kind=0,
               driver="Municipal building tax rate (kiinteistövero: 0.93%-2.00%)",
               in_kind_label="District-heat tie-ins (e.g. Espoo), not valued",
               in_kind_note="Commercial district-heat tie-ins (e.g. Espoo) sell waste heat to local heating networks. Value depends on contracts and is excluded from the cash figure.",
               explainer="The municipal real-estate tax (kiinteistövero) is charged on the tax value of business property, and servers are exempt. The municipality keeps all of it. The rate has to sit within a national band of 0.93% to 2.00%, so councils differ by about two times for the same building.",
               variance="Constrained inside the national 0.93%-2.00% band (about 2x spread). District-heat upside is not counted.",
               formula="Tax valuation 2.2M EUR/MW x municipal rate; 100% retained; USD PPP = EUR / 0.82."),
    "DK": dict(ccy="DKK", factor=6.9217, instrument="Grundskyld (land value levy) + optional commercial surcharge (dækningsafgift)",
               base=(9690000, 9690000, 9690000), rate=(0.0043, 0.01, 0.02), ret=(1.0, 1.0, 1.0), fixed=(0, 0, 0), in_kind=32000,
               driver="Whether the municipality levies the commercial surcharge (dækningsafgift: 0% vs up to 1%) + district-heat tie-in",
               in_kind_label="Avoided district-heating cost (waste-heat supply to municipal heat networks)",
               in_kind_note="Municipal district heating networks can take waste heat from a data centre. The 32,000 USD PPP/MW figure is an estimate of avoided district-heating cost. It is a service value, not tax, and is kept separate from the cash figures.",
               explainer="Cash property tax (grundskyld, plus the optional commercial surcharge dækningsafgift) goes to the municipality and is small, and servers are exempt. The larger local value is in-kind: municipal district heating networks can take waste heat from a data centre, and that is shown separately and not counted as tax. Whether a council levies the surcharge and whether it connects a site to heat networks drives most of the variation.",
               variance="Cash tax: rural councils with no surcharge (low) to urban councils with a 1% surcharge (high). In-kind heat value depends on the heat-network connection.",
               formula="Assessed land value 9.69M DKK/MW x rate (low 0.43%, typical 1.0%, high 2.0% incl. surcharge); 100% retained; USD PPP = DKK / 6.9217. In-kind 32,000 USD PPP/MW kept separate."),
}

# DE Hebesatz (multiplier) for host towns. Keys are folded names (lowercase, accents removed, ß->ss).
MUNICIPAL_HEBESATZ = {
    "frankfurt": ("Frankfurt am Main", 460, ""),
    "hanau": ("Hanau", 458, "2026 rate per Hanau Haushaltsplan (was 430% earlier)"),
    "berlin": ("Berlin", 410, "Berlin Gewerbesteuer Hebesatz 410% (Grundsteuer B 810% is a different tax, not used)"),
    "munchen": ("München", 490, ""),
    "hattersheim": ("Hattersheim am Main", 390, "Per brief; verify against municipal ordinance"),
    "ludwigsfelde": ("Ludwigsfelde", 350, "Per brief; verify against municipal ordinance"),
    "grosskrotzenburg": ("Großkrotzenburg", 380, "Per brief; verify against municipal ordinance"),
    "baruth": ("Baruth/Mark", 320, "Per brief; verify against municipal ordinance"),
    "dusseldorf": ("Düsseldorf", 440, ""),
    "hamburg": ("Hamburg", 470, ""),
}
# Not yet sourced (no published rate pulled in this run): Amsterdam, Haarlemmermeer, Groningen, Lelystad, Aalsmeer, Rotterdam (NL);
# Helsinki, Espoo, Kajaani, Kouvola, Mäntsälä, Hamina, Forssa (FI); South Dublin, Fingal, Dublin, Meath, Wicklow, Clare, Galway (IE);
# Copenhagen, Høje-Taastrup, Ballerup, Odense, Viborg, Esbjerg, Fredericia (DK); GB, FR, ES towns. Sites in these fall back to country typical.


def build(cc):
    u = UNIFIED[cc]
    f = u["factor"]
    sc = {}
    for i, k in enumerate(("low", "typ", "high")):
        g = u["base"][i] * u["rate"][i] + u["fixed"][i]
        l = u["base"][i] * u["rate"][i] * u["ret"][i] + u["fixed"][i]
        sc[k] = dict(gross_native=g, local_native=l, gross_usd=g / f, local_usd=l / f)
    t = sc["typ"]
    gross, local = round(t["gross_usd"]), round(t["local_usd"])
    return dict(
        gross_per_mw_usd_ppp=gross, local_per_mw_usd_ppp=local, national_per_mw_usd_ppp=gross - local,
        local_low_usd_ppp=round(sc["low"]["local_usd"]), local_high_usd_ppp=round(sc["high"]["local_usd"]),
        gross_low_usd_ppp=round(sc["low"]["gross_usd"]), gross_high_usd_ppp=round(sc["high"]["gross_usd"]),
        local_retention_pct=t["local_native"] / t["gross_native"],
        in_kind_per_mw_usd_ppp=u["in_kind"], in_kind_label=u["in_kind_label"], in_kind_note=u["in_kind_note"],
        council_driver=u["driver"], explainer_text=u["explainer"], council_variance_note=u["variance"],
        formula_note=u["formula"], basis="Unified statutory model, typical council", benchmark_type="unified_statutory",
        tax_instrument=u["instrument"], currency=u["ccy"], ppp_factor_native_per_usd=f,
        statutory=dict(base=list(u["base"]), rate=list(u["rate"]), ret=list(u["ret"]), fixed=list(u["fixed"])),
    )


def fold(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s.replace("ß", "ss")).encode("ascii", "ignore").decode().lower()
    return re.sub(r"\s+", " ", s).strip()


def municipal_rates():
    """Host-town cash local tax per MW (DE only: sourced Hebesatz). Same formula as the country model."""
    u = UNIFIED["DE"]; f = u["factor"]
    out = {}
    for key, (town, h, note) in MUNICIPAL_HEBESATZ.items():
        rate = 0.035 * h / 100
        gross_n = u["base"][1] * rate + u["fixed"][1]
        local_n = u["base"][1] * rate * u["ret"][1] + u["fixed"][1]
        out[key] = dict(country="DE", town=town, hebesatz_pct=h, rate_label=f"Hebesatz {h}%",
                        gross_cash_usd_ppp=round(gross_n / f), local_cash_usd_ppp=round(local_n / f), note=note)
    return out


def main():
    countries = []
    rows = {c[0]: c for c in ROWS}
    for cc in CORE:
        _, name, tax, tier, note, heat, reg, conf = rows[cc]
        b = build(cc)
        b.update(waste_heat_rule=heat)
        countries.append(dict(country_code=cc, country_name=name, local_tax_instrument=tax, local_retention_tier=tier,
                              local_retention_note=note, waste_heat_rule=heat, env_regulator=reg, confidence=conf, benefit=b))
    mun = municipal_rates()
    (TIDY / "eu_fiscal_capture.json").write_text(json.dumps(dict(
        framework="Unified statutory model: gross = base x rate (+fixed); local = gross x retention; USD PPP = native / factor. In-kind kept separate.",
        status="planning-grade; calibrated to audited bills (see 05b Validation sheet); verify before publishing",
        countries=countries, municipal_rates=mun), indent=1, ensure_ascii=False), encoding="utf-8")
    for c in countries:
        b = c["benefit"]
        print(f'{c["country_code"]:<3} cash L/T/H {b["local_low_usd_ppp"]:>7,} {b["local_per_mw_usd_ppp"]:>7,} {b["local_high_usd_ppp"]:>7,}'
              f'  gross {b["gross_per_mw_usd_ppp"]:>7,}  in-kind {b["in_kind_per_mw_usd_ppp"]:>6,}  ret {b["local_retention_pct"]:.3f}')
    print("municipal rates:", len(mun), "countries", len(countries))


if __name__ == "__main__":
    main()
