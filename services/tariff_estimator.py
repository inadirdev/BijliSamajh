"""Transparent residential bill estimate based on a versioned national schedule."""
from datetime import date
import math

# NEPRA SRO 279(I)/2026, 12 Feb 2026, GoP applicable uniform residential schedule.
# The tariff table uses a flat applicable category rate for all units in that slab.
SCHEDULE = {
    "lifeline": [(50, 3.95, 0), (100, 7.74, 0)],
    "protected": [(100, 10.54, 200), (200, 13.01, 300)],
    "unprotected": [(100, 22.44, 275), (200, 28.91, 300), (300, 33.10, 350),
        (400, 36.46, 400), (500, 38.95, 500), (600, 40.22, 675),
        (700, 41.85, 675), (float("inf"), 47.20, 675)],
}
TOU = {"peak": 46.85, "offpeak": 34.53, "fixed_per_kw": 675}


def estimate(data):
    profile = data.get("profile", "unprotected")
    if profile not in (*SCHEDULE, "tou"):
        raise ValueError("Choose a supported residential tariff category.")

    def amount(key, default=0, maximum=1_000_000):
        value = float(data.get(key, default))
        if not math.isfinite(value) or value < 0 or value > maximum:
            raise ValueError(f"Check the {key.replace('_',' ')} value.")
        return value

    billing_month = data.get("billing_month", "2026-12")
    if billing_month not in {"2026-12", "2027-01", "2027-02", "other"}:
        raise ValueError("Choose a supported billing month.")
    # NEPRA's current reference adjustments apply to bills issued Dec 2026–Feb 2027.
    current_adjustment = billing_month in {"2026-12", "2027-01", "2027-02"}
    prepaid = data.get("prepaid") is True
    default_fca = 2.86 if current_adjustment and profile != "lifeline" and not prepaid else 0
    default_qta_rate = 1.1948 if current_adjustment and profile != "lifeline" and not prepaid else 0
    fca = float(data.get("fca_per_unit", default_fca))
    if not math.isfinite(fca) or abs(fca) > 100:
        raise ValueError("Check the fuel adjustment per unit.")
    qta_rate = float(data.get("qta_per_unit", default_qta_rate))
    if not math.isfinite(qta_rate) or abs(qta_rate) > 100:
        raise ValueError("Check the quarterly adjustment per unit.")
    gst_rate = amount("gst_rate", 18, 100)
    duty_rate = amount("duty_rate", 0, 100)
    other = amount("other_charges", 0, 1_000_000)
    load = amount("load_kw", 2, 100)
    if profile == "tou":
        peak, offpeak = amount("peak_units", 0, 100_000), amount("offpeak_units", 0, 100_000)
        mdi = amount("mdi_kw", 0, 100)
        units = peak + offpeak
        energy = peak * TOU["peak"] + offpeak * TOU["offpeak"]
        # For TOU, the notified fixed-charge basis is the higher of MDI and 50% of sanctioned load.
        fixed_basis_kw = max(mdi, load * 0.5)
        fixed = fixed_basis_kw * TOU["fixed_per_kw"]
        slab = "Time of use"
    else:
        units = amount("units", 0, 100_000)
        eligible = SCHEDULE[profile]
        if profile == "lifeline" and units > 100:
            raise ValueError("Lifeline rates apply only through 100 units. Check the category on your bill.")
        if profile == "protected" and units > 200:
            raise ValueError("Protected rates in this schedule apply through 200 units. Confirm the category on your bill.")
        tier = next((t for t in eligible if units <= t[0]), eligible[-1])
        energy, fixed = units * tier[1], load * tier[2]
        slab = ("Up to 50" if profile == "lifeline" and units <= 50 else
                "51–100 lifeline" if profile == "lifeline" else
                f"Up to {int(tier[0])} units" if math.isfinite(tier[0]) else "Above 700 units")
    fca_amount = units * fca
    qta_amount = units * qta_rate
    duty = (energy + fca_amount) * duty_rate / 100
    include_adjustments_in_gst = data.get("gst_on_adjustments") is True
    gst_base = max(0, energy + other + (fixed + fca_amount + qta_amount + duty if include_adjustments_in_gst else 0))
    gst = gst_base * gst_rate / 100
    gross = energy + fixed + fca_amount + qta_amount + duty + gst + other
    export_units = amount("export_units", 0, 100_000)
    export_rate = amount("export_rate", 0, 1000)
    solar = bool(data.get("solar"))
    export_credit = min(gross, export_units * export_rate) if solar else 0
    total = gross - export_credit
    return {
        "units": round(units, 2), "slab": slab, "profile": profile,
        "energy": round(energy, 2), "fixed": round(fixed, 2),
        "fca": round(fca_amount, 2), "fca_per_unit": fca,
        "qta": round(qta_amount, 2), "qta_per_unit": qta_rate,
        "duty": round(duty, 2), "gst": round(gst, 2), "gst_base": round(gst_base, 2), "other": round(other, 2),
        "fixed_basis_kw": round(fixed_basis_kw, 2) if profile == "tou" else None,
        "export_credit": round(export_credit, 2), "gross": round(gross, 2),
        "total": round(total, 2), "gst_rate": gst_rate, "duty_rate": duty_rate,
        "billing_month": billing_month, "prepaid": prepaid,
        "schedule": "NEPRA SRO 279(I)/2026 · 12 Feb 2026 · GoP applicable uniform residential schedule",
        "generated": date.today().isoformat(),
    }
