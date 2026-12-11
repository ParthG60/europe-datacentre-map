"""Seed the pipeline: UK (GB) schemes + continental Europe (MapOfDataCenters + curated registry).

Outputs:
  data/raw/eu_curated_schemes.json   (curated registry, written by this script)
  data/raw/mapofdc_<CC>.html         (cached country pages)
  data/raw/mapofdc_detail/<slug>.html (cached detail pages, used for lat/lon JSON-LD)
  data/tidy/eu_pipeline_raw.json
"""
import json, re, time, html as htmllib
from datetime import date
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parent.parent
RAW, TIDY = ROOT / "data/raw", ROOT / "data/tidy"
DETAIL = RAW / "mapofdc_detail"
UK_JSON = Path("/home/parth/analysis-projects/projects/Slough datacentre/uk_opposition_map/site/data/uk_dc_dashboard.json")
for p in (RAW, TIDY, DETAIL):
    p.mkdir(parents=True, exist_ok=True)

CORE = ["GB", "DE", "FR", "IE", "NL", "ES", "FI", "DK"]  # Europe v2 scope; GB comes from the UK v1 passthrough
COUNTRIES = {  # CC: (slug, name); continental core markets only
    "IE": ("ireland", "Ireland"), "NL": ("netherlands", "Netherlands"), "DE": ("germany", "Germany"),
    "FR": ("france", "France"), "ES": ("spain", "Spain"), "FI": ("finland", "Finland"), "DK": ("denmark", "Denmark"),
}
KEEP_STATUS = {"Under construction": "Under Construction", "Planned": "Early / Pre-app", "Cancelled": "Refused / Withdrawn"}
UA = {"User-Agent": "Mozilla/5.0 (research; eu-datacentre-map)"}

