"""Build privacy-scoped, read-only context for assistant responses."""

from modules.analysis.bill_analysis import analyze_bill
from modules.analysis.meter_tracker import analyze_meter_readings


_BILL_FIELDS = (
    "billing_start",
    "billing_end",
    "billing_days",
    "previous_reading",
    "current_reading",
    "reported_units",
    "payable_amount",
    "tariff_label",
    "provider_format",
    "units_per_day",
)


def build_user_context(bills, readings, settings, alerts, ml_summary=None):
    """Return only the signed-in user's selected bill and tracker facts."""
    bills = bills or []
    latest = bills[-1] if bills else None
    previous = bills[-2] if len(bills) > 1 else None

    def public_bill(bill):
        return {field: bill.get(field) for field in _BILL_FIELDS} if bill else None

    analysis = analyze_bill(latest, bills[:-1]) if latest else None
    tracker = (
        analyze_meter_readings(
            readings,
            _float_or_none(settings.get("target_units")),
            settings.get("cycle_end_date"),
        )
        if readings else None
    )
    return {
        "latest_bill": public_bill(latest),
        "previous_bill": public_bill(previous),
        "analysis": analysis,
        "tracker": tracker,
        "alerts": [
            {"code": item.get("code"), "message": item.get("message"), "source": item.get("source")}
            for item in (alerts or [])
        ],
        "ml_summary": _public_ml_summary(ml_summary),
        "verified_bill_count": len(bills),
    }


def _float_or_none(value):
    try:
        return float(value) if value not in (None, "") else None
    except (TypeError, ValueError):
        return None


def _public_ml_summary(summary):
    if not isinstance(summary, dict):
        return None
    dataset = summary.get("dataset") or {}
    model = summary.get("model") or {}
    anomalies = summary.get("anomaly_summary") or {}
    return {
        "dataset_name": dataset.get("name") or dataset.get("filename"),
        "prepared_rows": dataset.get("prepared_rows"),
        "model_name": model.get("name"),
        "model_anomalies": anomalies.get("model_anomalies"),
        "baseline_anomalies": anomalies.get("baseline_anomalies"),
        "limitations": summary.get("limitations") or [],
    }
