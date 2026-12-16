"""Rank fixes by exposure removed per dollar (RVD) across all sites, and build the greedy plan."""
from dataclasses import dataclass

from .engine import copy_states


@dataclass
class Option:
    kind: str
    title: str
    note: str
    items: list
    cost: float
    removed: float
    per_site: list
    rvd: float
    rule: dict
    step: int | None = None


def _evaluate(engine, states, fix):
    st = copy_states(states)
    fix.apply(st)
    return engine.simulate(st), st


def rank_fixes(engine, states0, base, fixes):
    """Every fix valued alone against the no-action baseline."""
    out = []
    for f in fixes:
        sim, _ = _evaluate(engine, states0, f)
        removed = base.total - sim.total
        out.append(Option(f.kind, f.title, f.note, f.items, f.cost, removed,
                          list(base.exposure - sim.exposure), removed / f.cost if f.cost > 0 else 0.0, f.rule))
    out.sort(key=lambda o: -o.rvd)
    return out


def greedy_plan(engine, states0, base, fixes, max_steps=6):
    """Pick the best fix, apply it, re-rank the rest against the new state; stop when RVD <= 1."""
    states, cur, plan, used, touched = states0, base, [], set(), set()
    for k in range(max_steps):
        best = None
        for fi, f in enumerate(fixes):
            if fi in used or any(x in touched for x in f.items):
                continue
            sim, st = _evaluate(engine, states, f)
            removed = cur.total - sim.total
            rvd = removed / f.cost
            if best is None or rvd > best[4]:
                best = (fi, f, sim, st, rvd, removed)
        if best is None or best[4] <= 1:
            break
        fi, f, sim, st, rvd, removed = best
        plan.append(Option(f.kind, f.title, f.note, f.items, f.cost, removed, list(cur.exposure - sim.exposure), rvd, f.rule, step=k + 1))
        used.add(fi)
        touched.update(f.items)
        states, cur = st, sim
    return plan, cur