# Curated registry. Coordinates are town/site-level approximations from public reporting
# (coord_precision="town"); lifecycle is best-known status and must be re-verified before publication.
CURATED = [
    # Netherlands
    dict(site_name="Meta Zeewolde data centre (Zeewolde)", operator="Meta", city="Zeewolde", cc="NL", lat=52.33, lon=5.42, mw=200, lifecycle="Refused / Withdrawn", q="Zeewolde Meta datacenter"),
    dict(site_name="Microsoft Agriport data centre (Middenmeer)", operator="Microsoft", city="Middenmeer", cc="NL", lat=52.80, lon=5.07, mw=None, lifecycle="Operating / Under Construction (verify)", q="Middenmeer Microsoft datacenter"),
    dict(site_name="Google Agriport data centre (Middenmeer)", operator="Google", city="Middenmeer", cc="NL", lat=52.81, lon=5.10, mw=None, lifecycle="Operating / Under Construction (verify)", q="Middenmeer Google datacenter"),
    dict(site_name="Google Eemshaven data centre (Groningen)", operator="Google", city="Eemshaven", cc="NL", lat=53.44, lon=6.84, mw=None, lifecycle="Operating (verify)", q="Eemshaven Google datacenter"),
    dict(site_name="QTS Groningen data centre", operator="QTS", city="Groningen", cc="NL", lat=53.22, lon=6.57, mw=None, lifecycle="Unknown (verify)", q="Groningen QTS datacenter"),
    dict(site_name="Equinix / Digital Realty Haarlemmermeer campus (Schiphol-Rijk)", operator="Equinix; Digital Realty", city="Haarlemmermeer", cc="NL", lat=52.31, lon=4.76, mw=None, lifecycle="Moratorium area (verify)", q="Haarlemmermeer datacenter moratorium"),
    # Ireland
    dict(site_name="AWS Clonshaugh / Mulhuddart campus (Dublin)", operator="Amazon Web Services", city="Mulhuddart", cc="IE", lat=53.39, lon=-6.38, mw=None, lifecycle="Operating / Expanding (verify)", q="Mulhuddart Amazon data centre"),
    dict(site_name="Vantage Data Centers Profile Park (Dublin)", operator="Vantage Data Centers", city="Clondalkin", cc="IE", lat=53.32, lon=-6.40, mw=None, lifecycle="Operating (verify)", q="Clondalkin Vantage data centre"),
    dict(site_name="Equinix DB8 Profile Park (Dublin)", operator="Equinix", city="Clondalkin", cc="IE", lat=53.32, lon=-6.41, mw=None, lifecycle="Operating (verify)", q="Clondalkin Equinix data centre"),
    dict(site_name="Echelon DUB10 (Clondalkin, Dublin)", operator="Echelon Data Centres", city="Clondalkin", cc="IE", lat=53.31, lon=-6.42, mw=None, lifecycle="Unknown (verify)", q="Echelon DUB10 Clondalkin data centre"),
    dict(site_name="Echelon DUB20 (Arklow)", operator="Echelon Data Centres", city="Arklow", cc="IE", lat=52.80, lon=-6.15, mw=None, lifecycle="Planned (verify)", q="Echelon Arklow data centre"),
    dict(site_name="Microsoft Grange Castle (Dublin)", operator="Microsoft", city="Clondalkin", cc="IE", lat=53.31, lon=-6.43, mw=None, lifecycle="Operating (verify)", q="Grange Castle Microsoft data centre"),
    dict(site_name="Meta Clonee data centre (Meath)", operator="Meta", city="Clonee", cc="IE", lat=53.42, lon=-6.50, mw=None, lifecycle="Operating (verify)", q="Clonee Meta data centre"),
    dict(site_name="Google Grange Castle campus (Clondalkin)", operator="Google", city="Clondalkin", cc="IE", lat=53.31, lon=-6.45, mw=None, lifecycle="Refused by South Dublin County Council (verify)", q="Google Grange Castle data centre refused"),
    dict(site_name="EngineNode Bracetown (Meath)", operator="EngineNode", city="Bracetown", cc="IE", lat=53.52, lon=-6.66, mw=None, lifecycle="Planned (verify)", q="Bracetown data centre"),
    dict(site_name="Herbata / Art Data Centres Ennis (Clare)", operator="Art Data Centres; Herbata", city="Ennis", cc="IE", lat=52.84, lon=-8.98, mw=None, lifecycle="Under Construction, appealed (verify)", q="Ennis data centre appeal"),
    # Spain
    dict(site_name="AWS Aragon campus (Villanueva de Gallego)", operator="Amazon Web Services", city="Villanueva de Gallego", cc="ES", lat=41.67, lon=-0.92, mw=None, lifecycle="Under Construction (verify)", q="Aragon Amazon centro de datos agua Ebro", alias=["Aragon", "Aragón", "Gállego", "Gallego", "Ebro"]),
    dict(site_name="Meta Talavera de la Reina campus", operator="Meta", city="Talavera de la Reina", cc="ES", lat=39.96, lon=-4.83, mw=None, lifecycle="Planned (verify)", q="Talavera Meta centro de datos agua Tajo", alias=["Talavera"]),
    dict(site_name="Microsoft Meco campus (Madrid)", operator="Microsoft", city="Meco", cc="ES", lat=40.56, lon=-3.36, mw=None, lifecycle="Operating / Planned (verify)", q="Meco Microsoft centro de datos", alias=["Meco"]),
    dict(site_name="Microsoft San Sebastian de los Reyes campus", operator="Microsoft", city="San Sebastian de los Reyes", cc="ES", lat=40.55, lon=-3.63, mw=None, lifecycle="Operating / Planned (verify)", q="San Sebastián de los Reyes Microsoft centro de datos", alias=["San Sebastián de los Reyes", "San Sebastian de los Reyes"]),
    dict(site_name="Merlin Properties / Edged Getafe campus", operator="Merlin Properties; Edged", city="Getafe", cc="ES", lat=40.31, lon=-3.73, mw=None, lifecycle="Operating (verify)", q="Getafe Merlin centro de datos", alias=["Getafe"]),
    dict(site_name="Merlin Properties Alava campus (Vitoria)", operator="Merlin Properties", city="Vitoria-Gasteiz", cc="ES", lat=42.85, lon=-2.67, mw=None, lifecycle="Planned (verify)", q="Álava Merlin centro de datos", alias=["Álava", "Alava"]),
    dict(site_name="Nabiax Alcala de Henares campus", operator="Nabiax", city="Alcala de Henares", cc="ES", lat=40.48, lon=-3.36, mw=None, lifecycle="Planned (verify)", q="Alcalá de Henares Nabiax centro de datos", alias=["Alcalá", "Alcala"]),
    dict(site_name="Blackstone Calatorao campus (Aragon)", operator="Blackstone", city="Calatorao", cc="ES", lat=41.46, lon=-1.37, mw=None, lifecycle="Planned (verify)", q="Calatorao Blackstone centro de datos", alias=["Calatorao", "Calatayud"]),
    # Germany
    dict(site_name="Hattersheim hyperscale campus (Main-Taunus)", operator="Multiple hyperscale", city="Hattersheim", cc="DE", lat=50.07, lon=8.53, mw=None, lifecycle="Planned (verify)", q="Hattersheim Rechenzentrum Widerstand"),
    dict(site_name="Hanau / Grosskrotzenburg data centre campus", operator="Vantage; AWS", city="Großkrotzenburg", cc="DE", lat=50.17, lon=8.99, mw=None, lifecycle="Planned (verify)", q="Großkrotzenburg Rechenzentrum", alias=["Hanau", "Großkrotzenburg", "Grosskrotzenburg"]),
    dict(site_name="Vantage BER1 (Ludwigsfelde, Brandenburg)", operator="Vantage Data Centers", city="Ludwigsfelde", cc="DE", lat=52.30, lon=13.26, mw=None, lifecycle="Under Construction (verify)", q="Ludwigsfelde Rechenzentrum Wasser", alias=["Ludwigsfelde"]),
    dict(site_name="NTT Berlin data centre campus", operator="NTT", city="Berlin", cc="DE", lat=52.50, lon=13.40, mw=None, lifecycle="Operating / Planned (verify)", q="Berlin Rechenzentrum NTT Protest", alias=["Berlin-Brandenburg"]),
    dict(site_name="Digital Realty / Maincubes Frankfurt campus (Offenbach)", operator="Digital Realty; Maincubes", city="Offenbach", cc="DE", lat=50.10, lon=8.76, mw=None, lifecycle="Operating (verify)", q="Offenbach Maincubes Rechenzentrum"),
    dict(site_name="Microsoft Bedburg / Bergheim campus (Rhenish lignite region)", operator="Microsoft", city="Bergheim", cc="DE", lat=50.98, lon=6.58, mw=None, lifecycle="Planned (verify)", q="Bedburg Microsoft Rechenzentrum Braunkohle", alias=["Bedburg", "Bergheim"]),
    dict(site_name="Google Dietzenbach campus", operator="Google", city="Dietzenbach", cc="DE", lat=50.00, lon=8.80, mw=None, lifecycle="Operating / Planned (verify)", q="Dietzenbach Google Rechenzentrum"),
    # France
    dict(site_name="Digital Realty MRS4 / MRS5 (Marseille)", operator="Digital Realty", city="Marseille", cc="FR", lat=43.33, lon=5.37, mw=None, lifecycle="Planned (verify)", q="Marseille Digital Realty data center contesté", alias=["Marseille"]),
    dict(site_name="CloudHQ Lisses campus (Essonne)", operator="CloudHQ", city="Lisses", cc="FR", lat=48.63, lon=2.38, mw=None, lifecycle="Planned (verify)", q="Lisses CloudHQ data center opposition"),
    dict(site_name="Microsoft / AWS Paris-Saclay & Les Ulis campuses", operator="Microsoft; AWS", city="Les Ulis", cc="FR", lat=48.68, lon=2.20, mw=None, lifecycle="Operating / Planned (verify)", q="Les Ulis data center Paris-Saclay", alias=["Saclay", "Les Ulis"]),
    dict(site_name="Data4 Marcoussis campus (Essonne)", operator="Data4", city="Marcoussis", cc="FR", lat=48.64, lon=2.20, mw=None, lifecycle="Planned (verify)", q="Marcoussis Data4 data center opposition"),
    dict(site_name="Equinix PA10 (Saint-Denis)", operator="Equinix", city="Saint-Denis", cc="FR", lat=48.93, lon=2.36, mw=None, lifecycle="Operating (verify)", q="Saint-Denis Equinix PA10 chaleur fatale", alias=["Saint-Denis"]),
    dict(site_name="Interxion / Digital Realty La Courneuve campus", operator="Digital Realty (ex-Interxion)", city="La Courneuve", cc="FR", lat=48.93, lon=2.40, mw=None, lifecycle="Operating (verify)", q="La Courneuve data center", alias=["La Courneuve"]),
    dict(site_name="Brookfield / Mistral AI campus (Cambrai)", operator="Brookfield; Mistral AI", city="Cambrai", cc="FR", lat=50.17, lon=3.23, mw=None, lifecycle="Planned (verify)", q="Cambrai data center Brookfield Mistral", alias=["Cambrai"]),
    # Italy
    dict(site_name="Microsoft Melzo / San Vittore Olona campus (Milan)", operator="Microsoft", city="Melzo", cc="IT", lat=45.52, lon=9.43, mw=None, lifecycle="Planned / Operating (verify)", q="Melzo data center Microsoft", alias=["San Vittore Olona"]),
    dict(site_name="AWS Milan (Lombardy) campus", operator="Amazon Web Services", city="Milano", cc="IT", lat=45.46, lon=9.19, mw=None, lifecycle="Operating (verify)", q="Lombardia Amazon data center Milano"),
    dict(site_name="Vantage MIL1 / MIL2 (Milan)", operator="Vantage Data Centers", city="Settimo Milanese", cc="IT", lat=45.49, lon=9.33, mw=None, lifecycle="Operating / Planned (verify)", q="Vantage data center Milano Settimo"),
    dict(site_name="Equinix ML5 (Milan)", operator="Equinix", city="Milano", cc="IT", lat=45.52, lon=9.21, mw=None, lifecycle="Operating (verify)", q="Equinix ML5 Milano data center"),
    dict(site_name="Aruba Global Cloud Data Center (Ponte San Pietro)", operator="Aruba", city="Ponte San Pietro", cc="IT", lat=45.73, lon=9.57, mw=None, lifecycle="Operating (verify)", q="Ponte San Pietro Aruba data center"),
    # Nordics
    dict(site_name="TikTok / Green Mountain Hamar campus", operator="TikTok; Green Mountain", city="Hamar", cc="NO", lat=60.79, lon=11.07, mw=None, lifecycle="Operating / Expanding (verify)", q="Hamar datasenter TikTok Nammo strøm", alias=["Hamar", "Nammo"]),
    dict(site_name="Google Skien data centre (Gromstul)", operator="Google", city="Skien", cc="NO", lat=59.20, lon=9.61, mw=240, lifecycle="Operating / Planned (verify)", q="Skien Google datasenter Gromstul", alias=["Gromstul", "Skien"]),
    dict(site_name="Microsoft Espoo data centre campus", operator="Microsoft", city="Espoo", cc="FI", lat=60.20, lon=24.66, mw=None, lifecycle="Operating (verify)", q="Espoo Microsoft datakeskus Fortum lämpö", alias=["Espoo"]),
    dict(site_name="Microsoft Kirkkonummi / Vihti campus", operator="Microsoft", city="Kirkkonummi", cc="FI", lat=60.12, lon=24.44, mw=None, lifecycle="Planned (verify)", q="Kirkkonummi Microsoft datakeskus", alias=["Kirkkonummi", "Vihti"]),
    dict(site_name="Google Hamina data centre", operator="Google", city="Hamina", cc="FI", lat=60.57, lon=27.20, mw=None, lifecycle="Operating (verify)", q="Hamina Google datakeskus", alias=["Hamina"]),
    dict(site_name="Google Muhos data centre", operator="Google", city="Muhos", cc="FI", lat=64.80, lon=25.97, mw=None, lifecycle="Planned (verify)", q="Muhos Google datakeskus", alias=["Muhos"]),
    dict(site_name="Google Kajaani data centre", operator="Google", city="Kajaani", cc="FI", lat=64.23, lon=27.73, mw=None, lifecycle="Planned (verify)", q="Kajaani Google datakeskus", alias=["Kajaani"]),
    dict(site_name="AWS Eskilstuna campus", operator="Amazon Web Services", city="Eskilstuna", cc="SE", lat=59.37, lon=16.51, mw=None, lifecycle="Under Construction (verify)", q="Eskilstuna AWS datacenter", alias=["Eskilstuna"]),
    dict(site_name="AWS Katrineholm campus", operator="Amazon Web Services", city="Katrineholm", cc="SE", lat=58.99, lon=16.21, mw=None, lifecycle="Planned (verify)", q="Katrineholm AWS datacenter", alias=["Katrineholm"]),
    dict(site_name="AWS Vasteras campus", operator="Amazon Web Services", city="Västerås", cc="SE", lat=59.61, lon=16.54, mw=None, lifecycle="Planned (verify)", q="Västerås AWS datacenter", alias=["Västerås", "Vasteras"]),
    dict(site_name="Microsoft Gavle campus", operator="Microsoft", city="Gävle", cc="SE", lat=60.67, lon=17.14, mw=None, lifecycle="Planned / Under Construction (verify)", q="Gävle Microsoft datacenter", alias=["Gävle", "Gavle"]),
    dict(site_name="Microsoft Sandviken campus", operator="Microsoft", city="Sandviken", cc="SE", lat=60.62, lon=16.77, mw=None, lifecycle="Planned (verify)", q="Sandviken Microsoft datacenter", alias=["Sandviken"]),
    dict(site_name="Microsoft Staffanstorp campus", operator="Microsoft", city="Staffanstorp", cc="SE", lat=55.63, lon=13.19, mw=None, lifecycle="Planned (verify)", q="Staffanstorp Microsoft datacenter", alias=["Staffanstorp"]),
    dict(site_name="Meta Lulea data centre", operator="Meta", city="Luleå", cc="SE", lat=65.58, lon=22.15, mw=None, lifecycle="Operating (verify)", q="Luleå Meta datacenter", alias=["Luleå", "Lulea"]),
    dict(site_name="EcoDataCenter Falun campus", operator="EcoDataCenter", city="Falun", cc="SE", lat=60.61, lon=15.63, mw=None, lifecycle="Planned / Under Construction (verify)", q="Falun EcoDataCenter", alias=["Falun"]),
    # --- Expansion (Dec 2026): public pipeline/operating-expansion projects MapOfDC misses. Coords town-level
    # from public reporting, lifecycle placeholders pending verification. "Operating / Expanding" maps to
    # Under Construction in 06 (existing convention for expansions). Skipped as already covered:
    # Maincubes Offenbach, Google Dietzenbach, Hanau/Grosskrotzenburg, Data4 Marcoussis, AWS Aragon, Google Grange Castle.
    # Ireland
    dict(site_name="Vantage Data Centers DUB11 / DUB12 (Dublin)", operator="Vantage Data Centers", city="Dublin", cc="IE", lat=53.36, lon=-6.36, mw=None, lifecycle="Planned (verify)", q="Vantage DUB11 DUB12 Dublin data centre"),
    dict(site_name="EdgeConneX Grange Castle campus (Clondalkin)", operator="EdgeConneX", city="Clondalkin", cc="IE", lat=53.31, lon=-6.44, mw=None, lifecycle="Operating / Expanding (verify)", q="EdgeConneX Grange Castle Dublin data centre"),
    dict(site_name="CyrusOne Grange Castle campus (Clondalkin)", operator="CyrusOne", city="Clondalkin", cc="IE", lat=53.31, lon=-6.46, mw=None, lifecycle="Operating / Expanding (verify)", q="CyrusOne Grange Castle Dublin data centre"),
    dict(site_name="Digital Realty Profile Park (Clondalkin)", operator="Digital Realty", city="Clondalkin", cc="IE", lat=53.32, lon=-6.42, mw=None, lifecycle="Operating / Expanding (verify)", q="Digital Realty Profile Park Dublin data centre"),
    dict(site_name="AWS Drogheda campus (Co. Louth)", operator="Amazon Web Services", city="Drogheda", cc="IE", lat=53.72, lon=-6.35, mw=None, lifecycle="Planned (verify)", q="AWS Drogheda data centre"),
    dict(site_name="JCD Cork data centre (Cork)", operator="JCD", city="Cork", cc="IE", lat=51.86, lon=-8.33, mw=None, lifecycle="Planned (verify)", q="JCD Cork data centre"),
    # Germany
    dict(site_name="Iron Mountain FRA-2 (Frankfurt)", operator="Iron Mountain", city="Frankfurt am Main", cc="DE", lat=50.08, lon=8.66, mw=None, lifecycle="Operating / Expanding (verify)", q="Iron Mountain Frankfurt FRA-2 Rechenzentrum"),
    dict(site_name="CyrusOne FRA6 / FRA7 (Frankfurt)", operator="CyrusOne", city="Frankfurt am Main", cc="DE", lat=50.05, lon=8.62, mw=None, lifecycle="Under Construction (verify)", q="CyrusOne Frankfurt FRA6 FRA7 Rechenzentrum"),
    dict(site_name="Equinix FR15 (Frankfurt)", operator="Equinix", city="Frankfurt am Main", cc="DE", lat=50.09, lon=8.63, mw=None, lifecycle="Operating / Expanding (verify)", q="Equinix FR15 Frankfurt Rechenzentrum"),
    dict(site_name="STACK Infrastructure Frankfurt campus (Eschborn)", operator="STACK Infrastructure", city="Eschborn", cc="DE", lat=50.14, lon=8.57, mw=None, lifecycle="Planned (verify)", q="STACK Infrastructure Frankfurt Eschborn Rechenzentrum"),
    dict(site_name="CloudHQ Offenbach campus", operator="CloudHQ", city="Offenbach am Main", cc="DE", lat=50.10, lon=8.76, mw=None, lifecycle="Planned (verify)", q="CloudHQ Offenbach Rechenzentrum"),
    dict(site_name="Vantage FRA2 campus (Raunheim)", operator="Vantage Data Centers", city="Raunheim", cc="DE", lat=50.00, lon=8.43, mw=None, lifecycle="Planned (verify)", q="Vantage Raunheim Rechenzentrum"),
    dict(site_name="Data4 Hanau campus", operator="Data4", city="Hanau", cc="DE", lat=50.13, lon=8.92, mw=None, lifecycle="Planned (verify)", q="Data4 Hanau Rechenzentrum"),
    dict(site_name="Yondr Bischofsheim campus", operator="Yondr", city="Bischofsheim", cc="DE", lat=49.96, lon=8.45, mw=None, lifecycle="Planned (verify)", q="Yondr Bischofsheim Rechenzentrum"),
    dict(site_name="Google Hanau data centre", operator="Google", city="Hanau", cc="DE", lat=50.14, lon=8.94, mw=None, lifecycle="Planned (verify)", q="Google Hanau Rechenzentrum"),
    # France
    dict(site_name="Data4 Paris-Saclay campus (Villebon-sur-Yvette)", operator="Data4", city="Villebon-sur-Yvette", cc="FR", lat=48.70, lon=2.21, mw=None, lifecycle="Operating / Expanding (verify)", q="Data4 Paris-Saclay data center Villebon"),
    dict(site_name="Equinix PA11 (Saint-Denis)", operator="Equinix", city="Saint-Denis", cc="FR", lat=48.93, lon=2.36, mw=None, lifecycle="Planned (verify)", q="Equinix PA11 Saint-Denis data center"),
    dict(site_name="Digital Realty PAR12 (Saint-Denis)", operator="Digital Realty", city="Saint-Denis", cc="FR", lat=48.94, lon=2.35, mw=None, lifecycle="Operating / Expanding (verify)", q="Digital Realty PAR12 Saint-Denis data center"),
    dict(site_name="Global Switch Paris East (Aubervilliers)", operator="Global Switch", city="Aubervilliers", cc="FR", lat=48.91, lon=2.39, mw=None, lifecycle="Operating / Expanding (verify)", q="Global Switch Paris East data center"),
    dict(site_name="Vantage PAR1 campus (Paris)", operator="Vantage Data Centers", city="Paris", cc="FR", lat=48.90, lon=2.35, mw=None, lifecycle="Planned (verify)", q="Vantage PAR1 Paris data centre"),
    dict(site_name="MGX / Mistral AI campus (Fouju)", operator="MGX; Mistral AI", city="Fouju", cc="FR", lat=48.66, lon=2.97, mw=None, lifecycle="Planned (verify)", q="Fouju Mistral MGX data centre"),
    dict(site_name="Thésée Datacenters Aubergenville campus", operator="Thésée Datacenters", city="Aubergenville", cc="FR", lat=48.95, lon=1.89, mw=None, lifecycle="Planned (verify)", q="Aubergenville Thésée datacenter"),
    dict(site_name="Scaleway DC5 (Paris area)", operator="Scaleway", city="Paris", cc="FR", lat=48.90, lon=2.27, mw=None, lifecycle="Operating / Expanding (verify)", q="Scaleway DC5 data center Paris"),
    # Spain
    dict(site_name="AWS El Burgo de Ebro campus (Aragon)", operator="Amazon Web Services", city="El Burgo de Ebro", cc="ES", lat=41.56, lon=-0.59, mw=None, lifecycle="Under Construction (verify)", q="Amazon El Burgo de Ebro centro de datos", alias=["El Burgo de Ebro", "Ebro"]),
    dict(site_name="AWS Huesca campus", operator="Amazon Web Services", city="Huesca", cc="ES", lat=42.13, lon=-0.41, mw=None, lifecycle="Planned (verify)", q="Amazon Huesca centro de datos", alias=["Huesca"]),
    dict(site_name="Microsoft Aragon campus (Zaragoza)", operator="Microsoft", city="Zaragoza", cc="ES", lat=41.65, lon=-0.88, mw=None, lifecycle="Planned (verify)", q="Microsoft Zaragoza centro de datos", alias=["Zaragoza"]),
    dict(site_name="Forestalia / Box2Bit Cariñena campus", operator="Forestalia; Box2Bit", city="Cariñena", cc="ES", lat=41.35, lon=-1.23, mw=None, lifecycle="Planned (verify)", q="Cariñena Box2Bit Forestalia centro de datos", alias=["Cariñena", "Carinena"]),
    dict(site_name="Azora Villamayor campus", operator="Azora", city="Villamayor de Gállego", cc="ES", lat=41.73, lon=-0.86, mw=None, lifecycle="Planned (verify)", q="Azora Villamayor centro de datos", alias=["Villamayor"]),
    dict(site_name="Merlin Properties / Edged Barcelona campus", operator="Merlin Properties; Edged", city="Barcelona", cc="ES", lat=41.36, lon=2.11, mw=None, lifecycle="Planned (verify)", q="Merlin Edged Barcelona centro de datos", alias=["Barcelona"]),
    dict(site_name="Merlin Properties / Edged Bilbao campus", operator="Merlin Properties; Edged", city="Bilbao", cc="ES", lat=43.26, lon=-2.93, mw=None, lifecycle="Planned (verify)", q="Merlin Edged Bilbao centro de datos", alias=["Bilbao"]),
    dict(site_name="AQ Compute Barcelona campus", operator="AQ Compute", city="Barcelona", cc="ES", lat=41.40, lon=2.15, mw=None, lifecycle="Planned (verify)", q="AQ Compute Barcelona centro de datos"),
    dict(site_name="Equinix MD6 (Madrid)", operator="Equinix", city="Madrid", cc="ES", lat=40.46, lon=-3.66, mw=None, lifecycle="Operating / Expanding (verify)", q="Equinix MD6 Madrid centro de datos"),
    # Netherlands
    dict(site_name="Google Winschoten data centre", operator="Google", city="Winschoten", cc="NL", lat=53.14, lon=7.03, mw=None, lifecycle="Planned (verify)", q="Winschoten Google datacenter"),
    dict(site_name="Iron Mountain AMS-2 (Amsterdam)", operator="Iron Mountain", city="Amsterdam", cc="NL", lat=52.32, lon=4.93, mw=None, lifecycle="Operating / Expanding (verify)", q="Iron Mountain AMS-2 Amsterdam datacenter"),
    dict(site_name="Digital Realty AMS17 (Haarlemmermeer)", operator="Digital Realty", city="Haarlemmermeer", cc="NL", lat=52.30, lon=4.78, mw=None, lifecycle="Operating / Expanding (verify)", q="Digital Realty AMS17 Haarlemmermeer datacenter"),
    dict(site_name="Equinix AM11 (Amsterdam)", operator="Equinix", city="Amsterdam", cc="NL", lat=52.34, lon=4.89, mw=None, lifecycle="Operating / Expanding (verify)", q="Equinix AM11 Amsterdam datacenter"),
    dict(site_name="CyrusOne AMS1 (Amsterdam)", operator="CyrusOne", city="Amsterdam", cc="NL", lat=52.37, lon=4.88, mw=None, lifecycle="Operating / Expanding (verify)", q="CyrusOne AMS1 Amsterdam datacenter"),
    dict(site_name="Yondr Amsterdam campus", operator="Yondr", city="Amsterdam", cc="NL", lat=52.36, lon=4.96, mw=None, lifecycle="Planned (verify)", q="Yondr Amsterdam datacenter"),
    # Finland
    dict(site_name="atNorth FIN02 (Kouvola)", operator="atNorth", city="Kouvola", cc="FI", lat=60.87, lon=26.70, mw=None, lifecycle="Operating / Expanding (verify)", q="atNorth Kouvola datakeskus"),
    dict(site_name="atNorth FIN04 (Kouvola)", operator="atNorth", city="Kouvola", cc="FI", lat=60.86, lon=26.69, mw=None, lifecycle="Operating / Expanding (verify)", q="atNorth Kouvola FIN04 datakeskus"),
    dict(site_name="atNorth FIN05 (Salo)", operator="atNorth", city="Salo", cc="FI", lat=60.38, lon=23.13, mw=None, lifecycle="Planned (verify)", q="atNorth Salo datakeskus"),
    dict(site_name="Hyperco Kouvola campus", operator="Hyperco", city="Kouvola", cc="FI", lat=60.88, lon=26.72, mw=None, lifecycle="Planned (verify)", q="Hyperco Kouvola datakeskus"),
    dict(site_name="Hyperco Lappeenranta campus", operator="Hyperco", city="Lappeenranta", cc="FI", lat=61.06, lon=28.19, mw=None, lifecycle="Planned (verify)", q="Hyperco Lappeenranta datakeskus"),
    dict(site_name="Polarnode Lappeenranta campus", operator="Polarnode", city="Lappeenranta", cc="FI", lat=61.05, lon=28.20, mw=None, lifecycle="Planned (verify)", q="Polarnode Lappeenranta datakeskus"),
    dict(site_name="Verne Mäntsälä campus", operator="Verne Global", city="Mäntsälä", cc="FI", lat=60.63, lon=25.33, mw=None, lifecycle="Planned (verify)", q="Verne Mäntsälä datakeskus"),
    dict(site_name="CSC LUMI data centre (Kajaani)", operator="CSC", city="Kajaani", cc="FI", lat=64.23, lon=27.73, mw=None, lifecycle="Operating / Expanding (verify)", q="CSC LUMI Kajaani datakeskus"),
    dict(site_name="Ficolo / Verne Pori campus", operator="Ficolo; Verne", city="Pori", cc="FI", lat=61.48, lon=21.80, mw=None, lifecycle="Planned (verify)", q="Ficolo Verne Pori datakeskus"),
    # Denmark
    dict(site_name="Meta Odense data centre", operator="Meta", city="Odense", cc="DK", lat=55.40, lon=10.39, mw=None, lifecycle="Operating / Expanding (verify)", q="Meta Odense datacenter"),
    dict(site_name="Apple Viborg data centre", operator="Apple", city="Viborg", cc="DK", lat=56.45, lon=9.40, mw=None, lifecycle="Operating / Expanding (verify)", q="Apple Viborg datacenter"),
    dict(site_name="Apple Foulum data centre (Viborg)", operator="Apple", city="Foulum", cc="DK", lat=56.48, lon=9.57, mw=None, lifecycle="Operating / Expanding (verify)", q="Apple Foulum datacenter"),
    dict(site_name="Google Fredericia data centre", operator="Google", city="Fredericia", cc="DK", lat=55.57, lon=9.75, mw=None, lifecycle="Operating / Expanding (verify)", q="Google Fredericia datacenter"),
    dict(site_name="Microsoft Roskilde campus", operator="Microsoft", city="Roskilde", cc="DK", lat=55.64, lon=12.09, mw=None, lifecycle="Operating / Expanding (verify)", q="Microsoft Roskilde datacenter"),
    dict(site_name="Microsoft Høje-Taastrup campus", operator="Microsoft", city="Høje-Taastrup", cc="DK", lat=55.65, lon=12.28, mw=None, lifecycle="Planned (verify)", q="Microsoft Høje-Taastrup datacenter"),
    dict(site_name="atNorth DEN01 (Ølgod)", operator="atNorth", city="Ølgod", cc="DK", lat=55.79, lon=8.61, mw=None, lifecycle="Operating / Expanding (verify)", q="atNorth Ølgod datacenter"),
    dict(site_name="atNorth DEN02 (Ølgod)", operator="atNorth", city="Ølgod", cc="DK", lat=55.79, lon=8.62, mw=None, lifecycle="Planned (verify)", q="atNorth Ølgod DEN02 datacenter"),
    dict(site_name="atNorth DEN03 (Haslev)", operator="atNorth", city="Haslev", cc="DK", lat=55.30, lon=12.02, mw=None, lifecycle="Planned (verify)", q="atNorth Haslev datacenter"),
    dict(site_name="Bulk Infrastructure Esbjerg campus", operator="Bulk Infrastructure", city="Esbjerg", cc="DK", lat=55.47, lon=8.45, mw=None, lifecycle="Planned (verify)", q="Bulk Esbjerg datacenter"),
]


