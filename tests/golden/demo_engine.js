// Verbatim copy of the engine from the "LineGuard Risk Audit" demo artifact.
// Used only to produce golden numbers that the Python engine must reproduce.
(function (root) {
'use strict';

const TODAY = '2026-11-02';
const SAMPLE = null; // sample data is read from ../../sample_data by make_golden.js

const INSTALL_DAYS = {
  'Power transformer': 70, 'MV switchgear': 49, 'LV switchgear': 35, 'Generator': 35,
  'Chiller': 42, 'UPS': 28, 'Utility interconnection': 0
};
const SUPPLIERS = {
  'Kessler Transformers': { mean: 28, sd: 24 },
  'Northfield Electric': { mean: 18, sd: 14 },
  'Harlow Controls': { mean: 6, sd: 8 },
  'Apex Power Systems': { mean: 8, sd: 9 },
  'Polar Cooling': { mean: 12, sd: 10 },
  'Vertex UPS': { mean: 4, sd: 6 },
  'Midstate Utility': { mean: 0, sd: 18 }
};
const DEFAULT_SUPPLIER = { mean: 14, sd: 14 };
function routeTransit(route) {
  const r = (route || '').toLowerCase();
  if (r.includes('durban')) return { mean: 62, sd: 14 };
  if (r.includes('ocean')) return { mean: 38, sd: 8 };
  if (r.includes('utility')) return { mean: 0, sd: 0 };
  return { mean: 5, sd: 2 };
}
const AIR_COST = { 'MV switchgear': 240000, 'LV switchgear': 70000, 'UPS': 45000, 'Chiller': 160000 };

const DAY = 864e5;
const toDay = s => Math.round(Date.parse(s + 'T00:00:00Z') / DAY);
const fromDay = d => new Date(d * DAY).toISOString().slice(0, 10);

function parseCSV(text) {
  const rows = []; let row = [], cell = '', q = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (q) { if (c === '"') { if (text[i + 1] === '"') { cell += '"'; i++; } else q = false; } else cell += c; }
    else if (c === '"') q = true;
    else if (c === ',') { row.push(cell); cell = ''; }
    else if (c === '\n' || c === '\r') { if (c === '\r' && text[i + 1] === '\n') i++; row.push(cell); rows.push(row); row = []; cell = ''; }
    else cell += c;
  }
  if (cell !== '' || row.length) { row.push(cell); rows.push(row); }
  const clean = rows.filter(r => r.some(x => x.trim() !== ''));
  const head = clean.shift().map(h => h.trim().toLowerCase());
  return clean.map(r => Object.fromEntries(head.map((h, i) => [h, (r[i] || '').trim()])));
}

function mulberry32(a) { return function () { a |= 0; a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }

function buildModel(texts) {
  const sched = parseCSV(texts.schedule), equip = parseCSV(texts.equipment), orders = parseCSV(texts.orders);
  const errors = [];
  const today = toDay(TODAY);
  const sites = sched.map(s => {
    const mw = +s.mw;
    const vpd = +s.value_per_day_usd || Math.round(mw * 7890);
    return { id: s.site_id, name: s.site_name || s.site_id, location: s.location || '', mw, milestone: s.milestone || 'Energization', date: toDay(s.milestone_date), vpd, vpdAssumed: !s.value_per_day_usd };
  });
  const siteById = Object.fromEntries(sites.map(s => [s.id, s]));
  const poById = Object.fromEntries(orders.map(o => [o.item_id, o]));
  const items = [];
  equip.forEach(e => {
    const site = siteById[e.site_id];
    const po = poById[e.item_id];
    const sup = SUPPLIERS[e.supplier] || DEFAULT_SUPPLIER;
    const tr = routeTransit(po.route);
    const delivered = (po.status || '').toLowerCase() === 'delivered';
    const inst = INSTALL_DAYS[e.item_type] ?? 35;
    items.push({
      id: e.item_id, site: e.site_id, type: e.item_type, rating: e.rating || '', supplier: e.supplier, supplierKnown: !!SUPPLIERS[e.supplier],
      route: po.route || 'Truck', price: +po.price_usd || 0, delivered,
      ship: toDay(po.confirmed_ship || po.promised_ship), promised: toDay(po.promised_ship || po.confirmed_ship),
      deliveredDay: delivered ? toDay(po.delivered_date || TODAY) : null,
      slipMean: sup.mean, slipSd: sup.sd, trMean: tr.mean, trSd: tr.sd,
      needBy: site.date - inst, install: inst
    });
  });
  return { today, sites, items, errors };
}

const RUNS = 4000;
function makeNoise(n, seed) {
  const rnd = mulberry32(seed); const z = new Float64Array(n * RUNS * 2);
  for (let i = 0; i < z.length; i += 2) { const u = Math.max(1e-12, rnd()), v = rnd(); const r = Math.sqrt(-2 * Math.log(u)); z[i] = r * Math.cos(2 * Math.PI * v); z[i + 1] = r * Math.sin(2 * Math.PI * v); }
  return z;
}
function arrival(it, st, z, idx, r, model) {
  if (st.borrowFrom) { const d = st.borrowFrom; return arrival(d.item, d.state, z, d.idx, r, model) + (st.borrowExtra || 0); }
  if (st.fixedDay != null) return st.fixedDay + (st.fixedSd || 0) * z[(idx * RUNS + r) * 2];
  if (it.delivered) return it.deliveredDay;
  const zs = z[(idx * RUNS + r) * 2], zt = z[(idx * RUNS + r) * 2 + 1];
  const slip = Math.max(-5, st.slipMean + st.slipSd * zs);
  const tr = Math.max(it.trMean > 0 ? 2 : 0, st.trMean + st.trSd * zt);
  return Math.max(model.today, it.ship + slip + tr);
}
function baseState(it) { return { slipMean: it.slipMean, slipSd: it.slipSd, trMean: it.trMean, trSd: it.trSd, capLate: null, needShift: 0 }; }

function simulate(model, z, states) {
  const { sites, items } = model; const S = sites.length;
  const siteIdx = Object.fromEntries(sites.map((s, i) => [s.id, i]));
  const slip = new Float64Array(S * RUNS);
  const itemLate = new Float64Array(items.length * RUNS);
  for (let i = 0; i < items.length; i++) {
    const it = items[i], st = states[i], si = siteIdx[it.site];
    for (let r = 0; r < RUNS; r++) {
      let late = arrival(it, st, z, i, r, model) - (it.needBy + st.needShift);
      if (st.capLate != null && late > st.capLate) late = st.capLate;
      itemLate[i * RUNS + r] = late;
      if (late > slip[si * RUNS + r]) slip[si * RUNS + r] = late;
    }
  }
  const exposure = sites.map((s, si) => { let t = 0; for (let r = 0; r < RUNS; r++) t += slip[si * RUNS + r]; return s.vpd * t / RUNS; });
  return { slip, itemLate, exposure, total: exposure.reduce((a, b) => a + b, 0) };
}
function pct(arr, off, n, p) { const a = Array.from(arr.subarray(off, off + n)).sort((x, y) => x - y); return a[Math.min(n - 1, Math.floor(p * n))]; }

function buildFixes(model, base) {
  const { items, sites } = model; const fixes = [];
  const siteById = Object.fromEntries(sites.map(s => [s.id, s]));
  const meanArr = items.map((it, i) => { let t = 0; for (let r = 0; r < RUNS; r++) t += base.itemLate[i * RUNS + r]; return t / RUNS + it.needBy; });
  items.forEach((it, i) => {
    if (it.delivered) return;
    const site = siteById[it.site];
    if (it.type === 'Utility interconnection') {
      fixes.push({ kind: 'Temporary power', title: 'Rent temporary generation to energize ' + site.name + ' before the utility feed', items: [i], cost: Math.round(site.mw * 45000),
        apply: st => { st[i].capLate = 28; } });
      return;
    }
    if (it.trMean >= 20 && AIR_COST[it.type]) fixes.push({ kind: 'Air freight', title: 'Air-freight ' + it.id + ' (' + it.type + ')', items: [i], cost: AIR_COST[it.type],
      apply: st => { st[i].trMean = 7; st[i].trSd = 2; } });
    if (it.slipMean >= 10) fixes.push({ kind: 'Factory expedite', title: 'Pay to expedite ' + it.id + ' at the factory', items: [i], cost: Math.round(it.price * 0.08),
      apply: st => { st[i].slipMean = it.slipMean * 0.5; st[i].slipSd = it.slipSd * 0.7; } });
    if (it.type === 'MV switchgear' || it.type === 'Power transformer') {
      const lead = it.type === 'MV switchgear' ? 90 : 150;
      fixes.push({ kind: 'Broker unit', title: 'Buy an in-stock or refurbished unit to replace ' + it.id, items: [i], cost: Math.round(it.price * 0.45),
        apply: st => { st[i].fixedDay = model.today + lead + it.trMean; st[i].fixedSd = 12; } });
      fixes.push({ kind: 'Resequence', title: 'Resequence commissioning to need ' + it.id + ' 14 days later', items: [i], cost: 250000,
        apply: st => { st[i].needShift = 14; } });
    }
  });
  items.forEach((don, d) => items.forEach((rec, r) => {
    if (d === r || don.site === rec.site || don.type !== rec.type || don.rating !== rec.rating) return;
    if (don.type === 'Utility interconnection') return;
    if (!(meanArr[d] < meanArr[r] - 14)) return;
    if (rec.delivered) return;
    const recSite = siteById[rec.site], donSite = siteById[don.site];
    fixes.push({ kind: 'Transfer', title: 'Move ' + don.id + ' from ' + donSite.name + ' to ' + recSite.name + '; ' + donSite.name + ' takes ' + rec.id + "'s shipment", items: [r, d], cost: 85000,
      apply: (st, z) => {
        const donState = Object.assign({}, st[d]), recState = Object.assign({}, st[r]);
        if (don.delivered) { st[r].fixedDay = Math.max(model.today + 21, 0); st[r].fixedSd = 3; }
        else { st[r].borrowFrom = { item: don, state: donState, idx: d }; st[r].borrowExtra = 7; }
        st[d].borrowFrom = { item: rec, state: recState, idx: r }; st[d].borrowExtra = 0;
      } });
  }));
  return fixes;
}

function evalFix(model, z, states, fix) {
  const st = states.map(s => Object.assign({}, s));
  fix.apply(st, z);
  return { sim: simulate(model, z, st), states: st };
}

function runAudit(model, seed) {
  const z = makeNoise(model.items.length, seed || 7);
  const states0 = model.items.map(baseState);
  const base = simulate(model, z, states0);
  const { sites, items } = model;
  const siteRows = sites.map((s, si) => {
    const p50 = pct(base.slip, si * RUNS, RUNS, 0.5), p80 = pct(base.slip, si * RUNS, RUNS, 0.8);
    let lateRuns = 0; for (let r = 0; r < RUNS; r++) if (base.slip[si * RUNS + r] > 0) lateRuns++;
    const counts = {};
    for (let r = 0; r < RUNS; r++) { if (base.slip[si * RUNS + r] <= 0) continue; let best = -1, bl = -1e9; items.forEach((it, i) => { if (it.site !== s.id) return; const l = base.itemLate[i * RUNS + r]; if (l > bl) { bl = l; best = i; } }); counts[best] = (counts[best] || 0) + 1; }
    const setter = Object.entries(counts).sort((a, b) => b[1] - a[1])[0];
    return { site: s, p50, p80, probLate: lateRuns / RUNS, exposure: base.exposure[si], setter: setter ? { item: items[+setter[0]], share: setter[1] / Math.max(1, lateRuns) } : null };
  });
  const radar = items.map((it, i) => {
    let late = 0; for (let r = 0; r < RUNS; r++) if (base.itemLate[i * RUNS + r] > 0) late++;
    const st = states0.map(s => Object.assign({}, s)); st[i].capLate = 0;
    const sim = simulate(model, z, st);
    const marginal = base.total - sim.total;
    const arr50 = pct(base.itemLate, i * RUNS, RUNS, 0.5), arr80 = pct(base.itemLate, i * RUNS, RUNS, 0.8);
    return { item: it, probLate: late / RUNS, late50: arr50, late80: arr80, marginal, needBy: it.needBy };
  }).sort((a, b) => b.marginal - a.marginal || b.probLate - a.probLate);
  const fixes = buildFixes(model, base);
  const ranked = fixes.map(f => {
    const { sim } = evalFix(model, z, states0, f);
    const removed = base.total - sim.total;
    const perSite = sites.map((s, si) => base.exposure[si] - sim.exposure[si]);
    return Object.assign({}, f, { removed, perSite, rvd: f.cost > 0 ? removed / f.cost : 0 });
  }).sort((a, b) => b.rvd - a.rvd);
  let states = states0, cur = base; const plan = []; const used = new Set();
  for (let k = 0; k < 6; k++) {
    let best = null;
    fixes.forEach((f, fi) => {
      if (used.has(fi) || f.items.some(x => plan.some(p => p.items.includes(x)))) return;
      const { sim, states: st } = evalFix(model, z, states, f);
      const removed = cur.total - sim.total; const rvd = removed / f.cost;
      if (!best || rvd > best.rvd) best = { f, fi, sim, st, removed, rvd };
    });
    if (!best || best.rvd <= 1) break;
    plan.push(Object.assign({}, best.f, { removed: best.removed, rvd: best.rvd, perSite: sites.map((s, si) => cur.exposure[si] - best.sim.exposure[si]) }));
    used.add(best.fi); states = best.st; cur = best.sim;
  }
  return { model, base, siteRows, radar, ranked, plan, after: cur, runs: RUNS };
}

module.exports = { buildModel, runAudit };
})(this);
