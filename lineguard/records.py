"""Decision Records: every number comes from the engine. A language model may later rephrase the text,
but it is given only these fields and may not change a number."""
from .ingest import from_day

MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]


def money(x):
    a = abs(x)
    s = f"${a / 1e6:.1f}M" if a >= 1e6 else f"${round(a / 1e3)}K" if a >= 1e3 else f"${round(a)}"
    return ("−" if x < 0 else "") + s


def nice_date(d):
    s = from_day(d)
    return f"{MON[int(s[5:7]) - 1]} {int(s[8:10])}, {s[:4]}"


def _lower(text):
    """Lowercase a type name for a sentence, keeping leading acronyms."""
    return text if text[:2].isupper() else text[0].lower() + text[1:]


def build_records(audit):
    m, out = audit.model, []
    radar_by = {r.item.id: r for r in audit.radar}
    for f in audit.plan:
        main = m.items[f.items[0]]
        site = next(s for s in m.sites if s.id == main.site)
        rad = radar_by[main.id]
        touched = {m.items[k].site for k in f.items}
        effects = [{"site": s.name, "change": round(v, 2)} for s, v in zip(m.sites, f.per_site) if abs(v) > 1000 or s.id in touched]
        alts = [o for o in audit.ranked if o.items[0] == f.items[0] and o.title != f.title][:3]
        if f.rule.get("confidence") == "dates":
            confidence = "Medium-high: the effect depends mostly on dates already confirmed."
        else:
            basis = f"benchmark slip range for {main.supplier}" if main.supplier_known else "a default slip range (supplier not in the benchmark library)"
            confidence = f"Medium: based on {basis}, not this supplier's own delivery history yet."
        late50 = max(0, round(rad.late50))
        out.append({
            "step": f.step,
            "kind": f.kind,
            "title": f.title,
            "item_id": main.id,
            "site_id": site.id,
            "situation": (f"{main.id} ({_lower(main.type)}, {main.rating}) at {site.name} has a {round(rad.prob_late * 100)}% chance of "
                          f"missing its need-by date of {nice_date(main.need_by)}, by about {late50} days at P50. It holds up the "
                          f"{site.capacity:g} {m.capacity_unit} {site.milestone.lower()} planned for {nice_date(site.date)}, where a day of delay costs about {money(site.vpd)}."),
            "choice": f"{f.title}. {f.note}".strip(),
            "cost": f.cost,
            "removed": round(f.removed, 2),
            "rvd": round(f.rvd, 3),
            "effect_by_site": effects,
            "options_considered": [{"kind": o.kind, "cost": o.cost, "removed": round(o.removed, 2), "rvd": round(o.rvd, 3)} for o in alts],
            "confidence": confidence,
            "what_would_change_it": f.rule.get("change_if", ""),
            "basis": f"Averages over {audit.runs:,} scenarios. Step {f.step} is valued after steps 1 to {f.step - 1} are in place." if f.step > 1
                     else f"Averages over {audit.runs:,} scenarios, against the no-action baseline.",
        })
    return out