def get(url, cache=None, timeout=20):
    if cache and cache.exists():
        return cache.read_text(encoding="utf-8")
    r = requests.get(url, headers=UA, timeout=timeout)
    r.raise_for_status()
    if cache:
        cache.write_text(r.text, encoding="utf-8")
    time.sleep(0.2)
    return r.text


def parse_mw(s):
    m = re.search(r"[\d,]+(?:\.\d+)?", s or "")
    return float(m.group().replace(",", "")) if m else None


def parse_country(cc, slug, name):
    soup = BeautifulSoup(get(f"https://mapofdatacenters.com/country/{slug}/", RAW / f"mapofdc_{cc}.html"), "html.parser")
    rows = []
    for tr in soup.select("tbody tr"):
        tds = tr.find_all("td")
        if len(tds) < 5:
            continue
        status = tds[3].get_text(" ", strip=True)
        if status not in KEEP_STATUS:
            continue
        mw = parse_mw(tds[4].get_text(strip=True))  # no MW floor: UK keeps <20 MW and undisclosed sites too
        a = tds[0].find("a")
        rows.append(dict(
            site_name=htmllib.unescape(tds[0].get_text(strip=True)),
            detail_path=a["href"] if a else None,
            city=htmllib.unescape(tds[1].get_text(strip=True).split(",")[0]),
            operator=htmllib.unescape(tds[2].get_text(strip=True)),
            status_raw=status, lifecycle=KEEP_STATUS[status], disclosed_mw=mw,
            country_code=cc, country_name=name,
        ))
    return rows


