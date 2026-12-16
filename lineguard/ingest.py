"""Read the customer's three files, check them, and join them into one model."""
import csv
import io
import math
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path


from .template import supplier_benchmark, route_benchmark

EPOCH = date(1970, 1, 1)
FILES = {"schedule": "schedule.csv", "equipment": "equipment.csv", "orders": "orders.csv"}
LABELS = {"schedule": "Schedule", "equipment": "Equipment list", "orders": "Purchase orders"}


class InputError(ValueError):
    def __init__(self, errors):
        super().__init__("\n".join(errors))
        self.errors = errors


def to_day(s):
    return (date.fromisoformat(s) - EPOCH).days


def from_day(d):
    return (EPOCH + timedelta(days=int(math.floor(d + 0.5)))).isoformat()


def js_round(x):
    return int(math.floor(x + 0.5))


@dataclass
class Site:
    id: str
    name: str
    location: str
    capacity: float
    milestone: str
    date: int
    vpd: float
    vpd_assumed: bool


@dataclass
class Item:
    id: str
    site: str
    type: str
    rating: str
    supplier: str
    supplier_known: bool
    route: str
    price: float
    delivered: bool
    delivered_day: int | None
    ship: int
    promised: int
    slip_mean: float
    slip_sd: float
    tr_mean: float
    tr_sd: float
    need_by: int
    install: int


@dataclass
class Model:
    as_of: int
    sites: list
    items: list
    template_name: str
    capacity_unit: str
    assumptions: list = field(default_factory=list)

    @staticmethod
    def date_str(d):
        return from_day(d)


def read_inputs(folder):
    folder = Path(folder)
    out = {}
    for key, fname in FILES.items():
        p = folder / fname
        if not p.exists():
            raise InputError([f"{LABELS[key]} file not found: {p}"])
        out[key] = p.read_text(encoding="utf-8-sig")
    return out


def parse_csv(text):
    if not text.strip():
        return []
    rows = list(csv.reader(io.StringIO(text.lstrip("\ufeff")), skipinitialspace=True))
    rows = [r for r in rows if any(c.strip() for c in r)]
    if not rows:
        return []
    head = [h.strip().lower() for h in rows[0]]
    return [{h: (r[i].strip() if i < len(r) else "") for i, h in enumerate(head)} for r in rows[1:]]


def build_model(texts, template, as_of):
    cap_col = template["capacity_column"]
    errors, assumptions = [], []
    tables = {k: parse_csv(texts[k]) for k in FILES}

    def need(key, cols):
        rows = tables[key]
        if not rows:
            errors.append(f"{LABELS[key]} has no rows.")
            return
        for c in cols:
            if c not in rows[0]:
                errors.append(f'{LABELS[key]} is missing the column "{c}".')

    need("schedule", ["site_id", cap_col, "milestone_date"])
    need("equipment", ["item_id", "site_id", "item_type", "supplier"])
    need("orders", ["item_id", "confirmed_ship"])
    if errors:
        raise InputError(errors)

    def day(value, what):
        try:
            return to_day(value)
        except (ValueError, TypeError):
            errors.append(f'{what}: "{value}" is not a date. Write dates as YYYY-MM-DD.')
            return None

    def num(value, what, default=None):
        if value in ("", None) and default is not None:
            return default
        try:
            return float(value)
        except ValueError:
            errors.append(f'{what}: "{value}" is not a number.')
            return None

    today = day(as_of, "As-of date")
    sites = []
    for s in tables["schedule"]:
        cap = num(s[cap_col], f"Site {s['site_id']} column {cap_col}")
        d = day(s["milestone_date"], f"Site {s['site_id']} milestone_date")
        v = num(s.get("value_per_day_usd", ""), f"Site {s['site_id']} value_per_day_usd", default=0.0)
        if cap is None or d is None or v is None:
            continue
        assumed = not v
        vpd = v or js_round(cap * template["value_per_capacity_day_default"])
        if assumed:
            assumptions.append(f"{s['site_id']}: value of a day assumed at ${vpd:,.0f} ({template.get('value_note', 'template default')}).")
        sites.append(Site(s["site_id"], s.get("site_name") or s["site_id"], s.get("location", ""), cap,
                          s.get("milestone") or template["milestone_default"], d, vpd, assumed))
    site_by = {s.id: s for s in sites}
    po_by = {o["item_id"]: o for o in tables["orders"]}

    items, unknown_suppliers = [], set()
    for e in tables["equipment"]:
        iid = e["item_id"]
        site = site_by.get(e["site_id"])
        if not site:
            errors.append(f"Item {iid} points to unknown site {e['site_id']}.")
            continue
        po = po_by.get(iid)
        if not po:
            errors.append(f"Item {iid} has no purchase order.")
            continue
        sup, known = supplier_benchmark(template, e["supplier"])
        if not known:
            unknown_suppliers.add(e["supplier"])
        tr = route_benchmark(template, po.get("route"))
        delivered = po.get("status", "").lower() == "delivered"
        ship_s = po.get("confirmed_ship") or po.get("promised_ship", "")
        ship = day(ship_s, f"Item {iid} confirmed_ship")
        promised = day(po.get("promised_ship") or ship_s, f"Item {iid} promised_ship")
        dd = day(po.get("delivered_date") or as_of, f"Item {iid} delivered_date") if delivered else None
        price = num(po.get("price_usd", ""), f"Item {iid} price_usd", default=0.0)
        if ship is None or promised is None or price is None or (delivered and dd is None):
            continue
        inst = template["install_days"].get(e["item_type"], template["install_days_default"])
        items.append(Item(iid, site.id, e["item_type"], e.get("rating", ""), e["supplier"], known,
                          po.get("route") or "Truck", price, delivered, dd, ship, promised,
                          sup["mean"], sup["sd"], tr["mean"], tr["sd"], site.date - inst, inst))
    if errors:
        raise InputError(errors)
    for s in sorted(unknown_suppliers):
        d = template["supplier_default"]
        assumptions.append(f'Supplier "{s}" is not in the benchmark library; default slip of {d["mean"]} ± {d["sd"]} days used.')
    assumptions.append("Supplier slip and transit ranges are benchmark values until this customer's delivery history is loaded.")
    return Model(today, sites, items, template.get("name", "custom"), template["capacity_unit"], assumptions)
