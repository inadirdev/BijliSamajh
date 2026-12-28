"""Account-only forecasts. Never pass a monthly bill into an hourly model."""
import calendar
import json
import math
from datetime import date, timedelta
from statistics import median

from modules.ml.monthly import MODEL, predict
from services.dashboard import imports, month
from services.printed_history import history_prior, ridge_next


def solar(b):
    return bool(b.get("registers") or b.get("reading_register") or
                "net_meter" in (b.get("provider_format") or "").lower())


def anchor(b):
    if b.get("reading_date") or b.get("billing_end"):
        return date.fromisoformat(b.get("reading_date") or b["billing_end"])
    if month(b):
        first = date.fromisoformat(month(b)+"-01")
        return first.replace(day=calendar.monthrange(first.year, first.month)[1])


def effective_cost(b):
    if solar(b) or not b.get("reported_units") or b.get("payable_amount") is None:
        return None
    net = b["payable_amount"] - float(b.get("charges", {}).get("arrears", 0))
    return net/b["reported_units"] if net > 0 else None


def forecast(bills, selected, readings, settings, today=None):
    today = today or date.today()
    bill = selected or {}
    grid = solar(bill)
    prior_units = imports(bill) if grid else bill.get("reported_units")
    end = settings.get("cycle_end_date")
    start = anchor(bill)
    notes = []
    if not start:
        if not end or grid:
            return {"empty":"Confirm a dated bill or set a cycle end date and add two cumulative readings."}
        start = date.fromisoformat(end)-timedelta(days=30)
        notes.append("The cycle starts 30 days before your tracker end date.")
    elif not (bill.get("reading_date") or bill.get("billing_end")):
        notes.append("Using month end as the starting point because no reading date was saved.")
    if start.year >= 9999:
        return {"empty":"Check the bill date before forecasting."}
    finish = start+timedelta(days=30)
    days = bill.get("billing_days")
    if prior_units is not None and not days:
        notes.append("Prior bill length unknown. Assuming 30 days.")
    prior = prior_units/(days or 30) if prior_units is not None else None
    if grid:
        notes.append("Grid imports only. Solar generation and export credits are unknown for the new cycle.")
    if finish <= today:
        notes.append("Historical cycle based on your selected record. Choose a more recent bill for a current outlook.")
    points = {}
    if not grid:
        for item in readings:
            stamp = date.fromisoformat(item["timestamp"])
            if start <= stamp < finish and stamp <= today:
                points[(stamp-start).days] = float(item["cumulative_reading"])
        if bill.get("current_reading") is not None and (bill.get("reading_date") or bill.get("billing_end")):
            if 0 in points and points[0] != bill["current_reading"]:
                notes.append("Opening readings disagree. Meter updates excluded.")
                points.clear()
            points[0] = bill["current_reading"]
    ordered = sorted(points.items())
    if any(a[1] > b[1] for a,b in zip(ordered,ordered[1:])):
        notes.append("A cumulative reading decreased. Check the tracker. Meter updates excluded.")
        ordered = []
    if len(ordered) >= 2 and ordered[0][0] != 0:
        notes.append("Add the reading on the cycle start date to measure usage since day one.")
        ordered = []
    actual = [(i, round(v-ordered[0][1],3)) for i,v in ordered] if len(ordered)>=2 else []
    elapsed, used = actual[-1] if actual else (0,0)
    pace = used*30/elapsed if elapsed else None
    if prior is None and pace is None:
        return {"empty":"Supply billed kWh or both import registers, or enter the opening and a later cumulative meter reading.", "notes":notes}
    trend = history_prior(bill) if not grid else None
    selected_method = None
    if trend and prior is not None:
        series, baseline, smooth, ridge = trend
        candidates = {
            "Last month": (baseline, prior*30),
            "Three-month median": (smooth, median(series[-2:]+[prior*30])),
            "Personal Ridge": (ridge, ridge_next(series+[prior*30])),
        }
        try:
            model = json.loads(MODEL.read_text())
            stamps = bill["printed_history"][-len(series):]
            errors = [abs(series[i]-predict(model, series[i-1]/30, 0, 0, int(stamps[i][0][-2:])))
                      for i in range(3,len(series))]
            candidates["Monthly Ridge model"] = (
                sum(errors)/len(errors), predict(model, prior, 0, 0, (start+timedelta(days=1)).month))
        except (OSError, ValueError, TypeError, KeyError):
            notes.append("The LUMS model was unavailable for the monthly comparison.")
        scores = ", ".join(f"{name} {err:.1f} kWh" for name,(err,_) in candidates.items())
        notes.append(f"Checked {len(series)} prior printed months. Mean absolute error over {len(series)-3} rolling predictions: {scores}. Printed months assume 30 days. These are selection scores, not guaranteed accuracy.")
        if not elapsed:
            selected_method = min(candidates, key=lambda k:candidates[k][0])
            notes.append(f"{selected_method} had the lowest historical error. New meter readings update the forecast.")
    estimate = None
    benchmark = None
    if selected_method:
        estimate = candidates[selected_method][1]
    elif prior is not None and prior > 0 and not grid:
        try:
            model = json.loads(MODEL.read_text())
            estimate = predict(model, prior, used, elapsed, (start+timedelta(days=1)).month)
            day = min((0,7,14,21),key=lambda x:abs(elapsed-x))
            benchmark = dict(day=day, **model["metrics"][str(day)])
        except (OSError, ValueError, TypeError, KeyError):
            notes.append("Model unavailable. Using the observed or prior daily pace.")
    if pace is not None and (elapsed >= 14 or estimate is None):
        total, method = pace, "Meter pace"
    elif estimate is not None:
        total, method = estimate, (selected_method or "Monthly Ridge model")
    else:
        total, method = prior*30, "Prior daily pace"
    # One comparable bill per month. Exclude later records and changed tariff labels.
    history = {}
    for b in sorted(bills,key=lambda x:x["id"]):
        if (month(b) and month(b) < month(bill) and anchor(b) <= start and solar(b)==grid
                and b.get("tariff_label")==bill.get("tariff_label")
                and b.get("provider_format")==bill.get("provider_format")):
            history[month(b)] = b
    if month(bill):
        history[month(bill)] = bill
    recent = [history[k] for k in sorted(history)[-3:]]
    rates = [r for b in recent if (r:=effective_cost(b)) is not None]
    rate = median(rates) if rates else None
    price = total*rate if rate is not None else None
    if grid:
        amounts = [b["payable_amount"] for b in recent if b.get("payable_amount") is not None]
        extra = [amount for stamp, _, amount, _ in bill.get("printed_history", [])
                 if amount is not None and stamp not in history]
        if extra and len(amounts)<3:
            amounts.extend(extra[-(3-len(amounts)):])
            notes.append("Budget includes printed bill amounts, excluding payments and duplicate months.")
        if amounts:
            price = median(amounts)
            notes.append(f"Solar budget uses the median of {len(amounts)} bill amount(s). No export credit prediction.")
    elif rate is not None:
        notes.append(f"Median effective cost of {len(rates)} bill(s), excluding recorded arrears. Taxes, slabs and adjustments can change.")
    else:
        notes.append("A confirmed payable amount and positive reported units are needed for a cost estimate.")
    if len(recent)>1 and (start-anchor(recent[-2])).days>60:
        notes.append("There is a gap in your cost history. Older amounts may reflect different prices.")
    target = float(settings["target_units"]) if settings.get("target_units") and (not end or end==finish.isoformat()) else None
    if target is not None and not math.isfinite(target):
        target = None
    return dict(start=start.isoformat(), finish=finish.isoformat(), grid=grid, method=method,
                total=round(total,2), price=round(price,2) if price is not None else None,
                rate=rate, target=target, actual=actual, elapsed=elapsed, used=used,
                prior=prior, pace=pace, estimate=estimate, benchmark=benchmark, notes=notes,
                sources=[b["id"] for b in recent], remaining=30-elapsed)
