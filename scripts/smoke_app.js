// Stubbed-DOM smoke test: runs site/app.js against the real site/data/eu_dc_dashboard.json.
// Usage: node scripts/smoke_app.js   (exit 1 on any thrown error or undefined/NaN in rendered HTML)
const fs = require('fs'), vm = require('vm'), path = require('path');
const ROOT = path.resolve(__dirname, '..');
const APP = fs.readFileSync(path.join(ROOT, 'site/app.js'), 'utf8');
const DATA_TEXT = fs.readFileSync(path.join(ROOT, 'site/data/eu_dc_dashboard.json'), 'utf8');
const DATA = JSON.parse(DATA_TEXT);
// mirror app.js: 8 core markets only
const CORE8 = ['GB', 'DE', 'FR', 'IE', 'NL', 'ES', 'FI', 'DK'];
DATA.sites = DATA.sites.filter(s => CORE8.includes(s.country));
DATA.operational_sites = DATA.operational_sites.filter(o => CORE8.includes(o.country));
DATA.countries = DATA.countries.filter(c => CORE8.includes(c.code));
const LIVE = 'Live / Operational (>= 5 MW)';
const errors = [], warnings = [], log = [];

// ---- DOM stub ----
const els = {};
function mkClassList() {
  const set = new Set();
  return { add: c => set.add(c), remove: c => set.delete(c), toggle: c => (set.has(c) ? set.delete(c) : set.add(c)), contains: c => set.has(c) };
}
function mkEl(id) {
  return {
    id, innerHTML: '', textContent: '', value: 'all', checked: false, hidden: false, style: {}, dataset: {},
    classList: mkClassList(), handlers: {}, offsetWidth: 100, offsetHeight: 20,
    addEventListener(ev, fn) { (this.handlers[ev] ||= []).push(fn); },
    dispatch(ev, e = {}) { (this.handlers[ev] || []).forEach(fn => fn({ target: this, ...e })); },
    closest() { return null; },
  };
}
const document = {
  getElementById(id) { return els[id] || (els[id] = mkEl(id)); },
  querySelectorAll() { return []; },
};

// ---- maplibre stub: 'load' fires synchronously; layer events are fired by the harness ----
const listeners = {};
let MAP = null;
class Map {
  constructor(o) { this.opts = o; this.sources = {}; this.layers = {}; this.flights = []; MAP = this; }
  on(ev, a, b) {
    if (typeof a === 'function') { if (ev === 'load') a(); else (listeners[`${ev}:*`] ||= []).push(a); return; }
    (listeners[`${ev}:${a}`] ||= []).push(b);
  }
  addControl() {}
  addSource(id, spec) { this.sources[id] = { data: spec.data, setData(d) { this.data = d; } }; }
  getSource(id) { return this.sources[id]; }
  addLayer(l) {
    if (!this.sources[l.source]) throw new Error(`addLayer ${l.id} before addSource ${l.source}`);
    this.layers[l.id] = l;
  }
  getLayer(id) { return this.layers[id] || null; }
  setLayoutProperty() {} setPaintProperty() {}
  flyTo(o) { this.flights.push(o); }
  fitBounds(b) { this.flights.push({ bounds: b }); }
  getCanvas() { return { style: {} }; }
  getContainer() { return { clientWidth: 800, clientHeight: 600 }; }
  resize() { this.resizes = (this.resizes || 0) + 1; }
  queryRenderedFeatures() { return MAP_HITS; }
}
let MAP_HITS = []; // features under the next map click (empty = empty canvas)
const maplibregl = { Map, NavigationControl: class {} };
function fireMapClick(hits = []) {
  MAP_HITS = hits;
  (listeners['click:*'] || []).forEach(fn => fn({ point: { x: 1, y: 1 } }));
  MAP_HITS = [];
}
function fire(ev, layer, props) {
  const fns = listeners[`${ev}:${layer}`] || [];
  if (!fns.length) throw new Error(`no ${ev} listener on ${layer}`);
  fns.forEach(fn => fn({ features: [{ properties: props }], point: { x: 10, y: 10 } }));
}

