"""Audit outputs: JSON for the web page, an Excel workbook and a PDF report. All numbers come from the engine."""
import json

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter, landscape
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

from .ingest import from_day
from .records import money, nice_date

METHOD = [
    "Expected exposure at a site = value of a day x average over scenarios of the latest critical item's days past its need-by date. Only the latest item sets the date.",
    "Arrival = confirmed ship date + supplier slip + transit by route, sampled in {runs:,} scenarios with the same random draws for every option, so options are compared fairly.",
    "Need-by = milestone date minus install, test and commissioning days for the item type.",
    "Dollars at risk for an item = exposure removed if that item alone arrived on time.",
    "Ranking: exposure removed across all sites / cost (RVD). Each plan step is re-ranked after the one before; recommended only while RVD > 1.",
    "Dollar figures are expected values, not certainties. Fix effects are estimates and must be confirmed with quotes before money is spent.",
]


def status(audit, r):
    setters = {s.setter.item.id for s in audit.site_rows if s.setter}
    site_exp = {s.site.id: s.exposure for s in audit.site_rows}
    if r.item.id in setters:
        return "Sets the date"
    if r.prob_late >= 0.5 and r.marginal < 0.03 * (site_exp.get(r.item.site) or 1):
        return "Late, not costly"
    if r.item.delivered:
        return "Delivered"
    return ""


def summary(audit):
    cost = sum(p.cost for p in audit.plan)
    removed = audit.base.total - audit.after.total
    return {"as_of": from_day(audit.model.as_of), "runs": audit.runs, "seed": audit.seed, "template": audit.model.template_name,
            "total_before": audit.base.total, "total_after": audit.after.total, "plan_cost": cost, "plan_steps": len(audit.plan),
            "removed_per_dollar": removed / cost if cost else 0.0}