def fetch_geo(row):
    if not row["detail_path"]:
        return row
    slug = row["detail_path"].strip("/").split("/")[-1]
    txt = get("https://mapofdatacenters.com" + row["detail_path"], DETAIL / f"{slug}.html")
    m = re.search(r'"latitude": ([-\d.]+), "longitude": ([-\d.]+)', txt)
    if m:
        row["lat"], row["lon"] = float(m.group(1)), float(m.group(2))
    row["source_url"] = "https://mapofdatacenters.com" + row["detail_path"]
    return row


# Baxtel: unpaywalled listing rows only. Hub pages carry the site table (Name|Company|Size|Status|Type);
# MW comes from the #construction section table where disclosed. Country pages expose only paywalled
# aggregates (no site rows), so they are cached and parsed but yield nothing.
BAXTEL_HUBS = {  # slug: (cc, city used for coords and dedupe)
    "frankfurt": ("DE", "Frankfurt am Main"), "berlin": ("DE", "Berlin"), "munich": ("DE", "München"),
    "hamburg": ("DE", "Hamburg"), "dusseldorf": ("DE", "Düsseldorf"), "paris": ("FR", "Paris"),
    "marseille": ("FR", "Marseille"), "amsterdam": ("NL", "Amsterdam"), "dublin": ("IE", "Dublin"),
    "madrid": ("ES", "Madrid"), "barcelona": ("ES", "Barcelona"), "helsinki": ("FI", "Helsinki"),
    "copenhagen": ("DK", "Copenhagen"),
}
BAXTEL_COUNTRIES = {"france": "FR", "ireland": "IE", "netherlands": "NL", "spain": "ES", "finland": "FI", "denmark": "DK"}
NOM_CACHE = RAW / "nominatim_cache.json"
GENERIC_BX = {"data", "center", "centre", "datacenter", "datacentre", "the", "and", "group", "ltd", "gmbh", "inc", "campus"}