// ---- run app.js in a sandbox ----
const sandbox = {
  document, maplibregl, console, Date, Math, JSON, Object, Number, String, Array, Set, Map: globalThis.Map,
  window: { addEventListener() {} },
  fetch: async () => ({ json: async () => JSON.parse(DATA_TEXT) }),
};
sandbox.globalThis = sandbox;
vm.createContext(sandbox);
process.on('unhandledRejection', e => errors.push(`unhandled: ${e && e.stack ? e.stack.split('\n').slice(0, 2).join(' | ') : e}`));
process.on('uncaughtException', e => errors.push(`uncaught: ${e.stack.split('\n').slice(0, 2).join(' | ')}`));
vm.runInContext(APP, sandbox, { filename: 'app.js' });

const tick = () => new Promise(r => setImmediate(r));
let waited = 0;
(async () => {
  while (!MAP && waited++ < 100) await tick();
  await tick();
  if (!MAP) { errors.push('map never created'); return finish(); }

  const $ = id => els[id] || document.getElementById(id);
  const step = (name, fn) => {
    try { fn(); } catch (e) { errors.push(`${name}: ${e.stack.split('\n').slice(0, 2).join(' | ')}`); }
    for (const [id, el] of Object.entries(els)) {
      const html = `${el.innerHTML}${el.textContent}`;
      if (/undefined|NaN|\[object Object\]/.test(html)) warnings.push(`${name}: #${id} shows undefined/NaN`);
    }
    log.push(`${name}: ${$('count').textContent}`);
  };
  const setSel = (id, value) => { const el = $(id); el.value = value; el.dispatch('change'); };
  const setCountry = c => setSel('f-country', c);
  const setLive = on => { $('f-life').value = on ? LIVE : 'all'; $('f-life').dispatch('change'); };
  const preset = id => $('presets').dispatch('click', { target: { closest: () => ({ dataset: { preset: id } }) } });
  const drawerText = () => $('d-body').innerHTML;

  step('init All Europe', () => { if (!$('kpis').innerHTML) throw new Error('kpis empty'); if ($('layout').classList.contains('drawer-open')) throw new Error('drawer open on load'); });
  for (const c of ['all', 'GB', 'IE', 'ES', 'DE', 'FR']) step(`country ${c}`, () => setCountry(c));
  for (const c of ['all', 'GB', 'IE', 'ES', 'DE', 'FR']) step(`live+country ${c}`, () => { setCountry(c); setLive(true); });
  step('live all Europe clusters on', () => { $('f-clusters').checked = true; $('f-clusters').dispatch('change'); });
  step('back to pipeline', () => { $('f-clusters').checked = false; $('f-clusters').dispatch('change'); setLive(false); setCountry('all'); });
  for (const t of DATA.taxonomy.filter(t => t.id !== 'housing_subtag')) step(`issue ${t.id}`, () => setSel('f-issue', t.id));
  step('issue reset', () => setSel('f-issue', 'all'));
  step('freq bar click', () => $('freq').dispatch('click', { target: { closest: () => ({ dataset: { issue: 'noise' } }) } }));
  step('freq bar unclick', () => $('freq').dispatch('click', { target: { closest: () => ({ dataset: { issue: 'noise' } }) } }));
  for (const v of ['all', 'Contested', 'No recorded opposition']) step(`opp ${v}`, () => setSel('f-opp', v));
  step('FI + Contested = 3 sites', () => {
    setCountry('FI'); setSel('f-opp', 'Contested');
    const got = parseInt($('count').textContent, 10);
    const want = DATA.sites.filter(s => s.country === 'FI' && s.opposition_status === 'Contested').length;
    if (want !== 3) errors.push(`data check: FI Contested = ${want}, expected 3`);
    if (got !== 3) throw new Error(`FI + Contested returned ${got} sites, expected 3`);
    setSel('f-opp', 'all'); setCountry('all');
  });
  step('no reality section or stated-issues filter', () => {
    if (/id="reality"|Reality check/.test(require('fs').readFileSync(path.join(ROOT, 'site/index.html'), 'utf8'))) throw new Error('reality section still in index.html');
    if (/Stated issues|reasons unstated/.test(APP)) throw new Error('stale opposition wording in app.js');
  });
  step('matrix tab removed', () => {
    const html = require('fs').readFileSync(path.join(ROOT, 'site/index.html'), 'utf8');
    if (/tab-matrix|id="cooc"|class="tabs"/.test(html)) throw new Error('matrix tab still in index.html');
    if (/cooc\(|renderMatrix|tab-matrix|'\.tab'/.test(APP)) throw new Error('matrix/tab code still in app.js');
  });
  setSel('f-opp', 'all');
  for (const v of ['all', 'Hyperscale (≥100 MW)', 'Large (20–99 MW)', 'Mid (5–19 MW)', 'Sub-5 MW', 'Undisclosed']) step(`scale ${v}`, () => setSel('f-scale', v));
  setSel('f-scale', 'all');
  for (const v of ['Early / Pre-app', 'In Planning / Appeal', 'Approved (not built)', 'Under Construction', 'Refused / Withdrawn', LIVE]) step(`life ${v}`, () => setSel('f-life', v));
  setSel('f-life', 'all');
  for (const p of DATA.countries.map(c => c.code)) step(`country card ${p}`, () => setCountry(p));
  setCountry('all');
  for (const p of ['all', 'grid', 'spain', 'nordic']) step(`preset ${p}`, () => preset(p));
  step('reset button', () => { $('f-reset').dispatch('click'); });
  step('kpi link live', () => $('kpis').dispatch('click', { target: { closest: () => ({ dataset: { life: LIVE }, }) } }));
  step('life-bar seg', () => $('life-bar').dispatch('click', { target: { closest: () => ({ dataset: { life: 'Under Construction' } }) } }));
  step('reset button 2', () => { $('f-reset').dispatch('click'); });

  // drawers: one EU contested site, one GB site, one ops EU, one ops GB, one cluster
  const euSite = DATA.sites.find(s => s.country !== 'GB' && s.opposition_quotes && s.lat != null);
  const gbSite = DATA.sites.find(s => s.country === 'GB' && s.lat != null);
  const euOp = DATA.operational_sites.find(o => o.country !== 'GB' && o.lat != null);
  const gbOp = DATA.operational_sites.find(o => o.country === 'GB' && o.lat != null);
  const cl = DATA.operational_clusters[0];
  step(`drawer EU site ${euSite.site_id}`, () => { fire('click', 'sites', { id: euSite.site_id }); if (!drawerText().includes(euSite.site_name)) throw new Error('EU drawer title missing'); });
  step(`drawer GB site ${gbSite.site_id}`, () => { fire('click', 'sites', { id: gbSite.site_id }); if (!drawerText().includes(gbSite.site_name)) throw new Error('GB drawer title missing'); });
  step(`drawer EU ops ${euOp.id}`, () => fire('click', 'ops', { id: euOp.id }));
  step(`drawer GB ops ${gbOp.id}`, () => fire('click', 'ops', { id: gbOp.id }));
  step(`drawer cluster ${cl.hub}`, () => fire('click', 'clusters', { hub: cl.hub }));
  step('hover sites', () => fire('mousemove', 'sites', { id: euSite.site_id }));
  step('hover ops', () => fire('mousemove', 'ops', { id: gbOp.id }));
  step('hover clusters', () => fire('mousemove', 'clusters', { hub: cl.hub, n: 1, ge5: 1, dn: 1, mw: 1 }));
  // Europe v2: leaderboard -> dossier -> back, scope toggle, GB-only petitions, quote rendering
  for (const c of CORE8) step(`leaderboard row ${c}`, () => {
    $('leader').dispatch('click', { target: { closest: () => ({ dataset: { code: c } }) } });
    if ($('back').hidden) throw new Error('back button not shown in L2');
    if (!$('fiscal').innerHTML.includes('Fiscal benefit') && c !== 'GB') throw new Error(`no fiscal dossier for ${c}`);
    if (c === 'GB' && !$('fiscal').innerHTML.includes('uk-extra')) throw new Error('GB uk-extra block missing');
    if (c === 'GB' && !$('fiscal').innerHTML.includes('VOA business rates')) throw new Error('GB VOA chart missing');
    if (c !== 'GB' && $('fiscal').innerHTML.includes('uk-extra')) throw new Error(`UK-only block leaked into ${c}`);
    if (!$('fiscal').innerHTML.includes('class="explainer"')) throw new Error(`explainer missing in ${c}`);
  });
  step('back to 8 markets', () => { $('back').dispatch('click'); if ($('leader').hidden) throw new Error('leaderboard hidden in L1'); if ($('f-country').value !== 'all') throw new Error('country not reset'); });
  step('economic card L1', () => { if (!$('fiscal').innerHTML.includes('Unified statutory tax model')) throw new Error('benefit note missing'); if (/DC share of national electricity/.test($('fiscal').innerHTML)) throw new Error('DC share bar chart still present'); });
  step('europe ex-UK selection', () => { setCountry('exUK'); if ($('leader').hidden) throw new Error('leaderboard hidden in exUK'); if (!/271 of 435/.test($('count').textContent)) throw new Error(`expected 271 in exUK, got ${$('count').textContent}`); setCountry('all'); });
  step('no UK-only policy-zone or DC-share bars', () => { if (/Policy Zones|zone/i.test($('legend').innerHTML)) throw new Error('zone legend still present'); });
  step('quote drawer EU', () => { const q = DATA.sites.find(s => s.country !== 'GB' && (s.opposition_quotes || []).length); if (!q) return; fire('click', 'sites', { id: q.site_id }); if (!drawerText().includes('lang-tag')) throw new Error('quote tag missing'); });
  step('drawer close', () => fire('click', 'sites', { id: euSite.site_id }));

  // drawer lifecycle: collapsed on load, opens on site click, closes on ×, empty canvas, Back
  const isOpen = () => $('layout').classList.contains('drawer-open') && $('drawer').classList.contains('open');
  step('drawer starts collapsed', () => { $('d-close').dispatch('click'); if (isOpen()) throw new Error('drawer open after close'); });
  step('drawer opens on site click', () => { fire('click', 'sites', { id: euSite.site_id }); if (!isOpen()) throw new Error('drawer did not open on site click'); });
  step('drawer closes on ×', () => { $('d-close').dispatch('click'); if (isOpen()) throw new Error('drawer still open after ×'); });
  step('drawer opens on ops click', () => { fire('click', 'ops', { id: euOp.id }); if (!isOpen()) throw new Error('drawer did not open on ops click'); });
  step('feature click keeps drawer open', () => { fireMapClick([{}]); if (!isOpen()) throw new Error('feature click closed drawer'); });
  step('empty canvas closes drawer', () => { fireMapClick([]); if (isOpen()) throw new Error('empty canvas click did not close drawer'); });
  step('drawer opens on cluster click', () => { fire('click', 'clusters', { hub: cl.hub }); if (!isOpen()) throw new Error('drawer did not open on cluster click'); });
  step('back closes drawer', () => { setCountry('GB'); $('back').dispatch('click'); if (isOpen()) throw new Error('back did not close drawer'); });
  if (MAP.resizes < 5) errors.push(`map.resize called only ${MAP.resizes} times`);
  if (!MAP.flights.some(f => f.bounds && JSON.stringify(f.bounds) === JSON.stringify([[-10.5, 36.2], [29.0, 65.5]]))) errors.push('EU_BOUNDS fitBounds never called');

  // data-shape sanity
  const bad = DATA.sites.filter(s => !['Early / Pre-app', 'In Planning / Appeal', 'Approved (not built)', 'Under Construction', 'Refused / Withdrawn'].includes(s.lifecycle) || !s.scale_tier || !s.outcome_group);
  if (bad.length) errors.push(`${bad.length} sites with non-canonical lifecycle/scale/outcome`);
  finish();
})();

function finish() {
  fs.writeFileSync(path.join(ROOT, "logs/smoke_steps.txt"), log.join("\n") + "\n");
  console.log(log.length ? `${log.length} steps; last: ${log[log.length - 1]}` : "no steps");
  console.log(`errors: ${errors.length}`); errors.forEach(e => console.log('  ERR', e));
  console.log(`dom warnings: ${warnings.length}`); [...new Set(warnings)].slice(0, 20).forEach(w => console.log('  WARN', w));
  process.exit(errors.length || warnings.length ? 1 : 0);
}
