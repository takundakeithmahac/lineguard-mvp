"""Calibration: how often actual arrivals land inside the forecast's 80% range (P10 to P90).

Target from Doc 1 and Doc 5 (H4): 70-90%. Below 70% the ranges are too narrow; above 90% too wide.
"""


def calibration(forecasts, actuals):
    """forecasts: rows with item_id, delivered, arrival_p10, arrival_p90. actuals: item_id -> arrival day number."""
    rows = []
    for f in forecasts:
        if f["delivered"] or f["item_id"] not in actuals:
            continue
        a = actuals[f["item_id"]]
        rows.append({"item_id": f["item_id"], "actual": a, "p10": f["arrival_p10"], "p90": f["arrival_p90"],
                     "inside": f["arrival_p10"] <= a <= f["arrival_p90"], "early": a < f["arrival_p10"], "late": a > f["arrival_p90"]})
    n = len(rows)
    share = sum(r["inside"] for r in rows) / n if n else None
    verdict = None
    if share is not None:
        verdict = "calibrated" if 0.7 <= share <= 0.9 else "ranges too narrow" if share < 0.7 else "ranges too wide"
    return {"n": n, "share_inside_80": share, "verdict": verdict,
            "early": sum(r["early"] for r in rows), "late": sum(r["late"] for r in rows), "rows": rows}