def norm(s):
    import unicodedata
    s = unicodedata.normalize("NFKD", s or "").encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]", "", s)


def first_op_token(op):
    import unicodedata
    s = unicodedata.normalize("NFKD", op or "").encode("ascii", "ignore").decode().lower()
    toks = [t for t in re.findall(r"[a-z0-9]{4,}", s) if t not in GENERIC_BX]
    return toks[0] if toks else None


def geocode(query, cc):
    cache = json.loads(NOM_CACHE.read_text()) if NOM_CACHE.exists() else {}
    key = f"{query}|{cc}"
    if key not in cache:
        r = requests.get("https://nominatim.openstreetmap.org/search",
                         params={"q": f"{query}, {COUNTRIES_NAME[cc]}", "format": "json", "limit": 1},
                         headers=UA, timeout=20)
        time.sleep(1.1)  # Nominatim usage policy: 1 req/s
        try:
            hit = r.json()
        except ValueError:  # throttled / HTML error page: do not cache
            print("  nominatim non-JSON (HTTP %s) for %r" % (r.status_code, query))
            return None
        cache[key] = [float(hit[0]["lat"]), float(hit[0]["lon"])] if hit else None
        NOM_CACHE.write_text(json.dumps(cache, ensure_ascii=False, indent=1))
    return cache[key]


