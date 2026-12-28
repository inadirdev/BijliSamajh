"""Screen confirmed monthly usage and prepare account-specific planning advice."""
import json
import math
from datetime import date, timedelta
from functools import lru_cache

from modules.ml.cycle_anomaly import MODEL, score
from services.dashboard import daily, imports, month
from services.personal_forecast import solar


@lru_cache(maxsize=1)
def forests():
    return json.loads(MODEL.read_text())


def eligible(b):
    return (month(b) and not solar(b) and 24 <= (b.get("billing_days") or 0) <= 36
            and daily(b) is not None and math.isfinite(daily(b)) and daily(b) >= 0)


def coach(bills, bill, outlook):
    if not bill:
        return {}
    advice = []
    result = dict(advice=advice)
    if solar(bill):
        result["skip"] = "Grid exchange cannot measure whole-home demand. The household screen excludes net metering."
        if imports(bill):
            peak = bill["registers"]["peak"]
            advice.append(f"Of {imports(bill):,.1f} kWh imported, {peak:,.1f} kWh came during peak hours. Check your peak schedule and try running flexible loads during surplus solar generation. Compare peak imports next cycle.")
        return result
    if outlook.get("remaining"):
        days = outlook["remaining"]
        left = max(0, outlook["total"] - outlook["used"])
        target = outlook["target"]
        if target is not None and target <= outlook["used"]:
            advice.append("Your recorded use has reached the target. Set a new target for the next cycle.")
        else:
            goal = min(left*.95, target-outlook["used"]) if target is not None else left*.95
            if left:
                advice.append(f"Try keeping remaining use near {goal/days:.2f} kWh/day for {days} days. That trims {left-goal:.2f} kWh from the forecast, aiming for a 5% cut or your tighter target.")
    if not eligible(bill):
        result["skip"] = "Select a dated bill with reported usage and 24–36 billing days to run the monthly screen."
        return result
    prior = (date.fromisoformat(month(bill)+"-01")-timedelta(days=1)).isoformat()[:7]
    prev = max((b for b in bills if month(b)==prior and eligible(b)
                and all(b.get(k)==bill.get(k) for k in ("provider_format","tariff_label"))),
               key=lambda b:b["id"], default=None)
    rate = daily(bill)
    features = [math.log1p(rate)]
    if prev:
        features.append(features[0]-math.log1p(daily(prev)))
        result["comparison"] = f"{rate-daily(prev):+.2f} kWh/day vs {prior}"
    try:
        model = forests()["change" if prev else "level"]
        value = score(model, features)
        flagged = value > model["cutoff"]
        result.update(score=value, flagged=flagged, **{k:model[k] for k in
                      ("homes","cities","windows","held","cutoff")})
        result["test_flags"] = model["flagged"]
    except (OSError, ValueError, KeyError, IndexError, TypeError, ZeroDivisionError):
        result["skip"] = "Usage screening is unavailable. Check the local model file."
        return result
    if flagged:
        advice.insert(0,"Check the billed units and dates against your original bill. Compare a week of meter readings with this daily average before changing your routine.")
    if prev and rate > daily(prev):
        advice.append(f"To return to the previous pace, look for {rate-daily(prev):.2f} kWh/day in extra runtime. Test a cooling or fan schedule below.")
    elif not advice:
        advice.append(f"Track your meter over seven days and compare the difference with {rate*7:.1f} kWh at this bill’s pace.")
    return result
