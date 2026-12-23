const PAL = { blue: '#4C6A9C', coral: '#E56E5A', teal: '#0F766E', amber: '#E09F3E', plum: '#7B6D8D', grey: '#9CA3AF' };
const LIVE = 'Live / Operational (>= 5 MW)';
// the 8 core markets; everything else in the bundle is dropped on load
const CORE = ['GB', 'DE', 'FR', 'IE', 'NL', 'ES', 'FI', 'DK'];
const LANG = { NL: 'Dutch', DE: 'German', FR: 'French', ES: 'Spanish', FI: 'Finnish', DK: 'Danish', IE: 'English', GB: 'English' };
const ISSUE_LABEL = {
  green_belt_countryside: 'Land use / countryside / farmland', visual_heritage: 'Visual impact / heritage',
  governance_process: 'Governance / consultation process',
};
// USD PPP per MW, from datacentre_fiscal_comparison.xlsx (sheet 1_Comparative_Summary). Only these four have a benchmark.
const BENCH_MUNI = { GB: 'Slough', DE: 'Hanau', IE: 'South Dublin', DK: 'Odense' };  // benchmark municipalities
// Fiscal figures per country, read from the bundle; est = statutory estimate (FR, NL, ES, FI), not a benchmark council
function fiscalOf(code) {
  const c = COUNTRY[code];
  if (!c || c.gross_per_mw_usd_ppp == null) return null;
  const est = c.benchmark_type === 'statutory_estimate';
  return { bench: c.basis, muni: est ? null : BENCH_MUNI[code], gross: c.gross_per_mw_usd_ppp, net: c.local_per_mw_usd_ppp,
    ret: c.local_retention_pct, est, formula: c.formula_note, variance: c.council_variance_note,
    low: c.local_low_usd_ppp, high: c.local_high_usd_ppp, driver: c.council_driver,
    inKind: c.in_kind_per_mw_usd_ppp, inKindLabel: c.in_kind_label, inKindNote: c.in_kind_note };
}
const GRID_MORATORIUM = {
  IE: 'Dublin new grid connections constrained (verify before publishing)',
  NL: 'Amsterdam-area grid connections constrained (verify before publishing)',
};
const LIFE_COLOR = {
  'Early / Pre-app': PAL.amber, 'In Planning / Appeal': PAL.blue, 'Approved (not built)': PAL.plum,
  'Under Construction': PAL.coral, 'Refused / Withdrawn': PAL.grey,
};
// stacked-bar buckets: [lifecycle value, short label, colour]
const LIFE_BUCKETS = [
  ['Early / Pre-app', 'Early', PAL.amber], ['In Planning / Appeal', 'Planning', PAL.blue],
  ['Approved (not built)', 'Approved', PAL.plum], ['Under Construction', 'Building', PAL.coral],
  ['Refused / Withdrawn', 'Refused', PAL.grey],
];
const OPP_OPTS = [['all', 'All projects (contested & uncontested)'], ['Contested', 'Contested only'],
  ['No recorded opposition', 'No recorded opposition']];
const LIFE_OPTS = [['all', 'All Pipeline'], ['Early / Pre-app', 'Early / Pre-app'], ['In Planning / Appeal', 'In Planning / Appeal'],
  ['Approved (not built)', 'Approved (not built)'], ['Under Construction', 'Under Construction'], [LIVE, LIVE],
  ['Refused / Withdrawn', 'Refused / Withdrawn']];
const SCALE_OPTS = [['all', 'All'], ['Hyperscale (≥100 MW)', 'Hyperscale (≥100 MW)'], ['Large (20–99 MW)', 'Large (20–99 MW)'],
  ['Mid (5–19 MW)', 'Mid (5–19 MW)'], ['Sub-5 MW', 'Sub-5 MW'], ['Undisclosed', 'Undisclosed']];
const SHORT = {
  green_belt_countryside: 'Land use', ecology_wildlife: 'Ecology', flood_risk: 'Flood',
  water_scarcity: 'Water', grid_energy_bills: 'Grid', air_fossil_pollution: 'Air / diesel',
  noise: 'Noise', housing_displacement: 'Housing', low_local_benefit: 'Local benefit',
};
const STYLES = {
  light: 'https://basemaps.cartocdn.com/gl/positron-gl-style/style.json',
  dark: 'https://basemaps.cartocdn.com/gl/dark-matter-gl-style/style.json',
};
let THEME = 'light';
function readTheme() { try { return localStorage.getItem('dc-theme') === 'dark' ? 'dark' : 'light'; } catch (e) { return 'light'; } }
function paintTheme() {
  const root = typeof document !== 'undefined' && document.documentElement;
  if (root && THEME === 'dark') root.setAttribute('data-theme', 'dark');
  else if (root) root.removeAttribute('data-theme');
  $('theme-toggle').textContent = THEME === 'dark' ? '☀' : '☾';
}
let onStyleLoad = null, sideScroll = 0;
function setTheme(t) {
  THEME = t;
  paintTheme();
  try { localStorage.setItem('dc-theme', t); } catch (e) {}
  if (map) {
    if (onStyleLoad) map.off('style.load', onStyleLoad); // rapid toggles: keep only the latest handler
    onStyleLoad = () => { onStyleLoad = null; addMapLayers(); refresh(); };
    map.on('style.load', onStyleLoad);
    map.setStyle(STYLES[t], { diff: false });
  }
}
const EU_CENTER = [8.5, 51.2], EU_ZOOM = 4.0;
const EU_BOUNDS = [[-10.5, 36.2], [29.0, 65.5]]; // Spain/Ireland west to Finland east
const DEFAULT = { opp: 'all', life: 'all', scale: 'all', issue: 'all', country: 'all', codes: null, clusters: false };
const NEAR_LABEL = 'within 15 km';
const REGULATOR = { England: 'EA (MCPD/IED)', Scotland: 'SEPA', Wales: 'NRW', 'Northern Ireland': 'NIEA' };
const NDR_NOTE = {
  England: 'RV × 0.508 (≥£500k) or × 0.499, 2026-27 England multipliers',
  Wales: 'RV × 0.515 (>£100k) or × 0.502, 2026-27 Welsh multipliers',
  Scotland: 'Scottish poundage; national NDR pool (not in the VOA England & Wales list)',
  'Northern Ireland': 'Northern Ireland rates regime (not in the VOA England & Wales list)',
};
const BACKUP_NOTE = 'Not disclosed in PeeringDB/VOA. Permit regulator by country: see the country card.';
const NOISE_NOTE = 'Controlled via local planning conditions (24/7 cooling & generator testing)';
// story presets: cfg = filter values the preset sets (rest stays default); view overrides the fit
const PRESETS = [
  { id: 'all', label: 'All 8 markets', cfg: {} },
  { id: 'exUK', label: 'Europe ex-UK (7 markets)', cfg: { country: 'exUK' } },
  { id: 'grid', label: 'Grid-Constrained Hubs (IE, NL)', cfg: { codes: ['IE', 'NL'] }, view: { bounds: [[-6.6, 51.4], [5.2, 53.6]] } },
  { id: 'spain', label: 'Water-Stressed Spain', cfg: { country: 'ES' }, view: { center: [-2.6, 40.5], zoom: 5.6 } },
  { id: 'nordic', label: 'Nordic (FI, DK)', cfg: { codes: ['FI', 'DK'] } },
];
const PRESET_KEYS = ['opp', 'life', 'scale', 'issue', 'country', 'codes'];