def code_tokens(s):
    s = re.sub(r"[^a-z0-9 ]", " ", (s or "").lower())
    return {m.replace(" ", "") for m in re.findall(r"[a-z]{2,}\s*\d+", s)}


COUNTRIES_NAME = {cc: name for cc, (_, name) in COUNTRIES.items()}


def jitter(name, lat, lon, span=0.03):
    import hashlib, math
    h = hashlib.md5(name.encode("utf-8")).hexdigest()
    a = int(h[:8], 16) / 0xFFFFFFFF - 0.5
    b = int(h[8:16], 16) / 0xFFFFFFFF - 0.5
    return lat + a * span, lon + b * span / math.cos(math.radians(lat))


def parse_baxtel(slug, cc):
    soup = BeautifulSoup(get(f"https://baxtel.com/data-center/{slug}", RAW / f"baxtel_{slug}.html"), "html.parser")
    mw_by_name = {}
    sec = soup.find(id="construction")
    for tr in (sec.select("tr") if sec else []):
        tds = [td.get_text(" ", strip=True) for td in tr.find_all("td")]
        if len(tds) >= 3 and tds[0] and "Subscribe" not in tds[0] and parse_mw(tds[2]):
            mw_by_name[norm(tds[0])] = parse_mw(tds[2])
    rows = []
    for t in soup.find_all("table"):
        trs = t.select("tr")
        heads = [th.get_text(strip=True) for th in trs[0].find_all(["th", "td"])] if trs else []
        if "Status" not in heads or "Name" not in heads:
            continue
        ix = {h: i for i, h in enumerate(heads)}
        for tr in trs[1:]:
            tds = tr.find_all("td")
            if len(tds) < len(heads):
                continue
            name = tds[ix["Name"]].get_text(" ", strip=True)
            status = tds[ix["Status"]].get_text(" ", strip=True)
            if not name or "Interested in this" in name or "Subscribe" in name:
                continue
            if "Construction" in status:
                life = "Under Construction"
            elif "Planned" in status:
                life = "Early / Pre-app"
            else:
                continue  # Operational-only, land bank, in doubt
            nn = norm(name)
            mw = next((v for k, v in mw_by_name.items() if k == nn or (len(k) >= 6 and (k in nn or nn in k))), None)
            city = BAXTEL_HUBS.get(slug, (None, None))[1]
            if city is None:  # country pages: no coords source, rows skipped
                continue
            # place = text after "Operator: " if present (e.g. "EdgeConneX: Heusenstamm"), else hub city fallback
            hub = geocode(city, cc)
            if not hub:
                continue
            place = name.split(":", 1)[1].strip() if ":" in name else ""
            ll = geocode(f"{place}, {city}", cc) if place else None
            precision = "town"
            if not ll or haversine_km(ll, hub) > 60:  # fuzzy Nominatim hit far from hub => fall back
                ll = jitter(name, *hub)
                precision = "metro"
            rows.append(dict(site_name=name, operator=tds[ix["Company"]].get_text(" ", strip=True) if "Company" in ix else "",
                             city=city, country_code=cc, country_name=COUNTRIES_NAME[cc], lat=ll[0], lon=ll[1],
                             disclosed_mw=mw, lifecycle=life, status_raw=status, detail_path=None,
                             source="baxtel", source_url=f"https://baxtel.com/data-center/{slug}",
                             geo_precision=precision))
    return rows


