"""Turn the template's fix catalogue into concrete options for this portfolio."""
from dataclasses import dataclass, field

from .ingest import js_round


@dataclass
class Fix:
    kind: str
    title: str
    note: str
    items: list          # item indices; the first is the item the fix is for
    cost: float
    apply: object        # function(states) -> None, edits a copy of the states
    rule: dict = field(repr=False, default_factory=dict)


def _n(x):
    return int(x) if float(x).is_integer() else x


def _fmt(text, **kw):
    return text.format(**{k: _n(v) if isinstance(v, (int, float)) else v for k, v in kw.items()})


def _applies(rule, it):
    w = rule.get("when", {})
    if "types" in w and it.type not in w["types"]:
        return False
    if "min_transit_mean" in w and not it.tr_mean >= w["min_transit_mean"]:
        return False
    if "min_slip_mean" in w and not it.slip_mean >= w["min_slip_mean"]:
        return False
    if "by_type" in rule["cost"] and not rule["cost"]["by_type"].get(it.type):
        return False
    return True


def _cost(rule, it, site):
    c = rule["cost"]
    if "fixed" in c:
        return c["fixed"]
    if "per_capacity" in c:
        return js_round(site.capacity * c["per_capacity"])
    if "pct_price" in c:
        return js_round(it.price * c["pct_price"])
    return c["by_type"][it.type]


def _effect(rule, i, it, today):
    e = rule["effect"]

    def apply(st):
        s = st[i]
        if "cap_late" in e:
            s["cap_late"] = e["cap_late"]
        if "transit" in e:
            s["tr_mean"], s["tr_sd"] = e["transit"]["mean"], e["transit"]["sd"]
        if "slip_scale" in e:
            s["slip_mean"], s["slip_sd"] = it.slip_mean * e["slip_scale"]["mean"], it.slip_sd * e["slip_scale"]["sd"]
        if "fixed_lead" in e:
            fl = e["fixed_lead"]
            s["fixed_day"] = today + fl["by_type"][it.type] + (it.tr_mean if fl.get("add_transit") else 0)
            s["fixed_sd"] = fl["sd"]
        if "need_shift" in e:
            s["need_shift"] = e["need_shift"]
    return apply


def _lead_days(rule, it):
    fl = rule.get("effect", {}).get("fixed_lead")
    if not fl or it.type not in fl["by_type"]:
        return 0
    return fl["by_type"][it.type] + (it.tr_mean if fl.get("add_transit") else 0)


def build_fixes(model, template, base):
    items, today = model.items, model.as_of
    site_by = {s.id: s for s in model.sites}
    rules = [r for r in template["fixes"] if "transfer" not in r]
    transfer_rules = [r for r in template["fixes"] if "transfer" in r]
    fixes = []

    for i, it in enumerate(items):
        if it.delivered:
            continue
        site = site_by[it.site]
        for rule in rules:
            if not _applies(rule, it):
                continue
            kw = dict(item_id=it.id, item_type=it.type, site_name=site.name, transit_mean=it.tr_mean, lead_days=_lead_days(rule, it))
            fixes.append(Fix(rule["kind"], _fmt(rule["title"], **kw), _fmt(rule.get("note", ""), **kw), [i],
                             _cost(rule, it, site), _effect(rule, i, it, today), rule))
            if rule.get("exclusive"):
                break

    mean_arr = base.item_late.mean(axis=1) + [it.need_by for it in items]
    for rule in transfer_rules:
        tr = rule["transfer"]
        for d, don in enumerate(items):
            for r, rec in enumerate(items):
                if d == r or don.site == rec.site or don.type != rec.type or don.rating != rec.rating:
                    continue
                if don.type in tr.get("exclude_types", []):
                    continue
                if not mean_arr[d] < mean_arr[r] - tr["min_gap_days"]:
                    continue
                if rec.delivered:
                    continue
                kw = dict(item_id=rec.id, item_type=rec.type, site_name=site_by[rec.site].name,
                          donor_id=don.id, donor_site=site_by[don.site].name, transit_mean=rec.tr_mean, lead_days=0)
                fixes.append(Fix(rule["kind"], _fmt(rule["title"], **kw), _fmt(rule.get("note", ""), **kw), [r, d],
                                 rule["cost"]["fixed"], _transfer(d, r, don, tr, today), rule))
    return fixes


def _transfer(d, r, don, tr, today):
    def apply(st):
        don_state, rec_state = dict(st[d]), dict(st[r])
        if don.delivered:
            st[r]["fixed_day"] = max(today + tr["delivered_lead_days"], 0)
            st[r]["fixed_sd"] = tr["delivered_sd"]
        else:
            st[r]["borrow"] = (d, don_state, tr["extra_days"])
        st[d]["borrow"] = (r, rec_state, 0)
    return apply
