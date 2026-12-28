"""Selected statement only. Printed rows never become additional bill records."""
import re
from statistics import mean, median


def reviewed_history(source, form, month):
    rows = []
    for i, (stamp, *_) in enumerate(source.get("printed_history", [])):
        if form.get(f"use_{i}") != "yes":
            continue
        if month != source.get("billing_month"):
            raise ValueError("The billing month changed. Exclude the printed history or restore the original month.")
        row = [stamp]
        for j in range(3):
            value = form.get(f"h{i}_{j}", "").strip()
            if value and not re.fullmatch(r"-?[0-9]{1,8}", value):
                raise ValueError(f"Check the whole-number history values for {stamp}.")
            row.append(int(value) if value else None)
        if any(v is not None for v in row[1:]):
            rows.append(row)
    return rows


def report(bill):
    rows = bill.get("printed_history", [])
    if not rows:
        return
    solar = "net_meter" in bill.get("provider_format","")
    units = [(r[0], r[1]) for r in rows if r[1] is not None]
    amounts = [r[2] for r in rows if r[2] is not None]
    peak = max(units, key=lambda x:x[1], default=None)
    tip = None
    if units:
        if solar:
            negative = sum(v<0 for _,v in units)
            tip = f"{negative} of {len(units)} months show net exports. Compare daytime generation with appliance schedules before shifting loads."
        elif peak[1]>0:
            tip = f"Usage peaked in {peak[0]} at {peak[1]:,} kWh. A 5% reduction in a similar month would save {peak[1]*.05:,.1f} kWh. Track heavy appliances weekly."
    return dict(rows=rows, solar=solar, average=mean(v for _,v in units) if units else None,
                typical=median(amounts) if amounts else None, peak=peak, tip=tip)


def history_prior(bill):
    # Only contiguous, nonnegative monthly usage belongs in the consumption model.
    if not bill.get("printed_history"):
        return
    year, month = map(int, bill["billing_month"].split("-"))
    series = []
    for stamp, units, *_ in reversed(bill["printed_history"]):
        year, n = divmod(year*12+month-2, 12)
        month = n+1
        if stamp != f"{year:04d}-{month:02d}" or units is None or units < 0:
            break
        series.insert(0, units)
    if len(series)<6:
        return
    # Walk forward without looking at the target month. Select a robust
    # smoothing window only when it beats last-month persistence.
    def error(window):
        return mean(abs(series[i]-median(series[i-window:i])) for i in range(3,len(series)))
    ridge_error = mean(abs(series[i]-ridge_next(series[:i])) for i in range(3,len(series)))
    return series, error(1), error(3), ridge_error


def ridge_next(series):
    """One-lag ridge with a standardized input and unpenalized intercept."""
    x, y = series[:-1], series[1:]
    center, target = mean(x), mean(y)
    variance = sum((a-center)**2 for a in x)
    if not variance:
        return target
    covariance = sum((a-center)*(b-target) for a,b in zip(x,y))
    slope = covariance / (variance * (1 + 3/len(x)))
    return max(0, target + slope*(series[-1]-center))