const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const pct = x => (x == null ? '–' : `${Math.round(x * 100)}%`);
const fmtN = v => (v == null || isNaN(v) ? 'n/a' : Math.round(v).toLocaleString('en-GB'));
const fmtMW = v => (v == null ? 'n/a' : `${fmtN(v)} MW`);
const fmtGBPm = v => (v == null ? 'n/a' : `£${(v / 1e6).toFixed(1)}m`);
const flagOf = code => (code && code.length === 2 ? [...code.toUpperCase()].map(c => String.fromCodePoint(127397 + c.charCodeAt(0))).join('') : '');
const mwOf = s => s.disclosed_mw ?? s.implied_mw ?? s.estimated_mw;
const scaleOf = s => s.scale_tier || tierOf(mwOf(s));
const isImplied = s => s.disclosed_mw == null && mwOf(s) != null;
const isContested = s => s.opposition_status === 'Contested';
const dateVal = d => { const t = Date.parse(d); return isNaN(t) ? 0 : t; };
const safeUrl = u => (/^https?:\/\//.test(u || '') ? esc(u) : '#');
const radius = mw => (mw == null ? 2.5 : Math.max(2.5, Math.min(14, 0.45 * Math.sqrt(mw))));
const tierOf = mw => (mw == null ? 'Undisclosed' : mw >= 100 ? 'Hyperscale (≥100 MW)' : mw >= 20 ? 'Large (20–99 MW)' : mw >= 5 ? 'Mid (5–19 MW)' : 'Sub-5 MW');
const sourceLabel = q => {
  const p = String(q || '').split(':')[0];
  return { Strong: 'Official documents', Medium: 'Official status; size from developer/press', Weak: 'Developer/press claims only' }[p] || 'Source quality unknown';
};
const hasValue = v => !!v && !/^(N\/A|Not)/.test(v);
// local-tax tier label used across cards: 'High local' / 'Moderate' / 'Low / national'
const taxTier = c => {
  const t = (c && c.local_retention_tier || '').toLowerCase();
  return t.includes('high') ? 'High local' : t.includes('moder') ? 'Moderate' : t ? 'Low / national' : 'Not verified';
};

let DATA, sites, siteById, opsById, campsBySite, tlBySite, ISSUES, COUNTRY, map;
const state = { ...DEFAULT };
const isLive = () => state.life === LIVE;
const isL2 = () => state.country !== 'all' && state.country !== 'exUK';
const activeCore = () => (state.country === 'exUK' ? CORE.filter(c => c !== 'GB') : CORE);
const inCodes = code => !state.codes || state.codes.includes(code);
const inCountry = code => inCodes(code) && (state.country === 'all' || (state.country === 'exUK' ? code !== 'GB' : code === state.country));
const isGB = s => s.country === 'GB';

// pipeline set: lifecycle filter is ignored in Live mode, so the pipeline shows as ghost context
// noIssue: issue-frequency bars ignore the issue filter so the distribution stays comparable
function pipeSet(noIssue = false) {
  return sites.filter(s =>
    (state.opp === 'all' || s.opposition_status === state.opp) &&
    (isLive() || state.life === 'all' || s.lifecycle === state.life) &&
    (state.scale === 'all' || scaleOf(s) === state.scale) &&
    (noIssue || state.issue === 'all' || s.issues.includes(state.issue)) &&
    (state.outcome === undefined || state.outcome === 'all' || s.outcome_group === state.outcome) &&
    inCountry(s.country));
}

function opsSet() {
  return DATA.operational_sites.filter(o => o.mw_threshold_pass && inCountry(o.country) &&
    (state.scale === 'all' || tierOf(o.mw) === state.scale));
}

function renderPresets() {
  const cfgOf = p => ({ ...DEFAULT, ...p.cfg });
  const cur = PRESETS.find(p => PRESET_KEYS.every(k => JSON.stringify(state[k]) === JSON.stringify(cfgOf(p)[k])));
  $('presets').innerHTML = PRESETS.map(p => `<button type="button" class="preset${cur === p ? ' active' : ''}" data-preset="${p.id}">${esc(p.label)}</button>`).join('');
}

// active non-default filters as removable chips; badge count on the Filters button
function activeChips() {
  const out = [];
  if (state.country !== 'all') out.push(['country', `Market: ${state.country === 'exUK' ? 'Europe ex-UK' : COUNTRY[state.country].name}`]);
  if (state.codes) out.push(['codes', `Scope: ${state.codes.map(c => COUNTRY[c].name).join(' + ')}`]);
  if (state.opp !== 'all') out.push(['opp', `Opposition: ${state.opp}`]);
  if (state.life !== 'all') out.push(['life', `Lifecycle: ${isLive() ? 'Live' : state.life}`]);
  if (state.scale !== 'all') out.push(['scale', `Scale: ${state.scale}`]);
  if (state.issue !== 'all') out.push(['issue', `Issue: ${(ISSUES.find(t => t.id === state.issue) || {}).label || state.issue}`]);
  if (state.clusters) out.push(['clusters', 'Clusters']);
  return out;
}
function renderChips() {
  const chips = activeChips();
  $('filters-count').textContent = chips.length;
  $('filters-count').hidden = !chips.length;
  $('chips-bar').hidden = !chips.length;
  $('chips-bar').innerHTML = chips.map(([k, l]) => `<span class="achip">${esc(l)}<button type="button" data-clear="${esc(k)}" aria-label="Remove ${esc(l)}">×</button></span>`).join('');
}
const setOn = (el, on) => { if (on) el.classList.add('on'); else el.classList.remove('on'); };
// viewport padding: asymmetric on desktop with the market card open, symmetric otherwise
function viewPad() {
  const open = !$('layout').classList.contains('side-collapsed') && window.innerWidth > 900;
  return open ? { top: 82, right: 60, bottom: 64, left: 360 } : 40;
}
function setSide(open) {
  if (open) $('layout').classList.remove('side-collapsed'); else $('layout').classList.add('side-collapsed');
}
function togglePop(on) {
  $('filters-pop').hidden = !on;
  setOn($('filters-toggle'), on);
}
function openCompare() { renderCompare(); $('compare-modal').hidden = false; }
function closeCompare() { $('compare-modal').hidden = true; }

function syncSelects() {
  $('f-opp').value = state.opp;
  $('f-life').value = state.life;
  $('f-scale').value = state.scale;
  $('f-issue').value = state.issue;
  $('f-country').value = state.country;
  $('f-clusters').checked = state.clusters;
}

function issueStats(stated) {
  const n = stated.length;
  return ISSUES.map(t => {
    const k = stated.filter(s => s.issues.includes(t.id)).length;
    return { id: t.id, label: t.label, k, pct: n ? k / n : 0 };
  });
}

// three headline KPIs; the Sites tile is a click-through to all lifecycle stages
function renderKpis(pipe) {
  const contested = pipe.filter(isContested);
  const disc = pipe.reduce((a, s) => a + (s.disclosed_mw || 0), 0);
  const estExtra = pipe.filter(s => s.disclosed_mw == null).reduce((a, s) => a + (mwOf(s) || 0), 0);
  const tile = (lbl, val, sub, life) => `<div class="kpi${life != null ? ' kpi-link' : ''}"${life != null ? ` data-life="${esc(life)}"` : ''}><div class="k-lbl">${lbl}</div><div class="k-val">${val}</div><div class="k-sub">${sub}</div></div>`;
  $('kpis').innerHTML = [
    tile('Sites', fmtN(pipe.length), `of ${fmtN(sites.length)}`, 'all'),
    tile('Disclosed', `${(disc / 1000).toFixed(1)} GW`, `+~${(estExtra / 1000).toFixed(1)} GW est.`),
    tile('Contested', pipe.length ? pct(contested.length / pipe.length) : '–', `N=${fmtN(contested.length)}`),
  ].join('');
}

// one row per market: shared by the Level 1 list and the Compare modal
function marketRows() {
  const cov = code => ((DATA.country_summary || []).find(x => x.country_code === code) || {}).news_coverage_pct;
  return activeCore().map(code => {
    const ss = sites.filter(s => s.country === code);
    const mw = ss.reduce((a, s) => a + (s.disclosed_mw || 0), 0);
    const f = fiscalOf(code);
    return {
      code, name: COUNTRY[code].name, n: ss.length, gw: mw / 1000,
      cpct: ss.length ? ss.filter(isContested).length / ss.length : 0,
      cov: cov(code) ?? null, loc: f ? f.net : null, inKind: f ? f.inKind || 0 : 0, clean: COUNTRY[code].clean_elec_pct ?? null,
    };
  });
}

// ---- Fiscal card: branches on the country filter ----
function renderFiscal() {
  const el = $('fiscal');
  if (isL2()) return renderFiscalCountry(el, COUNTRY[state.country]);
  return renderBenefitCard(el);
}

// Level 1 economic card: local retained vs national tax/benefit per MW, USD PPP (OWID-style stacked bars)
function renderBenefitCard(el) {
  const rows = activeCore().map(code => ({ code, name: COUNTRY[code].name, f: fiscalOf(code) }))
    .sort((a, b) => (b.f ? b.f.net : -1) - (a.f ? a.f.net : -1));
  const max = Math.max(...rows.filter(r => r.f).map(r => r.f.gross));
  const body = rows.map(({ code, name, f }) => {
    if (!f) return `<div class="ben-row"><span class="ben-lbl">${flagOf(code)} ${esc(name)}</span><span class="ben-none">no per-MW figure</span></div>`;
    const locW = (f.net / max * 100).toFixed(1), natW = ((f.gross - f.net) / max * 100).toFixed(1);
    const inKindTag = f.inKind > 0 ? `<small class="muted"> + ~${fmtN(f.inKind)} in-kind heat</small>` : '';
    return `<div class="ben-row"><span class="ben-lbl">${flagOf(code)} ${esc(name)}</span>
      <div class="ben-track"><span class="wf-loc" style="left:0;width:${locW}%"></span><span class="wf-nat" style="left:${locW}%;width:${natW}%"></span></div>
      <span class="ben-val">${fmtN(f.net)}<small>local · national ${fmtN(f.gross - f.net)}${inKindTag}</small></span></div>`;
  }).join('');
  el.innerHTML = `<h2>Est. local tax per MW (typical council)</h2>
    <div class="fiscal-legend"><span><i style="background:${PAL.blue}"></i>Local retained / MW</span><span><i style="background:#c9cfd8"></i>National tax / MW</span></div>
    ${body}
    <p class="note">Unified statutory tax model in annual USD PPP/MW (adjusted for local purchasing power). Click any country to see its low-to-high council rate band and methodology.</p>`;
}

// Leaderboard (Level 1): markets ranked by pipeline GW; row click opens the country dossier
// Level 1 market list: code, name, GW bar, disclosed GW, contested share; footer opens Compare
function renderLeader() {
  const rows = marketRows().sort((a, b) => b.gw - a.gw);
  const maxGW = Math.max(...rows.map(r => r.gw), 0.1);
  const title = state.country === 'exUK' ? '7 EU markets' : '8 markets';
  $('leader').innerHTML = `<div class="mk-head"><h2>${title}</h2><span class="mk-hint">Disclosed GW · contested</span></div>
    <ul class="mk-list">${rows.map(r => `<li class="mk-row" data-code="${esc(r.code)}" title="Open ${esc(r.name)} dossier">
      <span class="mk-code">${esc(r.code)}</span>
      <span class="mk-name">${esc(r.name)}</span>
      <span class="mk-bar"><span style="width:${(r.gw / maxGW * 100).toFixed(0)}%"></span></span>
      <span class="mk-gw">${r.gw.toFixed(1)} GW</span>
      <span class="mk-cont">${pct(r.cpct)}${r.cov != null && r.cov < 25 ? '<span class="thin">†</span>' : ''}</span>
    </li>`).join('')}</ul>`;
}

// Compare modal: full market table, sortable; headers stay on one line (nowrap)
let cmpSort = { key: 'gw', dir: -1 };
function renderCompare() {
  const val = r => r[cmpSort.key] ?? -Infinity;
  const rows = marketRows().sort((a, b) => (typeof val(a) === 'string' ? val(a).localeCompare(val(b)) : val(a) - val(b)) * cmpSort.dir);
  const cols = [['name', 'Market'], ['n', 'Sites'], ['gw', 'Disclosed GW'], ['cpct', 'Contested'], ['cov', 'News coverage'],
    ['loc', 'Council tax/MW'], ['inKind', 'In-kind heat/MW'], ['clean', 'Clean grid']];
  const head = cols.map(([k, l]) => `<th data-sort="${k}"${cmpSort.key === k ? ' class="sorted"' : ''}>${l}${cmpSort.key === k ? (cmpSort.dir > 0 ? ' ↑' : ' ↓') : ''}</th>`).join('');
  $('compare-body').innerHTML = `<table class="cmp"><thead><tr>${head}</tr></thead><tbody>${rows.map(r => `<tr data-code="${esc(r.code)}">
    <td class="mkt">${flagOf(r.code)} ${esc(r.name)}</td><td>${fmtN(r.n)}</td><td>${r.gw.toFixed(1)}</td><td>${pct(r.cpct)}</td>
    <td>${r.cov != null ? `${Math.round(r.cov)}%` : 'n/a'}${r.cov != null && r.cov < 25 ? '<span class="thin">†</span>' : ''}</td>
    <td>${r.loc != null ? fmtN(r.loc) : 'n/a'}</td><td>${r.inKind > 0 ? `~${fmtN(r.inKind)}` : '–'}</td>
    <td>${r.clean != null ? `${Math.round(r.clean)}%` : 'n/a'}</td></tr>`).join('')}</tbody></table>`;
}

function selectCountry(code) {
  state.country = code;
  state.codes = null;
  $('f-country').value = code;
  refresh();
  flyToScope();
}

// Level 2 waterfall: gross per MW -> national share removed -> local retained per MW
function waterfallHtml(f) {
  const locPct = f.net / f.gross * 100;
  const row = (lbl, left, w, cls, val) => `<div class="ben-row"><span class="ben-lbl">${lbl}</span>
    <div class="ben-track"><span class="${cls}" style="left:${left.toFixed(1)}%;width:${w.toFixed(1)}%"></span></div>
    <span class="ben-val">${val}</span></div>`;
  return `<div class="waterfall">
    ${row('Gross / MW', 0, 100, 'wf-gross', fmtN(f.gross))}
    ${row('National share', locPct, 100 - locPct, 'wf-nat', `−${fmtN(f.gross - f.net)}`)}
    ${row('Local retained', 0, locPct, 'wf-loc', fmtN(f.net))}
    <p class="note">USD PPP per MW · local retention ${Math.round(f.ret * 100)}%</p>
  </div>`;
}

// Ember grid carbon + WRI water stress: shared by every Level 2 dossier
function dossierKpis(c) {
  const pipeGW = (sites.filter(s => s.country === c.code).reduce((a, s) => a + (s.disclosed_mw || 0), 0) / 1000).toFixed(2);
  return `<div class="kpi-row">
    <div class="kpi"><div class="k-lbl">Announced Pipeline GW</div><div class="k-val">${pipeGW} GW</div>
      <div class="k-sub">announced schemes, not operational capacity</div></div>
    <div class="kpi"><div class="k-lbl">National electricity mix</div><div class="k-val">${Math.round(c.clean_elec_pct || 0)}% low-carbon</div>
      <div class="k-sub">${Math.round(c.grid_carbon_g_kwh || 0)} g CO₂/kWh · Data centres ~${c.dc_elec_share_pct ?? 'n/a'}% of national power (Ember ${DATA.ember_year || 2025})</div></div>
    <div class="kpi"><div class="k-lbl">Water stress (WRI Aqueduct)</div><div class="k-val">${esc(c.water_stress_baseline || 'n/a')}</div>
      <div class="k-sub">baseline, host-country level</div></div>
  </div>`;
}

// Level 2 dossier, same layout for all 8 markets: fiscal waterfall, plain-English estimate, grid + water, tax rule.
// GB additionally gets a collapsed block of UK-only official records (VOA 5-year chart, petitions).
function renderFiscalCountry(el, c) {
  const f = fiscalOf(c.code);
  const badge = GRID_MORATORIUM[c.code] ? `<div class="badges"><span class="badge moratorium" title="${esc(GRID_MORATORIUM[c.code])}">Grid moratorium</span></div>` : '';
  const explainer = c.explainer_text ? `<p class="explainer">${esc(c.explainer_text)}</p>` : '';
  const basis = `<p class="basis-line">Basis: ${esc(c.basis || 'not stated')}${f && f.est && f.formula ? ` · Formula: ${esc(f.formula)}` : ''}${c.council_variance_note ? ` · ${esc(c.council_variance_note)}` : ''}</p>`;
  const typical = f ? `<div class="typical"><div class="lbl">Typical council local tax</div>
    <div class="val">${fmtN(f.net)} USD PPP/MW/yr</div></div>` : '';
  const range = f && f.low != null && f.high != null ? `<div class="card-line council-range"><span class="lbl">Council range</span>
    ${fmtN(f.low)} – ${fmtN(f.high)} USD PPP/MW/yr · Driven by: ${esc(f.driver || 'not stated')}</div>` : '';
  const inKind = f && f.inKind > 0 ? `<div class="inkind-row"><div class="lbl">In-kind local benefit (${esc(f.inKindLabel || 'in-kind')})</div>
    <div class="val">~${fmtN(f.inKind)} USD PPP/MW/yr</div><div class="sm">${esc(f.inKindNote || '')}</div></div>` : '';
  const uk = c.code === 'GB' ? `<details class="uk-extra"><summary>Additional UK official records (VOA 5-year rates &amp; Parliament petitions)</summary>
    ${voaChartHtml()}
    ${petitionsHtml()}</details>` : '';
  el.innerHTML = `<h2>Fiscal benefit: ${esc(c.name)}</h2>
    ${badge}
    ${typical}
    ${range}
    ${inKind}
    ${f ? waterfallHtml(f) : '<p class="note">No per-MW figure for this market; tax rule below.</p>'}
    ${basis}
    ${dossierKpis(c)}
    ${explainer}
    <div class="card-line"><span class="lbl">Local tax capture: ${esc(taxTier(c))}</span>${esc(c.local_tax_instrument || 'not verified')}</div>
    <div class="card-line"><span class="lbl">Waste-heat reuse rule (EU Energy Efficiency Directive)</span>${esc(c.waste_heat_rule || 'not verified')}</div>
    <div class="card-line"><span class="lbl">Environmental regulator</span>${esc(c.env_regulator || 'not verified')}</div>
    <div class="card-line"><span class="lbl">DC share of national electricity</span>${c.dc_elec_share_pct != null ? `${c.dc_elec_share_pct.toFixed(1)}% (${esc(c.dc_elec_share_source)})` : 'not sourced'}</div>
    ${uk}`;
}

// UK VOA 5-year stacked bar: local baseline (pre-reset) vs national / central share
// UK-only VOA 5-year stacked bars (local baseline vs national share), used inside the GB details block
function voaChartHtml() {
  const ra = (DATA.council_rates_summary && DATA.council_rates_summary.rates_annual) || [];
  const r26 = ra.find(r => r.year === 2026) || {};
  const SLATE = '#94a3b8';
  const maxT = Math.max(...ra.map(r => r.gross_rates_gbp), 1), base = 100, top = 22, bw = 46, gap = 18, x0 = 8;
  const bars = ra.map((r, i) => {
    const x = x0 + i * (bw + gap), cx = x + bw / 2;
    const hL = (r.local_baseline_gbp / maxT) * (base - top), hN = (r.national_share_gbp / maxT) * (base - top);
    const yL = base - hL, yN = yL - hN;
    return `<rect x="${x}" y="${yL}" width="${bw}" height="${hL}" fill="${PAL.blue}"/>
      <rect x="${x}" y="${yN}" width="${bw}" height="${hN}" fill="${SLATE}"/>
      <text x="${cx}" y="${yN - 5}" text-anchor="middle" class="svg-val">${fmtGBPm(r.gross_rates_gbp)}</text>
      <text x="${cx}" y="${base + 14}" text-anchor="middle" class="svg-lbl">${r.fy.slice(2)}</text>`;
  }).join('');
  return `<h3>VOA business rates, 5 years</h3>
    <div class="kpi-row">
      <div class="kpi"><div class="k-lbl">National / central share (2026/27)</div><div class="k-val">${fmtGBPm(r26.national_share_gbp)}/yr</div><div class="k-sub">50% England central + 100% Wales NDR pool</div></div>
      <div class="kpi"><div class="k-lbl">Local share, pre-reset (2026/27)</div><div class="k-val">${fmtGBPm(r26.local_baseline_gbp)}/yr</div><div class="k-sub">50% England baseline; lower after NNDR resets</div></div>
    </div>
    <p class="muted fiscal-desc">${fmtGBPm(r26.gross_rates_gbp)}/yr gross across ${fmtN(r26.dc_properties)} E&amp;W data centres in ${fmtN(r26.councils)} councils.</p>
    <div class="fiscal-chart"><div class="fiscal-legend"><span><i style="background:${PAL.blue}"></i>Local baseline (pre-reset)</span><span><i style="background:${SLATE}"></i>Central / national share</span></div>
      <svg viewBox="0 0 ${x0 * 2 + ra.length * bw + (ra.length - 1) * gap} 124" role="img" aria-label="Data centre business rates split into local baseline and national share, 2022/23 to 2026/27">${bars}</svg></div>
    <p class="muted fiscal-note">England &amp; Wales annualised gross business rates (VOA 2017/2023/2026 lists × annual multipliers; nominal £m/yr).</p>`;
}

// UK Parliament national petitions, used inside the GB details block
function petitionsHtml() {
  return `<h3>National moratorium petitions (UK)</h3><ul class="pet-list">${DATA.national_petitions.map(p => `
    <li>
      <span class="pet-name">${esc(p.campaign_name)}</span>
      <span class="pet-meta"><span class="pet-sig">${fmtN(p.petition_signatures)} signatures</span>
      ${p.petition_url ? `<a href="${safeUrl(p.petition_url)}" target="_blank" rel="noopener">Petition ↗</a>` : '<span class="muted">no link</span>'}</span>
    </li>`).join('')}</ul>`;
}

// Lifecycle stacked bar: pipeline buckets + Live / Operational segment (shown when life filter is all or Live)
function renderLifecycle(pipe) {
  // operational sites carry no pipeline issue tags, so hide the live segment while an issue filter is active
  const liveN = ((state.life === 'all' || isLive()) && state.issue === 'all') ? opsSet().length : 0;
  const counts = [
    ...LIFE_BUCKETS.map(([k, l, c]) => ({ k, l, c, v: pipe.filter(s => s.lifecycle === k).length })),
    { k: LIVE, l: 'Live / Operational (≥5 MW / hub)', c: PAL.teal, v: liveN },
  ];
  const n = counts.reduce((a, b) => a + b.v, 0);
  $('life-bar').innerHTML = counts.map(b => `<span class="seg${state.life === b.k ? ' active' : ''}" data-life="${esc(b.k)}" style="width:${n ? (b.v / n) * 100 : 0}%;background:${b.c}" title="${esc(b.l)}: ${b.v}"></span>`).join('');
  $('life-legend').innerHTML = counts.map(b => `<li><i style="background:${b.c}"></i>${esc(b.l)} <b>${fmtN(b.v)}</b></li>`).join('');
}

// one-line plain-English definitions for the issue bars
const DEFS = {
  green_belt_countryside: 'Objectors say the scheme builds on open countryside, farmland or designated Green Belt that should stay open.',
  ecology_wildlife: 'Objectors say clearing the land will harm habitats, protected species or nearby nature sites.',
  flood_risk: 'Residents say the site and its paved surfaces will make flooding worse on the land and downstream.',
  water_scarcity: 'Objectors say cooling demand will draw down water supplies in areas already short of water.',
  grid_energy_bills: 'Locals say a large grid connection will strain local power supply, push up bills or delay homes waiting for capacity.',
  air_fossil_pollution: 'Residents say diesel backup generators and any gas plant will worsen local air quality.',
  noise: 'Nearby residents say the constant hum from cooling fans and plant disturbs them, including at night.',
  housing_displacement: 'Objectors say land used for servers could have carried homes the area needs.',
  low_local_benefit: 'Critics say a data centre employs few people and gives little back to the town.',
  visual_heritage: 'Objectors say the buildings will spoil the view of a landscape, townscape or heritage asset.',
  governance_process: 'Objectors say the decision process was unfair, rushed or lacked proper public consultation.',
};

// Issue frequency: denominator is contested sites
function renderFreq(pipe) {
  const contested = pipe.filter(isContested);
  const Y = pipe.length - contested.length;
  $('freq-note').textContent = contested.length
    ? `Share of N=${contested.length} contested schemes raising each issue; excludes ${Y} with no recorded opposition. Click a bar to filter the map.`
    : `No contested schemes in this filter; ${Y} with no recorded opposition.`;
  $('freq').innerHTML = issueStats(contested).sort((a, b) => b.k - a.k).map(r => `
    <div class="bar-row${state.issue === r.id ? ' active' : ''}" data-issue="${esc(r.id)}" role="button" tabindex="0">
      <div class="bar-label">${esc(r.label)}</div>
      <div class="bar-line">
        <div class="bar-track"><span class="bar-fill" style="width:${(r.pct * 100).toFixed(1)}%"></span></div>
        <div class="bar-val">${pct(r.pct)} <small>(${r.k})</small></div>
      </div>
      ${state.issue === r.id ? `<p class="bar-def">${esc(DEFS[r.id] || '')}</p>` : ''}
    </div>`).join('');
}

function renderLegend() {
  $('legend').innerHTML = isLive()
    ? `<div><i style="background:${PAL.teal}"></i>Operational facility (≥5 MW / hub)</div>
       <div><i style="background:#c9cfd8;opacity:.6"></i>Announced pipeline projects (faded)</div>
       <div class="legend-size">${state.clusters ? 'Size = facilities per hub' : 'Size = disclosed MW'}</div>`
    : LIFE_BUCKETS.map(([k, l, c]) => `<div><i style="background:${c}"></i>${l}</div>`).join('') +
      `<div class="legend-size">Size = announced MW (dashed = estimated)</div>`;
}

function toGeo(list, fn) { return { type: 'FeatureCollection', features: list.filter(x => x.lat != null && x.lon != null).map(fn) }; }
const sitesGeo = list => toGeo(list, s => ({
  type: 'Feature', geometry: { type: 'Point', coordinates: [s.lon, s.lat] },
  properties: { id: s.site_id, color: LIFE_COLOR[s.lifecycle] || PAL.blue, r: radius(mwOf(s)), implied: isImplied(s) },
}));
// sites sharing a rounded (lat, lon) get a deterministic golden-angle spiral offset so every pin stays visible/clickable
const opsGeo = list => {
  const seen = {};
  return toGeo(list, o => {
    const k = `${o.lat.toFixed(3)},${o.lon.toFixed(3)}`;
    const idx = seen[k] || 0; seen[k] = idx + 1;
    const a = idx * 2.399963, r = 0.0022 * Math.sqrt(idx);
    return {
      type: 'Feature', geometry: { type: 'Point', coordinates: [o.lon + r * Math.cos(a), o.lat + r * Math.sin(a)] },
      properties: { id: o.id, r: o.mw == null ? 3.5 : Math.max(5, Math.min(20, 1.2 * Math.sqrt(o.mw))) },
    };
  });
};
const clustersGeo = () => toGeo(DATA.operational_clusters, c => ({
  type: 'Feature', geometry: { type: 'Point', coordinates: [c.lon, c.lat] },
  properties: { hub: c.hub, n: c.facility_count, ge5: c.facility_count_ge5mw, dn: c.disclosed_mw_facilities, mw: c.disclosed_mw_total, r: Math.min(26, 6 + 3 * Math.sqrt(c.facility_count)) },
}));

function setVis(layer, on) { if (map && map.getLayer(layer)) map.setLayoutProperty(layer, 'visibility', on ? 'visible' : 'none'); }

// ---- map camera: default Europe view, country / preset fly-to ----
function flatCoords(c) { return typeof c[0] === 'number' ? [c] : c.flatMap(flatCoords); }
function flyToPoints(pts) {
  if (!map || !pts.length) return;
  if (pts.length === 1) return map.flyTo({ center: pts[0], zoom: 7, duration: 900 });
  const lons = pts.map(p => p[0]), lats = pts.map(p => p[1]);
  map.fitBounds([[Math.min(...lons), Math.min(...lats)], [Math.max(...lons), Math.max(...lats)]],
    { padding: viewPad(), maxZoom: 7.5, duration: 900 });
}
function flyToScope() {
  if (!map) return;
  if (!isL2() && !state.codes) return map.fitBounds(EU_BOUNDS, { padding: viewPad(), duration: 700 });
  const pts = [...sites.filter(s => inCountry(s.country) && s.lat != null), ...DATA.operational_sites.filter(o => inCountry(o.country) && o.lat != null)]
    .map(p => [p.lon, p.lat]);
  flyToPoints(pts);
}

function refresh() {
  const live = isLive();
  $('clusters-wrap').hidden = !live;
  setOn($('mode-pipe'), !live);
  setOn($('mode-live'), live);
  const pipe = pipeSet();
  const ops = opsSet();
  $('count').textContent = live ? `${ops.length} live facilities · ${pipe.length} announced pipeline` : `${pipe.length} of ${sites.length} schemes`;
  $('preset-note').textContent = state.codes ? `Scope: ${state.codes.map(c => `${flagOf(c)} ${COUNTRY[c].name}`).join(' + ')}`
    : '';
  // Level 1 = all 8 markets (or Europe ex-UK) overview; Level 2 = one country dossier
  const L2 = isL2();
  $('back').hidden = !L2;
  $('leader').hidden = L2;
  $('side-foot').hidden = L2;
  $('fiscal').hidden = !L2;
  $('life-card').hidden = !L2;
  $('freq-card').hidden = !L2;
  renderLeader();
  renderKpis(pipe);
  renderFiscal();
  renderPresets();
  renderChips();
  renderLifecycle(pipe);
  renderFreq(pipeSet(true));
  renderLegend();
  if (!map || !map.getSource('sites')) return;
  map.getSource('sites').setData(sitesGeo(pipe));
  map.getSource('ops').setData(opsGeo(ops));
  map.getSource('clusters').setData(clustersGeo());
  map.setPaintProperty('sites', 'circle-opacity', live ? 0.14 : ['case', ['get', 'implied'], 0.45, 0.72]);
  map.setPaintProperty('sites', 'circle-stroke-width', live ? 0 : ['case', ['get', 'implied'], 1, 0.5]);
  setVis('ops', live && !state.clusters);
  setVis('clusters', live && state.clusters);
}

function initFilters() {
  ISSUES = DATA.taxonomy.filter(t => t.id !== 'housing_subtag').map(t => ({ ...t, label: ISSUE_LABEL[t.id] || t.label }));
  const fill = (id, opts) => { $(id).innerHTML = opts.map(([v, l]) => `<option value="${esc(v)}">${esc(l)}</option>`).join(''); };
  fill('f-opp', OPP_OPTS);
  fill('f-life', LIFE_OPTS);
  fill('f-scale', SCALE_OPTS);
  fill('f-issue', [['all', 'All issues'], ...ISSUES.map(t => [t.id, t.label])]);
  const counts = {};
  for (const s of sites) counts[s.country] = (counts[s.country] || 0) + 1;
  const ranked = Object.keys(counts).sort((a, b) => counts[b] - counts[a]);
  const exUkN = sites.filter(s => s.country !== 'GB').length;
  fill('f-country', [['all', `All 8 markets (${sites.length})`], ['exUK', `Europe ex-UK (${exUkN})`],
    ...ranked.map(c => [c, `${COUNTRY[c].name} (${counts[c]})`])]);

  const bind = (id, key, isCheck) => $(id).addEventListener('change', e => {
    state[key] = isCheck ? e.target.checked : e.target.value;
    refresh();
  });
  bind('f-opp', 'opp');
  const setLife = v => {
    state.life = v;
    if (isLive()) { state.issue = 'all'; $('f-issue').value = 'all'; }
    if (!isLive()) { state.clusters = false; $('f-clusters').checked = false; }
    $('f-life').value = v;
    refresh();
  };
  $('f-life').addEventListener('change', e => setLife(e.target.value));
  $('kpis').addEventListener('click', e => {
    const t = e.target.closest('.kpi-link');
    if (t) setLife(t.dataset.life);
  });
  $('life-bar').addEventListener('click', e => {
    const seg = e.target.closest('.seg');
    if (seg) setLife(state.life === seg.dataset.life ? 'all' : seg.dataset.life);
  });
  bind('f-scale', 'scale');
  // issue selection leaves the Live (>=5 MW) view, since issues are only raised by pipeline sites
  const leaveLiveForIssue = () => {
    if (!isLive()) return;
    state.life = 'all';
    state.clusters = false;
    $('f-life').value = 'all';
    $('f-clusters').checked = false;
  };
  $('f-issue').addEventListener('change', e => {
    leaveLiveForIssue();
    state.issue = e.target.value;
    refresh();
  });
  $('freq').addEventListener('click', e => {
    const row = e.target.closest('.bar-row');
    if (!row) return;
    leaveLiveForIssue();
    state.issue = state.issue === row.dataset.issue ? 'all' : row.dataset.issue;
    $('f-issue').value = state.issue;
    refresh();
  });
  $('f-country').addEventListener('change', e => {
    state.country = e.target.value;
    state.codes = null;
    refresh();
    flyToScope();
  });
  bind('f-clusters', 'clusters', true);
  // top-bar mode segment: explicit Pipeline / Live (same state as the lifecycle select)
  $('mode-pipe').addEventListener('click', () => setLife('all'));
  $('mode-live').addEventListener('click', () => setLife(LIVE));
  // removable chips: clear one filter (scope/market chips also refit the map)
  $('chips-bar').addEventListener('click', e => {
    const b = e.target.closest('[data-clear]');
    if (!b) return;
    const k = b.dataset.clear;
    if (k === 'life') return setLife('all');
    if (k === 'country' || k === 'codes') { state.country = 'all'; state.codes = null; syncSelects(); refresh(); return flyToScope(); }
    state[k] = DEFAULT[k];
    syncSelects();
    refresh();
  });
  $('f-reset').addEventListener('click', () => {
    Object.assign(state, DEFAULT);
    syncSelects();
    refresh();
    flyToScope();
  });
  $('presets').addEventListener('click', e => {
    const btn = e.target.closest('.preset');
    if (!btn) return;
    const p = PRESETS.find(x => x.id === btn.dataset.preset);
    Object.assign(state, DEFAULT, p.cfg);
    syncSelects();
    refresh();
    if (p.view && p.view.bounds) map.fitBounds(p.view.bounds, { padding: viewPad(), duration: 900 });
    else if (p.view) map.flyTo({ center: p.view.center, zoom: p.view.zoom, duration: 900 });
    else flyToScope();
  });
  $('leader').addEventListener('click', e => {
    const row = e.target.closest('.mk-row');
    if (row) { sideScroll = $('side').scrollTop; selectCountry(row.dataset.code); }
  });
  $('back').addEventListener('click', () => { closeDrawer(); selectCountry('all'); $('side').scrollTop = sideScroll; });
  $('map-reset').addEventListener('click', () => map.fitBounds(EU_BOUNDS, { padding: viewPad(), duration: 600 }));
}

function linksBar(pairs) {
  const items = pairs.filter(([, u]) => u);
  if (!items.length) return '';
  return `<nav class="links">${items.map(([label, url, cls]) =>
    `<a class="pill ${cls || ''}" href="${safeUrl(url)}" target="_blank" rel="noopener">${esc(label)} ↗</a>`).join('')}</nav>`;
}

function badges(s) {
  const b = [];
  if (isGB(s) && s.ai_growth_zone_confirmed) b.push(`<span class="badge confirmed" title="Inside a GOV.UK-confirmed AI Growth Zone">AI Growth Zone (confirmed)</span>`);
  else if (isGB(s) && s.ai_growth_zone_claimed) b.push(`<span class="badge claimed" title="${esc(s.ai_growth_zone_basis)}">AI Growth Zone (claimed)</span>`);
  if (s.fast_track && s.fast_track !== 'None') b.push(`<span class="badge ghost" title="Planning fast-track route">Fast-track: ${esc(s.fast_track)}</span>`);
  if (s.housing_subtag && !['n/a', 'None'].includes(s.housing_subtag)) b.push(`<span class="badge ghost">Housing: ${esc(s.housing_subtag)}</span>`);
  b.push(`<span class="badge ghost">${esc(sourceLabel(s.source_quality))}</span>`);
  return b.join(' ');
}

// on-site "What's happening" card built from the scheme's own fields
function summaryCard(s) {
  const mw = mwOf(s);
  const raw = [s.public_objections, (s.claims_opposition || [])[0], (s.campaigns_list || [])[0]].find(x => x && String(x).trim());
  const snip = raw ? String(raw).trim() : '';
  const short = snip.length > 220 ? `${snip.slice(0, 217).trimEnd()}…` : snip;
  return `<div class="summary-card">
    <div class="lbl">What's happening</div>
    <p><b>${esc(s.stage || 'Stage not stated')}</b>${s.status ? ` · ${esc(s.status)}` : ''}. Applicant: ${esc(s.applicant || 'not stated')}.
    Capacity: ${mw != null ? `${s.disclosed_mw != null ? fmtMW(s.disclosed_mw) : `~${fmtN(mw)} MW (estimated, not disclosed)`}` : 'not disclosed'}.</p>
    <p class="sm"><b>Proposed benefits:</b> ${esc(benefitLine(s))}.</p>
    <p class="sm">${esc(s.opposition_status)} · ${s.public_objection_count ?? 0} recorded objections${s.issues.length ? ` · raised: ${s.issues.map(i => esc(SHORT[i] || i)).join(', ')}` : ''}.</p>
    ${short ? `<blockquote>${esc(short)}</blockquote>` : '<p class="sm">No public opposition text recorded for this scheme.</p>'}
  </div>`;
}

// right drawer: collapsed by default; opened by site/ops/cluster clicks, closed by × / empty map / Back
// overlay drawer: no grid change, so the map never resizes under the cursor
function showDrawer() {
  $('drawer').classList.add('open');
  $('layout').classList.add('drawer-open');
  $('drawer-scrim').hidden = false;
}
function closeDrawer() {
  $('drawer').classList.remove('open');
  $('layout').classList.remove('drawer-open');
  $('drawer-scrim').hidden = true;
}

// ---- session 10 drawer helpers ----
const tileHtml = (lbl, val, sm) => `<div class="ctx-tile"><div class="lbl">${lbl}</div><div class="val">${val}</div><div class="sm">${sm}</div></div>`;
const shortDate = d => { const t = Date.parse(d); return isNaN(t) ? String(d || '') : new Date(t).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' }); };
// Google News titles end in " - Outlet"
const outletOf = title => { const t = String(title || ''); const i = t.lastIndexOf(' - '); return i > 0 ? t.slice(i + 3) : ''; };
const capOf = s => {
  if (s.disclosed_mw != null) return `<span class="badge cap-badge">${fmtMW(s.disclosed_mw)} (disclosed)</span>`;
  if (s.implied_mw != null) return `<span class="badge cap-badge" title="Footprint-based estimate, not disclosed">~${fmtN(s.implied_mw)} MW (estimated from site footprint)</span>`;
  if (s.estimated_mw != null) return `<span class="badge cap-badge" title="Estimated from operator or project type, not disclosed">~${fmtN(s.estimated_mw)} MW (estimated from operator / project type · undisclosed)</span>`;
  return '<span class="badge cap-badge undisclosed">MW undisclosed</span>';
};
// site local tax per MW (municipal Hebesatz where matched, else country typical); annual yield on disclosed MW, else tagged estimate
function localYield(s, f) {
  if (!f) return { val: 'not verified', sm: 'No per-MW figure for this market' };
  const perMW = s.site_local_tax_usd_ppp ?? f.net;
  const val = `${fmtN(perMW)} USD PPP/MW`;
  const mw = mwOf(s);
  if (mw == null) return { val, sm: 'Annual yield needs a site MW figure' };
  const tag = s.disclosed_mw != null ? '' : ' (based on estimated MW)';
  return { val, sm: `~${((mw * perMW) / 1e6).toFixed(1)} M USD/yr${tag}` };
}

function quoteItem(q, s, srcByUrl) {
  const txt = q.quote ?? q.text ?? '';
  const lang = LANG[s.country] || 'Original';
  const en = q.translation_en;
  const body = en && en !== txt
    ? `<blockquote>${esc(en)}</blockquote><details class="orig"><summary>Original (${esc(lang)})</summary><blockquote>${esc(txt)}</blockquote></details>`
    : `<blockquote>${esc(txt)}</blockquote>`;
  const pill = lang === 'English' ? '' : `<span class="lang-tag">${esc(lang)}</span> `;
  const outlet = outletOf((srcByUrl[q.url] || {}).title);
  const meta = [outlet, q.date ? shortDate(q.date) : ''].filter(Boolean).map(esc).join(' · ');
  return `<li>${pill}${body}
    <p class="sm">${meta ? `<span class="outlet">${meta}</span> · ` : ''}${q.url ? `<a href="${safeUrl(q.url)}" target="_blank" rel="noopener">Source ↗</a>` : ''}</p></li>`;
}

function quotesHtml(s) {
  const quotes = (s.opposition_quotes && s.opposition_quotes.length)
    ? s.opposition_quotes
    : (s.claims_opposition || []).map(t => ({ text: typeof t === 'string' ? t : (t.text || ''), url: t.url || null }));
  if (!quotes.length) return '<p class="muted">No verbatim opposition text recorded.</p>';
  const srcByUrl = Object.fromEntries(matchedSources(s).map(x => [x.url, x]));
  return `<ul class="quote-list">${quotes.map(q => quoteItem(q, s, srcByUrl)).join('')}</ul>`;
}

// EU sources are an array of {url, title, date}; GB sources are a dict of S-codes
function matchedSources(s) {
  const raw = Array.isArray(s.sources) ? s.sources : Object.values(s.sources || {}).map(v => (typeof v === 'string' ? { url: v, title: v } : v));
  return raw.filter(x => x && x.url);
}
function sourcesHtml(s) {
  const srcs = matchedSources(s);
  if (!srcs.length) return '<p class="muted">No matched sources.</p>';
  return `<ol class="src-list">${srcs.slice(0, 8).map(x => `<li><a href="${safeUrl(x.url)}" target="_blank" rel="noopener">${esc(x.title || x.url)}</a>
    <small>${[outletOf(x.title), x.date ? shortDate(x.date) : ''].filter(Boolean).map(esc).join(' · ')}</small></li>`).join('')}</ol>
    ${srcs.length > 8 ? `<p class="tiny-note">+${srcs.length - 8} more matched sources in the data file</p>` : ''}`;
}

function openDrawer(id) {
  const s = siteById[id];
  const camps = isGB(s) ? (campsBySite[id] || []) : [];
  const tl = tlBySite[id] || [];
  const c = COUNTRY[s.country] || {};
  const f = fiscalOf(s.country);
  // UK sources are {S1: url}; EU sources are [{url, title, ...}]
  const primary = Object.values(s.sources || {}).map(v => (v && v.url) || v).find(u => /^https?:/.test(u || '')) || tl.flatMap(e => e.source_urls || []).find(u => /^https?:/.test(u));
  const dcw = isGB(s) ? `https://datacentrewatch.uk/scheme/${encodeURIComponent(s.site_id)}/` : null;
  const petition = camps.find(p => p.petition_url);
  const campHtml = camps.map(p =>
    `<li>${esc(p.campaign_name)} · ${fmtN(Number(p.petition_signatures))}${p.petition_url ? ` · <a href="${safeUrl(p.petition_url)}" target="_blank" rel="noopener">Petition ↗</a>` : ''}</li>`).join('');
  const tlHtml = tl.map(e => `
    <li>
      <time>${esc(e.date)}${e.is_objection ? ' · objection' : ''}</time>
      <p>${esc(e.text)}</p>
      ${(e.source_urls || []).map(u => `<a href="${safeUrl(u)}" target="_blank" rel="noopener">[Source ↗]</a>`).join(' ')}
    </li>`).join('');
  const reg = (isGB(s) && REGULATOR[s.nation]) || c.env_regulator || 'not verified';
  const yl = localYield(s, f);
  const ukRows = [
    ['Decision body', s.decision_body], ['Council decision', s.council_decision],
    ['Public objections', s.public_objection_count], ['Site area', s.footprint_text || (s.site_area_ha != null ? `${s.site_area_ha} ha` : null)],
  ].filter(([, v]) => v != null && v !== '').map(([l, v]) => `<dt>${l}</dt><dd>${esc(v)}</dd>`).join('');
  const issues = s.issues.length
    ? `<div class="chips">${s.issues.map(i => `<span class="chip">${esc(SHORT[i] || i)}</span>`).join('')}</div>`
    : `<p class="muted">${isContested(s) ? 'Documented opposition (specific grievance not detailed in local press coverage)' : 'No issues cited.'}</p>`;

  $('d-body').innerHTML = `
    <h2 class="d-title">${esc(s.site_name)}</h2>
    <p class="muted"><span class="flag-badge">${flagOf(s.country)}</span>${esc(s.where)} · ${esc(s.country_name || c.name)}</p>
    <div class="badges">${capOf(s)}
      <span class="badge" style="background:${LIFE_COLOR[s.lifecycle] || PAL.blue}">${esc(s.lifecycle)}</span>
      <span class="badge opp-badge">${esc(s.opposition_status)}</span>
      ${badges(s)}</div>

    <div class="ctx-strip">
      ${tileHtml('Nearby (15 km)', `${s.nearby_pipeline_n ?? 0} pipeline (${fmtN(s.nearby_pipeline_mw)} MW) · ${s.nearby_ops_n ?? 0} live`, 'Other schemes and live facilities')}
      ${tileHtml('Water stress', esc(s.water_stress || c.water_stress_baseline || 'n/a'), 'WRI Aqueduct, site level')}
      ${tileHtml('Est. local tax', esc(yl.val), `${esc(siteRateNote(s, c))}<br>${yl.sm}`)}
    </div>
    ${summaryCard(s)}

    <dl class="kv">
      <dt>Operator / Applicant</dt><dd>${esc(s.operator || s.applicant || 'not stated')}</dd>
      <dt>Stage</dt><dd>${esc(s.stage || 'not stated')}${s.status ? ' · ' + esc(s.status) : ''}</dd>
      <dt>Env. regulator</dt><dd>${esc(reg)}</dd>
      <dt>Local tax</dt><dd>${esc(c.local_tax_instrument || 'not verified')}</dd>
      <dt>Waste heat</dt><dd>${esc(c.waste_heat_rule || 'not verified')}</dd>
      ${ukRows}
      <dt>Benefits</dt><dd>${esc(benefitLine(s))}</dd>
    </dl>

    <h3>Opposition &amp; evidence</h3>
    ${issues}
    ${quotesHtml(s)}
    <h3>Matched sources</h3>
    ${sourcesHtml(s)}


    ${campHtml ? `<h3>Petitions</h3><ul class="plain">${campHtml}</ul>` : ''}

    <h3>Timeline</h3>
    <ol class="stepper">${tlHtml || '<li><p class="muted">No dated events.</p></li>'}</ol>

    <nav class="refs">Sources: ${[['DCW record', dcw], ['Primary source', primary], ['Petition', petition && petition.petition_url]]
      .filter(([, u]) => u).map(([l, u]) => `<a href="${safeUrl(u)}" target="_blank" rel="noopener">${esc(l)} ↗</a>`).join(' · ') || 'none recorded'}</nav>
  `;
  showDrawer();
}

// council rate note for the drawer: specific Hebesatz when matched, else the country typical range
function siteRateNote(s, c) {
  if (s.site_local_tax_basis === 'municipality_rate' && s.site_council_rate_note) return s.site_council_rate_note;
  return `Country typical council (range ${fmtN(c.local_low_usd_ppp)}–${fmtN(c.local_high_usd_ppp)})`;
}

// empty-state card shown before any pin is clicked
function welcomeHtml() {
  const rows = LIFE_BUCKETS.map(([, l, c]) => `<div class="w-row"><i class="w-sw" style="background:${c}"></i><span>${esc(l)}</span></div>`).join('')
    + `<div class="w-row"><i class="w-sw" style="background:${PAL.teal}"></i><span>Live / operational facility (≥5 MW or hub)</span></div>`;
  return `<div class="welcome">
    <h2 class="d-title">Click any pin on the map</h2>
    <p class="lead muted">Each pin is a data-centre scheme or live facility across the 8 core markets. Here is what the map encodes.</p>
    <div class="w-row"><span style="font-weight:700;min-width:58px">Colour</span><span>Project stage (planning to construction), or teal for live facilities.</span></div>
    <div class="w-row"><span style="font-weight:700;min-width:58px">Size</span><span>Announced capacity in MW. Faded, outlined pins = estimated where the developer has not disclosed a figure.</span></div>
    <div class="w-row"><span style="font-weight:700;min-width:58px">Click</span><span>A pin opens the scheme's objections, sources and timeline. A teal cluster opens its facilities in that hub.</span></div>
    <h3>Stage key</h3>
    ${rows}
  </div>`;
}

// physical footprint rows shared by facility and cluster drawers
function footprintRows(clusterN, countries = []) {
  const cl = clusterN != null
    ? `Cluster of ${fmtN(clusterN)} facilities. Cumulative emissions and noise are not modelled here; each site sits under its own permits and planning conditions.`
    : null;
  const reg = countries.length ? countries.map(c => `${flagOf(c)} ${(COUNTRY[c] || {}).env_regulator || 'not verified'}`).join(' · ') : BACKUP_NOTE;
  return `<div class="phys-row"><b>Backup / emissions</b>${esc(reg)}</div>
    <div class="phys-row"><b>Noise / proximity</b>${esc(cl || NOISE_NOTE)}</div>`;
}

function openCluster(hub) {
  const c = DATA.operational_clusters.find(x => x.hub === hub);
  const ops = DATA.operational_sites.filter(o => o.cluster_key === hub);
  if (!c) return;
  const operators = Array.isArray(c.operators) ? c.operators.join(', ') : (c.operators || 'not stated');
  const codes = [...new Set(ops.map(o => o.country))];
  $('d-body').innerHTML = `
    <h2 class="d-title">${esc(hub)} cluster</h2>
    <p class="muted">${codes.map(flagOf).join(' ')} ${fmtN(c.facility_count)} facilities · ${fmtN(c.facility_count_ge5mw)} at ≥5 MW</p>
    <div class="badges"><span class="badge" style="background:${PAL.teal}">Live / Operational hub</span></div>
    <dl class="kv">
      <dt>Operators</dt><dd>${esc(operators)}</dd>
      <dt>Disclosed MW</dt><dd>${fmtMW(c.disclosed_mw_total)} <small class="muted">(${fmtN(c.disclosed_mw_facilities)} facilities with MW)</small></dd>
      <dt>VOA Rateable Value</dt><dd>${c.voa_rv_gbp != null ? `${fmtGBPm(c.voa_rv_gbp)} <small class="muted">(gross rates ${fmtGBPm(c.voa_gross_rates_gbp)}; ${fmtN(c.voa_matched_facilities)} facilities matched)</small>` : 'no VOA match (UK only)'}</dd>
    </dl>
    <h3>Facilities</h3>
    <ol class="plain">${ops.map(o => `<li><b>${esc(o.name)}</b> · ${o.mw != null ? fmtMW(o.mw) : 'MW not disclosed'}</li>`).join('')}</ol>
    <h3>Physical footprint</h3>
    <div class="cell fiscal phys"><div class="lbl">Physical footprint</div>
      <div class="val">${fmtMW(c.disclosed_mw_total)}</div>
      <div class="sm">Aggregate of disclosed facility MW.</div>
      ${footprintRows(c.facility_count, codes)}</div>
  `;
  showDrawer();
}

// key-value metric row used in the fiscal / physical cards
function metricRow(label, val, note) {
  return `<div class="metric"><div class="m-lbl">${esc(label)}</div><div class="m-val">${val}</div>${note ? `<div class="m-note">${note}</div>` : ''}</div>`;
}
function voaRvVal(o) {
  return o.voa_rv_gbp != null ? fmtGBPm(o.voa_rv_gbp) : '<small class="muted">no VOA match</small>';
}
function voaRvNote(o) {
  if (o.voa_rv_gbp == null) return 'Not matched to a VOA 2026 data-centre entry';
  return `${fmtN(o.voa_property_count)} VOA ${o.voa_property_count === 1 ? 'entry' : 'entries'} · matched by ${esc(o.voa_match_method)}`;
}
function grossVal(o) {
  return o.voa_gross_rates_gbp != null ? fmtGBPm(o.voa_gross_rates_gbp) : '<small class="muted">n/a</small>';
}
function waterVal(o) {
  const ea = hasValue(o.ea_water_stress) ? `EA stress: ${esc(o.ea_water_stress)}` : null;
  const cool = hasValue(o.cooling_water) ? `cooling ${esc(o.cooling_water)}` : null;
  return [ea, cool].filter(Boolean).join(' · ') || 'Not disclosed';
}

function openOps(id) {
  const o = opsById[id];
  const c = COUNTRY[o.country] || {};
  const f = fiscalOf(o.country);
  const capBadge = o.mw != null
    ? `<span class="badge cap-badge">${fmtMW(o.mw)}</span>`
    : '<span class="badge cap-badge undisclosed">MW undisclosed · kept via major operator / hub</span>';
  const mwRow = o.mw != null
    ? `${fmtMW(o.mw)} <small class="muted">(${esc(o.mw_source)})</small>`
    : 'MW undisclosed · kept via major operator / hub';
  const tagB = f && f.est ? '<span class="tag">Statutory estimate</span>' : '<span class="tag">Benchmark</span>';
  let yieldBody;
  if (!f) yieldBody = '<p class="muted">No per-MW figure for this market.</p>';
  else if (o.mw != null) yieldBody = `${metricRow('Implied local yield', `~${(o.mw * f.net / 1e6).toFixed(1)} M USD/yr ${tagB}`, `${fmtMW(o.mw)} × ${fmtN(f.net)} USD PPP/MW local`)}
    ${metricRow('Implied gross yield', `~${(o.mw * f.gross / 1e6).toFixed(1)} M USD/yr ${tagB}`, `${fmtMW(o.mw)} × ${fmtN(f.gross)} USD PPP/MW gross`)}`;
  else yieldBody = `${metricRow('Country rate, local', `${fmtN(f.net)} USD PPP/MW ${tagB}`, '')}
    ${metricRow('Country rate, gross', `${fmtN(f.gross)} USD PPP/MW`, '')}
    <p class="explainer">${esc(c.explainer_text || '')}</p>`;
  if (isGB(o) && o.voa_rv_gbp != null) yieldBody += metricRow('VOA rateable value', voaRvVal(o), voaRvNote(o));
  const reg = isGB(o) ? (REGULATOR[o.nation] || 'Not verified') : (c.env_regulator || 'Not verified');
  $('d-body').innerHTML = `
    <h2 class="d-title">${esc(o.name)}</h2>
    <p class="muted"><span class="flag-badge">${flagOf(o.country)}</span>${esc(o.city)} · ${esc(o.hub || o.nation || c.name)}</p>
    <div class="badges">
      <span class="badge" style="background:${PAL.teal}">Live / Operational</span>
      ${capBadge}
      <span class="badge ghost">${o.net_count ?? 'n/a'} networks peering</span>
    </div>
    ${linksBar([
      ['PeeringDB', o.peeringdb_url, 'teal'],
      ['Operator website', o.website, 'teal'],
    ])}

    <dl class="kv">
      <dt>Operator</dt><dd>${esc(o.operator)}</dd>
      <dt>Capacity</dt><dd>${mwRow}</dd>
      <dt>Local authority</dt><dd>${esc(o.local_authority || 'not stated')}</dd>
      <dt>Facility type</dt><dd>${esc(o.facility_type || 'not stated')}</dd>
    </dl>

    <h3>Estimated local fiscal yield</h3>
    <div class="cell fiscal">${yieldBody}</div>

    <h3>Nearby, 15 km</h3>
    <div class="cell">
      <div class="val">${fmtN(o.nearby_pipeline_n)} announced pipeline schemes (${fmtN(o.nearby_pipeline_mw)} MW) within 15 km</div>
      <div class="sm">${fmtN(o.nearby_ops_n)} other live facilities within 15 km</div>
    </div>

    <h3>Physical footprint</h3>
    <div class="cell fiscal phys">
      ${metricRow('Power', fmtMW(o.mw), o.mw_source ? esc(o.mw_source) : '')}
      ${metricRow('Heat network', o.heat_network && o.heat_network !== 'None disclosed' ? esc(o.heat_network) : 'None disclosed', '')}
      ${metricRow('Water & cooling', waterVal(o), '')}
      ${metricRow('Backup / noise', `${esc(reg)} permits & planning conditions`, '')}
    </div>
  `;
  showDrawer();
}

// Proposed benefits from scheme fields (developer claims; waste heat and S106 flags from the scheme text)
function benefitLine(s) {
  const items = [];
  if (s.developer_claimed_jobs_n != null) items.push(`Jobs: ${fmtN(s.developer_claimed_jobs_n)} FTE (developer claim)`);
  if (s.has_waste_heat) items.push('Waste heat (proposed)');
  if (s.has_s106_community) items.push('S106 / community fund');
  return items.length ? items.join(' · ') : 'Not stated';
}

function hover(layer, textFn) {
  const tip = $('tip');
  map.on('mousemove', layer, e => {
    map.getCanvas().style.cursor = 'pointer';
    tip.innerHTML = textFn(e.features[0].properties);
    tip.hidden = false;
    const m = map.getContainer();
    const x = Math.min(e.point.x + 14, m.clientWidth - tip.offsetWidth - 8);
    const y = Math.min(e.point.y + 14, m.clientHeight - tip.offsetHeight - 8);
    tip.style.left = `${Math.max(8, x)}px`;
    tip.style.top = `${Math.max(8, y)}px`;
  });
  map.on('mouseleave', layer, () => { tip.hidden = true; map.getCanvas().style.cursor = ''; });
}

function addMapLayers() {
  const empty = { type: 'FeatureCollection', features: [] };
  if (!map.getSource('sites')) map.addSource('sites', { type: 'geojson', data: empty });
  if (!map.getSource('ops')) map.addSource('ops', { type: 'geojson', data: empty });
  if (!map.getSource('clusters')) map.addSource('clusters', { type: 'geojson', data: empty });
  if (!map.getLayer('sites')) map.addLayer({
    id: 'sites', type: 'circle', source: 'sites',
    paint: {
      'circle-color': ['get', 'color'], 'circle-radius': ['get', 'r'], 'circle-opacity': 0.72,
      'circle-stroke-color': ['case', ['get', 'implied'], '#374151', '#fff'],
      'circle-stroke-width': ['case', ['get', 'implied'], 1, 0.5],
    },
  });
  if (!map.getLayer('ops')) map.addLayer({
    id: 'ops', type: 'circle', source: 'ops', layout: { visibility: 'none' },
    paint: { 'circle-color': PAL.teal, 'circle-radius': ['get', 'r'], 'circle-opacity': 0.95, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1 },
  });
  if (!map.getLayer('clusters')) map.addLayer({
    id: 'clusters', type: 'circle', source: 'clusters', layout: { visibility: 'none' },
    paint: { 'circle-color': PAL.teal, 'circle-radius': ['get', 'r'], 'circle-opacity': 0.8, 'circle-stroke-color': '#fff', 'circle-stroke-width': 1.5 },
  });
}

function initMap() {
  map = new maplibregl.Map({
    container: 'map', style: STYLES[THEME], center: EU_CENTER, zoom: EU_ZOOM, minZoom: 1.5,
  });
  map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');
  map.on('load', () => {
    map.fitBounds(EU_BOUNDS, { padding: viewPad(), duration: 0 });
    addMapLayers();
    hover('sites', p => {
      const s = siteById[p.id];
      return `<b>${flagOf(s.country)} ${esc(s.site_name)}</b>${esc(s.where)}<br>${esc(s.lifecycle)}<br>${s.disclosed_mw != null ? fmtMW(s.disclosed_mw) : (mwOf(s) != null ? `~${fmtMW(mwOf(s))} (estimated, not disclosed)` : 'MW n/a')}<br><span class="muted">${esc(benefitLine(s))}</span>`;
    });
    hover('ops', p => {
      const o = opsById[p.id];
      return `<b>${flagOf(o.country)} ${esc(o.name)}</b>${esc(o.operator)} · ${esc(o.city)}<br>${o.mw != null ? fmtMW(o.mw) : 'MW not disclosed'}`;
    });
    hover('clusters', p => `<b>${esc(p.hub)} cluster</b>${fmtN(p.n)} facilities (${fmtN(p.ge5)} ≥5 MW)<br>${fmtN(p.dn)} with disclosed MW · ${fmtMW(p.mw)}`);
    map.on('click', e => {
      togglePop(false);
      if (!map.queryRenderedFeatures(e.point, { layers: ['sites', 'ops', 'clusters'] }).length) closeDrawer();
    });
    map.on('click', 'sites', e => openDrawer(e.features[0].properties.id));
    map.on('click', 'ops', e => openOps(e.features[0].properties.id));
    map.on('click', 'clusters', e => openCluster(e.features[0].properties.hub));
    refresh();
  });
}

async function main() {
  THEME = readTheme(); paintTheme();
  if ($('theme-toggle')) $('theme-toggle').addEventListener('click', () => setTheme(THEME === 'dark' ? 'light' : 'dark'));
  DATA = await (await fetch('./data/eu_dc_dashboard.json')).json();
  DATA.sites = DATA.sites.filter(s => CORE.includes(s.country));
  DATA.operational_sites = DATA.operational_sites.filter(o => CORE.includes(o.country));
  DATA.countries = DATA.countries.filter(c => CORE.includes(c.code));
  DATA.operational_clusters = DATA.operational_clusters.filter(c => DATA.operational_sites.some(o => o.cluster_key === c.hub));
  sites = DATA.sites;
  siteById = Object.fromEntries(sites.map(s => [s.site_id, s]));
  opsById = Object.fromEntries(DATA.operational_sites.map(o => [o.id, o]));
  COUNTRY = Object.fromEntries(DATA.countries.map(c => [c.code, c]));
  campsBySite = {};
  for (const c of DATA.campaigns) if (c.site_id) (campsBySite[c.site_id] ||= []).push(c);
  tlBySite = {};
  for (const e of DATA.timeline) if (e.site_id && siteById[e.site_id]) (tlBySite[e.site_id] ||= []).push(e);
  for (const k in tlBySite) tlBySite[k].sort((a, b) => dateVal(a.date) - dateVal(b.date));
  $('gen').textContent = DATA.generated;
  initFilters();
  $('d-body').innerHTML = welcomeHtml();
  if (window.innerWidth <= 900) setSide(false);
  initMap();
  $('d-close').addEventListener('click', closeDrawer);
  $('drawer-scrim').addEventListener('click', closeDrawer);
  $('filters-toggle').addEventListener('click', () => togglePop($('filters-pop').hidden));
  $('compare-open').addEventListener('click', openCompare);
  $('compare-side').addEventListener('click', openCompare);
  $('compare-close').addEventListener('click', closeCompare);
  $('compare-scrim').addEventListener('click', closeCompare);
  $('compare-body').addEventListener('click', e => {
    const th = e.target.closest('th[data-sort]');
    const tr = e.target.closest('tr[data-code]');
    if (th) {
      const k = th.dataset.sort;
      cmpSort = { key: k, dir: cmpSort.key === k ? -cmpSort.dir : (k === 'name' ? 1 : -1) };
      renderCompare();
    } else if (tr) { closeCompare(); selectCountry(tr.dataset.code); }
  });
  $('side-toggle').addEventListener('click', () => setSide(false));
  $('side-open').addEventListener('click', () => setSide(true));
  window.addEventListener('keydown', e => {
    if (e.key !== 'Escape') return;
    if (!$('compare-modal').hidden) closeCompare();
    else if (!$('filters-pop').hidden) togglePop(false);
    else if ($('drawer').classList.contains('open')) closeDrawer();
  });
  window.addEventListener('resize', () => map && map.resize());
}

main();
