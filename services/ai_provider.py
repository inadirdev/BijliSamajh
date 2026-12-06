"""Provider contract and local-only fallback implementation."""

from typing import Protocol


class AssistantProvider(Protocol):
    """Interface for a future explicitly configured assistant provider."""

    def availability(self):
        ...

    def answer(self, question, context):
        ...


class LocalRuleBasedProvider:
    """Explain user-owned records locally; never sends data to an external API."""

    def availability(self):
        return {
            "available": True,
            "provider": "local_rule_based",
            "label": "Bijli Dost AI available locally",
            "llm_connected": False,
        }

    def answer(self, question, context):
        prompt = question.casefold()
        if any(term in prompt for term in (
            "ocr", "extracted", "extraction", "bill review", "review screen",
            "billing term", "due date", "billing month", "how do i review",
        )):
            return (
                "Bijli Dost AI can explain what the review screen's fields and confidence notes mean. "
                "OCR values are suggestions: compare them with the bill, enter missing details only when visible, "
                "and leave uncertain readings blank. Saving requires your explicit confirmation. This chat uses "
                "verified records only and cannot access utility systems or determine official overbilling."
            )
        latest = context["latest_bill"]
        previous = context["previous_bill"]
        analysis = context["analysis"]
        tracker = context["tracker"]
        alerts = context["alerts"]

        if not latest:
            return "There is no verified bill on this account yet. Upload and confirm a bill before asking about its values."

        if any(term in prompt for term in ("save electricity", "saving", "reduce usage", "lower consumption", "save energy")):
            return (
                "Practical ways to reduce consumption include switching off idle appliances, using efficient lighting, "
                "running high-load appliances less often, and checking cooling settings. Compare verified units per "
                "billing day over similar periods to see whether your changes helped."
            )

        if any(term in prompt for term in ("machine learning", "ml experiment", "model result", "prediction")):
            return _ml_answer(context["ml_summary"])

        if any(term in prompt for term in ("meter", "reading", "tracker", "allowance")):
            return _meter_answer(latest, tracker, alerts)

        if any(term in prompt for term in ("alert", "warning", "unusual", "problem")):
            if not alerts:
                return "No current rule-based alerts are available for your account. This is not a guarantee that a bill or meter is error-free."
            return "Current review alerts: " + " ".join(
                f"{item['code']}: {item['message']}" for item in alerts[:8]
            )

        if any(term in prompt for term in ("high bill", "bill so high", "why is my bill", "amount", "payable", "cost", "price")):
            return _amount_answer(latest, previous, analysis, alerts)

        if any(term in prompt for term in ("daily", "per day", "billing days", "billing period")):
            return (
                f"The latest verified bill covers {_value(latest.get('billing_start'))} to "
                f"{_value(latest.get('billing_end'))} ({_value(latest.get('billing_days'))} billing days). "
                f"It reports {_value(latest.get('reported_units'))} units, or "
                f"{_value(analysis.get('units_per_day'))} units/day."
            )

        if any(term in prompt for term in ("compare", "previous", "history", "units", "consumption", "consumed", "consume")):
            return _usage_answer(latest, previous, analysis)

        if any(term in prompt for term in ("tariff", "reported", "field", "verified")):
            return (
                "Bill fields are extracted as suggestions and remain unverified until you check and confirm them. "
                f"The saved layout is { _value(latest.get('provider_format')) }; the latest recorded tariff label is "
                f"{_value(latest.get('tariff_label'))}. Verify meter readings, billing dates, units and payable amount "
                "against the original document."
            )

        return (
            f"Your latest verified bill records {_value(latest.get('reported_units'))} units over "
            f"{_value(latest.get('billing_days'))} days, with a payable amount of Rs. "
            f"{_money(latest.get('payable_amount'))}. Ask about usage, comparisons, meter readings, alerts, "
            "bill fields or electricity-saving guidance."
        )


def _amount_answer(latest, previous, analysis, alerts):
    details = [
        f"Verified: the latest bill is Rs. {_money(latest.get('payable_amount'))} for "
        f"{_value(latest.get('reported_units'))} units over {_value(latest.get('billing_days'))} days "
        f"({_value(analysis.get('units_per_day'))} units/day)."
    ]
    if previous:
        details.append(
            f"Compared with the prior bill, units changed by {_value(analysis.get('unit_change_percent'))}% "
            f"and the payable amount changed by Rs. {_money(analysis.get('amount_change'))}. "
            "Daily rates are more useful than total units when billing periods differ."
        )
    if alerts:
        details.append("Available review alerts: " + " ".join(item["message"] for item in alerts[:4]))
    details.append(
        "Possible explanations for an amount change include tariff rates, taxes, arrears or adjustments; "
        "these are possibilities, not confirmed causes. Compare each line item with the official bill."
    )
    return " ".join(details)


def _usage_answer(latest, previous, analysis):
    response = (
        f"The latest verified bill reports {_value(latest.get('reported_units'))} units over "
        f"{_value(latest.get('billing_days'))} days, averaging {_value(analysis.get('units_per_day'))} units/day."
    )
    if previous:
        response += (
            f" The previous bill reports {_value(previous.get('reported_units'))} units over "
            f"{_value(previous.get('billing_days'))} days ({_value(previous.get('units_per_day'))} units/day)."
        )
        if latest.get("billing_days") != previous.get("billing_days"):
            response += " The periods have different lengths, so compare the daily rates rather than totals alone."
        response += f" The total-unit change is {_value(analysis.get('unit_change_percent'))}%."
    return response


def _meter_answer(latest, tracker, alerts):
    response = (
        f"The latest verified bill records previous meter reading {_value(latest.get('previous_reading'))}, "
        f"current reading {_value(latest.get('current_reading'))}, and reported units "
        f"{_value(latest.get('reported_units'))}."
    )
    if tracker:
        response += (
            f" Tracker data contains {len(tracker['valid_intervals'])} valid interval(s) and "
            f"{len(tracker['invalid_intervals'])} interval(s) requiring review."
        )
        if tracker["invalid_intervals"]:
            issues = "; ".join(
                f"{item['from_date']} ({item['from_reading']}) to {item['to_date']} ({item['to_reading']}): {item['reason']}"
                for item in tracker["invalid_intervals"][:4]
            )
            response += " Inconsistent intervals: " + issues
        elif tracker["total_usage_so_far"] is not None:
            response += f" Usage across the valid saved sequence is {tracker['total_usage_so_far']} units."
    if alerts:
        meter_alerts = [item["message"] for item in alerts if item.get("source") == "Meter tracker"]
        if meter_alerts:
            response += " Meter alerts: " + " ".join(meter_alerts[:4])
    return response + " Readings are user-entered; check both the date and display on the physical meter."


def _ml_answer(summary):
    if not summary:
        return "No saved ML experiment summary is available. The experiment is separate from bill verification and does not create predictions during chat."
    return (
        f"The saved experiment used { _value(summary.get('model_name')) } on "
        f"{_value(summary.get('prepared_rows'))} prepared rows. It reported "
        f"{_value(summary.get('model_anomalies'))} model anomalies and "
        f"{_value(summary.get('baseline_anomalies'))} baseline anomalies. These are experiment results, "
        "not a verified prediction about your household bill."
    )


def _value(value):
    return "not recorded" if value is None or value == "" else str(value)


def _money(value):
    return "not recorded" if value is None else f"{value:.2f}"
