"""Industry templates: everything specific to one industry lives in a JSON file, not in the core."""
import json
from pathlib import Path

TEMPLATE_DIR = Path(__file__).resolve().parent.parent / "templates"
REQUIRED = ["capacity_column", "capacity_unit", "milestone_default", "value_per_capacity_day_default",
            "install_days", "install_days_default", "suppliers", "supplier_default", "routes", "route_default", "fixes"]
EFFECTS = {"cap_late", "transit", "slip_scale", "fixed_lead", "need_shift"}


class TemplateError(ValueError):
    pass


def load_template(name_or_path):
    p = Path(name_or_path)
    if not p.suffix:
        p = TEMPLATE_DIR / f"{name_or_path}.json"
    t = json.loads(p.read_text())
    validate(t)
    return t


def validate(t):
    missing = [k for k in REQUIRED if k not in t]
    if missing:
        raise TemplateError("Template is missing: " + ", ".join(missing))
    for f in t["fixes"]:
        for k in ("kind", "title", "cost"):
            if k not in f:
                raise TemplateError(f"Fix rule {f.get('kind', '?')} is missing {k}")
        if "transfer" not in f:
            unknown = set(f.get("effect", {})) - EFFECTS
            if not f.get("effect") or unknown:
                raise TemplateError(f"Fix rule {f['kind']} has no known effect {sorted(unknown)}")


def supplier_benchmark(t, supplier):
    s = t["suppliers"].get(supplier)
    return (s or t["supplier_default"]), s is not None


def route_benchmark(t, route):
    r = (route or "").lower()
    for rule in t["routes"]:
        if rule["match"] in r:
            return rule
    return t["route_default"]
