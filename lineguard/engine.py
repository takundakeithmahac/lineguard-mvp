"""Predict arrivals, simulate milestones, price exposure, and build the radar.

E_s = V_s * mean over scenarios of max over critical items (A_i - N_i)+
Every option is evaluated on the same random draws (common random numbers).
"""
import math
from dataclasses import dataclass, field

import numpy as np

RUNS = 4000
M32 = np.uint64(0xFFFFFFFF)


def mulberry32(seed, count):
    """Vectorised mulberry32, bit-identical to the JavaScript demo's random stream."""
    k = np.arange(1, count + 1, dtype=np.uint64)
    a = (np.uint64(seed & 0xFFFFFFFF) + k * np.uint64(0x6D2B79F5)) & M32

    def imul(x, y):
        return (x * y) & M32

    t = imul(a ^ (a >> np.uint64(15)), np.uint64(1) | a)
    t = ((t + imul(t ^ (t >> np.uint64(7)), np.uint64(61) | t)) & M32) ^ t
    return ((t ^ (t >> np.uint64(14))) & M32).astype(np.float64) / 4294967296.0


def make_noise(n_items, runs, seed):
    """Standard normal pairs, shape (items, runs, 2), via Box-Muller as in the demo."""
    u = mulberry32(seed, n_items * runs * 2)
    u1, v = np.maximum(1e-12, u[0::2]), u[1::2]
    r = np.sqrt(-2.0 * np.log(u1))
    z = np.empty(n_items * runs * 2)
    z[0::2] = r * np.cos(2 * math.pi * v)
    z[1::2] = r * np.sin(2 * math.pi * v)
    return z.reshape(n_items, runs, 2)


def base_state(it):
    return {"slip_mean": it.slip_mean, "slip_sd": it.slip_sd, "tr_mean": it.tr_mean, "tr_sd": it.tr_sd,
            "cap_late": None, "need_shift": 0, "fixed_day": None, "fixed_sd": 0, "borrow": None}


def copy_states(states):
    return [dict(s) for s in states]


@dataclass
class Sim:
    slip: np.ndarray       # (sites, runs) days late of each site's milestone
    item_late: np.ndarray  # (items, runs) days each item misses its need-by date
    exposure: np.ndarray   # (sites,) expected dollars
    total: float


class Engine:
    def __init__(self, model, runs=RUNS, seed=7):
        self.model, self.runs, self.seed = model, runs, seed
        self.z = make_noise(max(1, len(model.items)), runs, seed)
        self.site_idx = {s.id: i for i, s in enumerate(model.sites)}
        self.vpd = np.array([s.vpd for s in model.sites], dtype=float)

    def arrival(self, i, st):
        if st["borrow"] is not None:
            j, st2, extra = st["borrow"]
            return self.arrival(j, st2) + extra
        if st["fixed_day"] is not None:
            return st["fixed_day"] + st["fixed_sd"] * self.z[i, :, 0]
        it = self.model.items[i]
        if it.delivered:
            return np.full(self.runs, float(it.delivered_day))
        slip = np.maximum(-5.0, st["slip_mean"] + st["slip_sd"] * self.z[i, :, 0])
        tr = np.maximum(2.0 if it.tr_mean > 0 else 0.0, st["tr_mean"] + st["tr_sd"] * self.z[i, :, 1])
        return np.maximum(float(self.model.as_of), it.ship + slip + tr)

    def simulate(self, states):
        items, R = self.model.items, self.runs
        slip = np.zeros((len(self.model.sites), R))
        late_all = np.empty((len(items), R))
        for i, it in enumerate(items):
            st = states[i]
            late = self.arrival(i, st) - (it.need_by + st["need_shift"])
            if st["cap_late"] is not None:
                late = np.minimum(late, st["cap_late"])
            late_all[i] = late
            si = self.site_idx[it.site]
            np.maximum(slip[si], late, out=slip[si])
        exposure = self.vpd * slip.sum(axis=1) / R
        return Sim(slip, late_all, exposure, float(exposure.sum()))


def pct(arr, p):
    a = np.sort(arr)
    return float(a[min(len(a) - 1, int(math.floor(p * len(a))))])


@dataclass
class Setter:
    item: object
    share: float


@dataclass
class SiteRow:
    site: object
    p20: float
    p50: float
    p80: float
    prob_late: float
    exposure: float
    setter: Setter | None


@dataclass
class RadarRow:
    item: object
    index: int
    prob_late: float
    late50: float
    late80: float
    marginal: float
    arrival_p10: float
    arrival_p50: float
    arrival_p90: float


@dataclass
class Audit:
    model: object
    template: dict
    seed: int
    runs: int
    base: Sim
    after: Sim
    site_rows: list
    radar: list
    ranked: list
    plan: list
    records: list = field(default_factory=list)


def site_rows(engine, base):
    m, rows = engine.model, []
    for si, s in enumerate(m.sites):
        sl = base.slip[si]
        late_runs = sl > 0
        n_late = int(late_runs.sum())
        idx = [i for i, it in enumerate(m.items) if it.site == s.id]
        setter = None
        if n_late and idx:
            winners = np.argmax(base.item_late[idx][:, late_runs], axis=0)
            counts = np.bincount(winners, minlength=len(idx))
            k = int(np.argmax(counts))
            setter = Setter(m.items[idx[k]], counts[k] / n_late)
        rows.append(SiteRow(s, pct(sl, 0.2), pct(sl, 0.5), pct(sl, 0.8), n_late / engine.runs, float(base.exposure[si]), setter))
    return rows


def radar(engine, states0, base):
    rows = []
    for i, it in enumerate(engine.model.items):
        late = base.item_late[i]
        st = copy_states(states0)
        st[i]["cap_late"] = 0
        marginal = base.total - engine.simulate(st).total
        arr = late + it.need_by
        rows.append(RadarRow(it, i, int((late > 0).sum()) / engine.runs, pct(late, 0.5), pct(late, 0.8), marginal,
                             pct(arr, 0.1), pct(arr, 0.5), pct(arr, 0.9)))
    rows.sort(key=lambda r: (-r.marginal, -r.prob_late))
    return rows


def run_audit(model, template, seed=7, runs=RUNS, max_steps=6):
    from .fixes import build_fixes
    from .rank import rank_fixes, greedy_plan
    from .records import build_records

    eng = Engine(model, runs=runs, seed=seed)
    states0 = [base_state(it) for it in model.items]
    base = eng.simulate(states0)
    fixes = build_fixes(model, template, base)
    ranked = rank_fixes(eng, states0, base, fixes)
    plan, after = greedy_plan(eng, states0, base, fixes, max_steps=max_steps)
    a = Audit(model, template, seed, runs, base, after, site_rows(eng, base), radar(eng, states0, base), ranked, plan)
    a.records = build_records(a)
    return a