def is_dup(r, ref):
    if r["country_code"] != ref["country_code"]:
        return False
    # distance only where r is really geocoded (metro-jitter points are not locations)
    if r.get("coord_precision") != "metro" and ref.get("lat") is not None and r.get("lat") is not None \
            and haversine_km((r["lat"], r["lon"]), (ref["lat"], ref["lon"])) < 2:
        return True
    if norm(r["site_name"]) == norm(ref["site_name"]):
        return True
    # same operator + same site code (e.g. FRA6, AM11) => same campus; operator names like "Data4" are not codes
    tok = first_op_token(r["operator"])
    ops = {t for t in (first_op_token(r["operator"]), first_op_token(ref.get("operator", ""))) if t}
    shared = {c for c in code_tokens(r["site_name"]) & code_tokens(ref["site_name"]) if not any(c.startswith(o) for o in ops)}
    return bool(shared and tok and tok in norm(ref["site_name"] + ref.get("operator", "")))


def haversine_km(a, b):
    import math
    R = 6371.0
    p1, p2 = math.radians(a[0]), math.radians(b[0])
    dp, dl = p2 - p1, math.radians(b[1] - a[1])
    h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * R * math.asin(math.sqrt(h))


def main():
    # 1. UK, passed through untouched
    uk = json.loads(UK_JSON.read_text(encoding="utf-8"))["sites"]
    uk_sites = [dict(s, country_code="GB", country_name="United Kingdom", source="uk_dashboard") for s in uk]
    print("UK sites:", len(uk_sites))

    # 2. Curated registry
    curated = []
    for i, c in enumerate(c for c in CURATED if c["cc"] in COUNTRIES):
        curated.append(dict(
            site_id=f"eu_cur_{i:03d}", site_name=c["site_name"], operator=c["operator"], city=c["city"],
            country_code=c["cc"], country_name=COUNTRIES[c["cc"]][1], lat=c["lat"], lon=c["lon"],
            disclosed_mw=c["mw"], lifecycle=c["lifecycle"], coord_precision="town",
            source="curated", source_url=None, search_q=c["q"],
            match_terms=[c["city"]] + c.get("alias", []),
        ))
    (RAW / "eu_curated_schemes.json").write_text(json.dumps(curated, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Curated:", len(curated))

    # 3. MapOfDataCenters: country pages -> major planned/UC rows -> detail JSON-LD geo
    rows = []
    for cc, (slug, name) in COUNTRIES.items():
        try:
            rows += parse_country(cc, slug, name)
        except Exception as e:
            print("FAILED country", cc, e)
    print("MapOfDC rows (planned/UC, no MW floor):", len(rows))
    with ThreadPoolExecutor(max_workers=6) as ex:
        rows = list(ex.map(fetch_geo, rows))

    # 4. Dedupe scraped vs curated (<2 km)
    cur_xy = [(c["lat"], c["lon"]) for c in curated]
    scraped, dropped, nogeo = [], 0, 0
    for i, r in enumerate(rows):
        if "lat" not in r:
            nogeo += 1
        elif any(haversine_km((r["lat"], r["lon"]), xy) < 2 for xy in cur_xy):
            dropped += 1
            continue
        r.update(site_id=f"eu_map_{i:04d}", source="mapofdatacenters", coord_precision="page" if "lat" in r else None,
                 match_terms=[r["city"]], search_q=f'{r["operator"]} {r["city"]}')
        r.setdefault("lat", None); r.setdefault("lon", None)
        scraped.append(r)
    print(f"Scraped kept: {len(scraped)} | dropped as curated dupes: {dropped} | no geo: {nogeo}")

    # 5. Baxtel public listings, deduped against curated + MapOfDC (<2 km or name/operator+city match)
    bax = []
    for slug, (cc, _) in BAXTEL_HUBS.items():
        try:
            bax += parse_baxtel(slug, cc)
        except Exception as e:
            print("FAILED baxtel", slug, e)
    for slug, cc in BAXTEL_COUNTRIES.items():
        try:
            bax += parse_baxtel(slug, cc)
        except Exception as e:
            print("FAILED baxtel country", slug, e)
    kept_bax, bdup = [], 0
    for r in bax:
        if any(is_dup(r, x) for x in curated + scraped + kept_bax):
            bdup += 1
            continue
        r.update(site_id=f"eu_bax_{len(kept_bax):04d}", coord_precision=r.pop("geo_precision"),
                 match_terms=[r["city"]], search_q=f'{r["operator"]} {r["city"]}')
        kept_bax.append(r)
    print(f"Baxtel rows: {len(bax)} | dropped as dupes: {bdup} | kept: {len(kept_bax)}")
    scraped += kept_bax

    eu = curated + scraped
    for s in eu:
        s.setdefault("contested", False); s.setdefault("issues", []); s.setdefault("sources", [])
        s.setdefault("opposition_quotes", []); s.setdefault("has_waste_heat", False)
        s.setdefault("has_s106_community", False)
        s["where"] = f'{s["city"]}, {s["country_name"]}'
    out = {"generated": date.today().isoformat(), "n_uk": len(uk_sites), "n_eu": len(eu),
           "sites": uk_sites + eu}
    (TIDY / "eu_pipeline_raw.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print("Wrote eu_pipeline_raw.json | total sites:", len(out["sites"]))


if __name__ == "__main__":
    main()
