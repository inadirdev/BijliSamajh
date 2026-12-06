"""Owner: Ayesha Khan. Public contract (frozen):
    analyze_meter_readings(readings, target_units, cycle_end_date) -> {
        interval_usage, total_usage_so_far, remaining_target_units,
        remaining_days, suggested_daily_allowance, warnings}
"""

from datetime import date
import math

from modules.analysis.rule_checks import check_meter_warnings, warning


def analyze_meter_readings(readings, target_units, cycle_end_date):
    readings = readings or []
    warnings = []
    if target_units is not None:
        try:
            target_units = float(target_units)
            if not math.isfinite(target_units) or target_units < 0:
                raise ValueError
        except (TypeError, ValueError):
            warnings.append(warning("INVALID_TARGET", "warning", "Target units must be a finite non-negative number.", {"target_units": target_units}))
            target_units = None
    parsed = []
    original_order = []
    for item in readings:
        try:
            reading_date = date.fromisoformat(item["timestamp"])
            value = float(item["cumulative_reading"])
            if not math.isfinite(value) or value < 0:
                raise ValueError
            parsed.append({"timestamp": reading_date.isoformat(), "cumulative_reading": value})
            original_order.append(reading_date)
        except (KeyError, TypeError, ValueError):
            warnings.append(warning("INVALID_METER_READING", "warning", "A meter reading has an invalid ISO date or non-negative numeric value.", {"reading": item}))

    if original_order != sorted(original_order):
        warnings.append(warning("READING_ORDER", "info", "Readings were entered out of date order; calculations are displayed chronologically.", {"entered_dates": [item.isoformat() for item in original_order]}))
    parsed.sort(key=lambda item: item["timestamp"])
    warnings.extend(check_meter_warnings(parsed))

    counts_by_date = {}
    for item in parsed:
        counts_by_date[item["timestamp"]] = counts_by_date.get(item["timestamp"], 0) + 1
    duplicate_dates = {timestamp for timestamp, count in counts_by_date.items() if count > 1}
    intervals = []
    valid_intervals = []
    invalid_intervals = []
    for earlier, later in zip(parsed, parsed[1:]):
        interval = {
            "from_date": earlier["timestamp"],
            "to_date": later["timestamp"],
            "from_reading": earlier["cumulative_reading"],
            "to_reading": later["cumulative_reading"],
            "usage": None,
            "is_valid": False,
            "reason": None,
        }
        if earlier["timestamp"] in duplicate_dates or later["timestamp"] in duplicate_dates:
            interval["reason"] = "A repeated date makes this interval's meter reading ambiguous."
        elif later["cumulative_reading"] < earlier["cumulative_reading"]:
            interval["reason"] = "The later cumulative reading is lower than the earlier reading."
        else:
            interval["usage"] = later["cumulative_reading"] - earlier["cumulative_reading"]
            interval["is_valid"] = True
            valid_intervals.append(interval)
        intervals.append(interval)
        if not interval["is_valid"]:
            invalid_intervals.append(interval)

    sequence_valid = len(parsed) == len(readings) and len(parsed) >= 2 and not invalid_intervals
    valid_usage = sum(item["usage"] for item in valid_intervals)
    valid_days = sum(
        (date.fromisoformat(item["to_date"]) - date.fromisoformat(item["from_date"])).days
        for item in valid_intervals
    )
    average_daily_usage = valid_usage / valid_days if valid_days > 0 else None
    total_usage = valid_usage if sequence_valid else None
    remaining_units = target_units - total_usage if target_units is not None and total_usage is not None else None
    remaining_days = None
    allowance = None
    if cycle_end_date:
        try:
            end_date = date.fromisoformat(cycle_end_date)
            if parsed:
                remaining_days = (end_date - date.fromisoformat(parsed[-1]["timestamp"])).days
                if remaining_days > 0 and remaining_units is not None:
                    allowance = remaining_units / remaining_days
                elif remaining_days <= 0:
                    warnings.append(warning("CYCLE_ENDED", "info", "The cycle end date has been reached or passed; daily allowance is unavailable.", {"remaining_days": remaining_days, "cycle_end_date": cycle_end_date}))
        except (TypeError, ValueError):
            warnings.append(warning("INVALID_CYCLE_END_DATE", "warning", "Cycle end date must use YYYY-MM-DD format.", {"cycle_end_date": cycle_end_date}))

    if remaining_units is not None and remaining_units < 0:
        warnings.append(warning("TARGET_EXCEEDED", "info", f"Usage is {abs(remaining_units):.2f} units above the selected target.", {"remaining_target_units": remaining_units, "target_units": target_units, "usage": total_usage}))

    return {
        "interval_usage": intervals,
        "valid_intervals": valid_intervals,
        "invalid_intervals": invalid_intervals,
        "valid_usage_units": valid_usage if valid_intervals else None,
        "average_daily_usage": round(average_daily_usage, 2) if average_daily_usage is not None else None,
        "sequence_valid": sequence_valid,
        "total_usage_so_far": total_usage,
        "remaining_target_units": remaining_units,
        "remaining_days": remaining_days,
        "suggested_daily_allowance": round(allowance, 2) if allowance is not None else None,
        "warnings": warnings,
    }
