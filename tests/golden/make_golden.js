// node tests/golden/make_golden.js  -> writes demo_sample.json
const fs = require('fs'), path = require('path');
const E = require('./demo_engine.js');
const dir = path.join(__dirname, '..', '..', 'sample_data');
const texts = { schedule: fs.readFileSync(path.join(dir, 'schedule.csv'), 'utf8'), equipment: fs.readFileSync(path.join(dir, 'equipment.csv'), 'utf8'), orders: fs.readFileSync(path.join(dir, 'orders.csv'), 'utf8') };
const a = E.runAudit(E.buildModel(texts), 7);
const out = {
  seed: 7, runs: a.runs, total_before: a.base.total, total_after: a.after.total,
  sites: a.siteRows.map(s => ({ id: s.site.id, exposure: s.exposure, p50: s.p50, p80: s.p80, prob_late: s.probLate, setter: s.setter && s.setter.item.id, setter_share: s.setter && s.setter.share })),
  radar: a.radar.map(r => ({ id: r.item.id, prob_late: r.probLate, late50: r.late50, late80: r.late80, marginal: r.marginal })),
  ranked: a.ranked.map(o => ({ kind: o.kind, title: o.title, cost: o.cost, removed: o.removed, rvd: o.rvd })),
  plan: a.plan.map(p => ({ kind: p.kind, title: p.title, cost: p.cost, removed: p.removed, rvd: p.rvd, per_site: p.perSite }))
};
fs.writeFileSync(path.join(__dirname, 'demo_sample.json'), JSON.stringify(out, null, 1));
console.log('before', Math.round(out.total_before), 'after', Math.round(out.total_after), 'options', out.ranked.length, 'plan', out.plan.map(p => p.kind + ' ' + p.rvd.toFixed(1)).join(' | '));