def histogram(slip, bins=24):
    """Counts of days of slip in equal bins from 0 to a week-rounded maximum."""
    top = max(7, int(-(-float(slip.max()) // 7) * 7)) if len(slip) else 7
    counts = [0] * bins
    for v in slip:
        counts[min(bins - 1, int(v / top * bins))] += 1
    return {"max_days": top, "counts": counts}


def to_dict(audit, fictional=False):
    m = audit.model
    site_name = {s.id: s.name for s in m.sites}
    return {
        "fictional": fictional,
        "summary": summary(audit),
        "sites": [{"id": r.site.id, "name": r.site.name, "location": r.site.location, "capacity": r.site.capacity, "unit": m.capacity_unit,
                   "milestone": r.site.milestone, "milestone_date": from_day(r.site.date), "value_per_day": r.site.vpd,
                   "value_assumed": r.site.vpd_assumed, "expected_exposure": r.exposure, "prob_late": r.prob_late,
                   "slip_p50": r.p50, "slip_p80": r.p80, "date_setter": r.setter.item.id if r.setter else None,
                   "setter_share": r.setter.share if r.setter else None, "setter_type": r.setter.item.type if r.setter else None,
                   "histogram": histogram(audit.base.slip[i])} for i, r in enumerate(audit.site_rows)],
        "radar": [{"item_id": r.item.id, "site_id": r.item.site, "site": site_name[r.item.site], "delivered": r.item.delivered, "type": r.item.type, "rating": r.item.rating,
                   "supplier": r.item.supplier, "need_by": from_day(r.item.need_by), "prob_late": r.prob_late,
                   "late_p50": max(0, r.late50), "late_p80": max(0, r.late80), "dollars_at_risk": r.marginal,
                   "status": status(audit, r)} for r in audit.radar],
        "plan": [{"step": p.step, "kind": p.kind, "title": p.title, "cost": p.cost, "removed": p.removed, "rvd": p.rvd,
                  "per_site": dict(zip([s.name for s in m.sites], p.per_site))} for p in audit.plan],
        "options": [{"kind": o.kind, "title": o.title, "cost": o.cost, "removed": o.removed, "rvd": o.rvd,
                     "verdict": "Worth it" if o.rvd > 1 else "Not worth it"} for o in audit.ranked],
        "decision_records": audit.records,
        "assumptions": m.assumptions,
    }


def write_json(audit, path, fictional=False):
    path.write_text(json.dumps(to_dict(audit, fictional), indent=1, default=float))


# ---------- Excel ----------
HEAD = Font(bold=True, color="FFFFFF")
FILL = PatternFill("solid", fgColor="14202E")
USD = '"$"#,##0'


def _sheet(wb, title, headers, rows, money_cols=(), pct_cols=(), widths=None):
    ws = wb.create_sheet(title)
    ws.append(headers)
    for c in ws[1]:
        c.font, c.fill = HEAD, FILL
    for r in rows:
        ws.append(r)
    for col in money_cols:
        for c in ws[col][1:]:
            c.number_format = USD
    for col in pct_cols:
        for c in ws[col][1:]:
            c.number_format = "0%"
    for i, w in enumerate(widths or [], 1):
        ws.column_dimensions[chr(64 + i)].width = w
    ws.freeze_panes = "A2"
    return ws


def write_excel(audit, path, fictional=False):
    d = to_dict(audit, fictional)
    s = d["summary"]
    wb = Workbook()
    wb.remove(wb.active)
    ws = _sheet(wb, "Summary", ["Measure", "Value"], [
        ["Expected exposure today (USD)", s["total_before"]],
        ["Exposure after the recovery plan (USD)", s["total_after"]],
        ["Plan cost (USD)", s["plan_cost"]],
        ["Exposure removed per dollar", round(s["removed_per_dollar"], 2)],
        ["Plan steps", s["plan_steps"]],
        ["As of", s["as_of"]],
        ["Scenarios", s["runs"]],
        ["Data", "Fictional sample data" if fictional else "Customer data"],
    ], widths=[42, 22])
    for c in ws["B"][1:4]:
        c.number_format = USD
    _sheet(wb, "Sites", ["Site", "Location", "Capacity", "Milestone", "Date", "Value of a day", "Value assumed?", "Expected exposure",
                         "Chance of slipping", "Slip P50 (d)", "Slip P80 (d)", "Date set by", "Share of late scenarios"],
           [[x["name"], x["location"], f'{x["capacity"]:g} {x["unit"]}', x["milestone"], x["milestone_date"], x["value_per_day"],
             "yes" if x["value_assumed"] else "no", x["expected_exposure"], x["prob_late"], round(x["slip_p50"]), round(x["slip_p80"]),
             x["date_setter"], x["setter_share"]] for x in d["sites"]],
           money_cols="FH", pct_cols="IM", widths=[12, 18, 10, 14, 12, 14, 10, 16, 12, 10, 10, 14, 12])
    _sheet(wb, "Risk Radar", ["Item", "Site", "Type", "Rating", "Supplier", "Need-by", "Chance late", "Late P50 (d)", "Late P80 (d)",
                              "Dollars at risk", "Status"],
           [[r["item_id"], r["site"], r["type"], r["rating"], r["supplier"], r["need_by"], r["prob_late"], round(r["late_p50"]),
             round(r["late_p80"]), r["dollars_at_risk"], r["status"]] for r in d["radar"]],
           money_cols="J", pct_cols="G", widths=[12, 10, 22, 22, 22, 12, 11, 11, 11, 15, 16])
    _sheet(wb, "Recovery Plan", ["Step", "Type", "Action", "Cost", "Exposure removed", "Removed per $"],
           [[p["step"], p["kind"], p["title"], p["cost"], p["removed"], round(p["rvd"], 2)] for p in d["plan"]],
           money_cols="DE", widths=[6, 16, 80, 14, 16, 12])
    _sheet(wb, "All Options", ["Type", "Option", "Cost", "Exposure removed", "Removed per $", "Verdict"],
           [[o["kind"], o["title"], o["cost"], o["removed"], round(o["rvd"], 2), o["verdict"]] for o in d["options"]],
           money_cols="CD", widths=[16, 80, 14, 16, 12, 14])
    ws = _sheet(wb, "Decision Records", ["Step", "Situation", "Choice", "Cost", "Exposure removed", "Effect by site", "Options considered",
                                         "Confidence", "What would change it"],
                [[r["step"], r["situation"], r["choice"], r["cost"], r["removed"],
                  "; ".join(f'{e["site"]}: {money(e["change"])}' for e in r["effect_by_site"]),
                  "; ".join(f'{o["kind"]} {money(o["cost"])} removes {money(o["removed"])}' for o in r["options_considered"]) or "None feasible",
                  r["confidence"], r["what_would_change_it"]] for r in d["decision_records"]],
                money_cols="DE", widths=[6, 60, 50, 12, 14, 30, 40, 36, 40])
    for row in ws.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
    _sheet(wb, "Assumptions", ["Assumed value or method note"], [[a] for a in d["assumptions"]] +
           [[mth.format(runs=audit.runs)] for mth in METHOD], widths=[140])
    wb.save(path)


# ---------- PDF ----------
def write_pdf(audit, path, fictional=False, customer=""):
    d = to_dict(audit, fictional)
    s = d["summary"]
    ss = getSampleStyleSheet()
    small = ParagraphStyle("small", parent=ss["BodyText"], fontSize=8, leading=10)
    head = ParagraphStyle("head", parent=small, textColor=colors.white, fontName="Helvetica-Bold")
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=9.5, leading=12.5)
    h1, h2 = ss["Title"], ss["Heading2"]
    h1.alignment = 0
    doc = SimpleDocTemplate(str(path), pagesize=landscape(letter), leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                            topMargin=0.5 * inch, bottomMargin=0.5 * inch, title="Long-Lead Risk Audit")

    def table(rows, widths, money_from=None):
        t = Table([[Paragraph(str(c), head if k == 0 else small) for c in r] for k, r in enumerate(rows)], colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#14202e")),
                               ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#dde3ea")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t

    label = "Fictional sample data" if fictional else f"Prepared for {customer}" if customer else "Customer data"
    story = [Paragraph("Long-Lead Risk Audit", h1),
             Paragraph(f"{label} · as of {nice_date(audit.model.as_of)} · {audit.runs:,} scenarios", body), Spacer(1, 8),
             table([["Expected exposure today", "After the recovery plan", "Plan cost", "Removed per dollar"],
                    [money(s["total_before"]), money(s["total_after"]), f'{money(s["plan_cost"])} ({s["plan_steps"]} actions)',
                     f'{s["removed_per_dollar"]:.1f}x']], [2.4 * inch] * 4), Spacer(1, 10),
             Paragraph("Exposure by site", h2),
             table([["Site", "Milestone", "Expected exposure", "Chance of slipping", "Slip P50 / P80", "Date set by"]] +
                   [[f'{x["name"]} ({x["location"]}, {x["capacity"]:g} {x["unit"]})', f'{x["milestone"]} {x["milestone_date"]}',
                     money(x["expected_exposure"]), f'{round(x["prob_late"] * 100)}%', f'{round(x["slip_p50"])} / {round(x["slip_p80"])} days',
                     f'{x["date_setter"]} ({round((x["setter_share"] or 0) * 100)}% of late scenarios)' if x["date_setter"] else "-"]
                    for x in d["sites"]], [2.6 * inch, 1.6 * inch, 1.2 * inch, 1.1 * inch, 1.2 * inch, 2.3 * inch]),
             Spacer(1, 10), Paragraph("Recovery plan", h2),
             table([["#", "Type", "Action", "Cost", "Removes", "Per $"]] +
                   [[p["step"], p["kind"], p["title"], money(p["cost"]), money(p["removed"]), f'{p["rvd"]:.1f}x'] for p in d["plan"]],
                   [0.3 * inch, 1.1 * inch, 5.6 * inch, 0.9 * inch, 1.0 * inch, 0.7 * inch]),
             PageBreak(), Paragraph("Risk Radar", h2),
             table([["Item", "Site", "Type · rating", "Supplier", "Need-by", "Chance late", "Late P50/P80", "Dollars at risk", "Status"]] +
                   [[r["item_id"], r["site"], f'{r["type"]} · {r["rating"]}', r["supplier"], r["need_by"], f'{round(r["prob_late"] * 100)}%',
                     f'{round(r["late_p50"])} / {round(r["late_p80"])} d', money(r["dollars_at_risk"]), r["status"]]
                    for r in d["radar"] if r["prob_late"] >= 0.05 or r["dollars_at_risk"] > 1000],
                   [0.9 * inch, 0.6 * inch, 2.2 * inch, 1.5 * inch, 0.8 * inch, 0.7 * inch, 0.9 * inch, 0.9 * inch, 1.0 * inch])]
    for r in d["decision_records"]:
        story += [PageBreak(), Paragraph(f'Decision Record · step {r["step"]} · {r["kind"]}', h2)]
        for k, v in [("Situation", r["situation"]), ("Choice", r["choice"]),
                     ("Cost and effect", f'{money(r["cost"])} to remove {money(r["removed"])} of expected exposure: {r["rvd"]:.1f}x per dollar. ' +
                      "; ".join(f'{e["site"]}: {"removes" if e["change"] >= 0 else "adds"} {money(abs(e["change"]))}' for e in r["effect_by_site"])),
                     ("Options considered for this item", "; ".join(f'{o["kind"]}: {money(o["cost"])}, removes {money(o["removed"])} ({o["rvd"]:.1f}x)'
                                                                   for o in r["options_considered"]) or "No other option was feasible for this item."),
                     ("Confidence", r["confidence"]), ("What would change this decision", r["what_would_change_it"]), ("Basis", r["basis"])]:
            story += [Paragraph(f"<b>{k}</b>", body), Paragraph(v, body), Spacer(1, 4)]
    story += [PageBreak(), Paragraph("Assumptions and method", h2)]
    story += [Paragraph("• " + a, body) for a in d["assumptions"]] + [Spacer(1, 6)]
    story += [Paragraph("• " + mth.format(runs=audit.runs), body) for mth in METHOD]
    doc.build(story)
