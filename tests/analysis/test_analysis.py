import pytest

from modules.analysis.bill_analysis import analyze_bill
from modules.analysis.history_comparison import compare_bills
from modules.analysis.meter_tracker import analyze_meter_readings


def bill(units, days, amount, verified=True):
    return {
        "reported_units": units,
        "billing_days": days,
        "payable_amount": amount,
        "previous_reading": 100,
        "current_reading": 100 + units,
        "verified": verified,
    }


def test_bill_analysis_daily_rate_unit_change_and_amount_change():
    result = analyze_bill(bill(240, 30, 8650), [bill(180, 30, 6900)])
    assert result["units_per_day"] == 8
    assert result["unit_change_percent"] == pytest.approx(33.33, abs=0.01)
    assert result["amount_change"] == 1750
    assert result["reading_consistency"]["consistent"] is True


def test_analysis_requires_verified_record_and_handles_zero_previous_units():
    with pytest.raises(ValueError, match="verified"):
        analyze_bill(bill(10, 10, 50, verified=False), [])
    result = analyze_bill(bill(10, 10, 50), [bill(0, 10, 40)])
    assert result["unit_change_percent"] is None


def test_missing_billing_days_does_not_divide_by_zero():
    assert analyze_bill(bill(10, 0, 50), [])["units_per_day"] is None
    assert analyze_bill(bill(10, None, 50), [])["units_per_day"] is None


def test_bill_reading_mismatch_and_amount_without_unit_rise_alerts():
    current = bill(100, None, 120)
    current["previous_reading"] = 100
    current["current_reading"] = 250
    previous = bill(100, 30, 100)
    codes = {item["code"] for item in analyze_bill(current, [previous])["warnings"]}
    assert "BILL_READING_MISMATCH" in codes
    assert "AMOUNT_WITHOUT_UNIT_RISE" in codes


def test_history_comparison_uses_each_bill_period():
    result = compare_bills([bill(180, 30, 20), bill(240, 40, 30)])
    assert [item["units_per_day"] for item in result] == [6, 6]


def test_meter_intervals_target_and_remaining_allowance():
    readings = [
        {"timestamp": "2026-12-01", "cumulative_reading": 12740},
        {"timestamp": "2026-12-05", "cumulative_reading": 12778},
        {"timestamp": "2026-12-09", "cumulative_reading": 12820},
    ]
    result = analyze_meter_readings(readings, 300, "2026-12-30")
    assert [item["usage"] for item in result["interval_usage"]] == [38, 42]
    assert result["total_usage_so_far"] == 80
    assert result["remaining_target_units"] == 220
    assert result["remaining_days"] == 21
    assert result["suggested_daily_allowance"] == pytest.approx(10.48)


def test_reverse_chronological_readings_are_sorted_before_interval_calculation():
    result = analyze_meter_readings([
        {"timestamp": "2026-12-05", "cumulative_reading": 145},
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
    ], None, None)
    assert result["interval_usage"][0]["from_date"] == "2026-12-01"
    assert result["interval_usage"][0]["to_date"] == "2026-12-05"
    assert result["total_usage_so_far"] == 45
    assert result["average_daily_usage"] == 11.25
    assert any(item["code"] == "READING_ORDER" for item in result["warnings"])


def test_decreasing_reading_duplicate_date_and_target_exceeded_are_flagged():
    readings = [
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
        {"timestamp": "2026-12-02", "cumulative_reading": 90},
        {"timestamp": "2026-12-02", "cumulative_reading": 110},
    ]
    result = analyze_meter_readings(readings, 5, "2026-12-10")
    codes = {item["code"] for item in result["warnings"]}
    assert "DUPLICATE_METER_DATE" in codes
    assert "READING_INCONSISTENCY" in codes
    assert result["total_usage_so_far"] is None
    assert result["remaining_target_units"] is None


def test_invalid_sequence_never_returns_negative_interval_usage():
    result = analyze_meter_readings([
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
        {"timestamp": "2026-12-02", "cumulative_reading": 90},
    ], None, None)
    assert result["interval_usage"][0]["usage"] is None


def test_tracker_keeps_valid_intervals_when_another_interval_decreases():
    result = analyze_meter_readings([
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
        {"timestamp": "2026-12-02", "cumulative_reading": 120},
        {"timestamp": "2026-12-03", "cumulative_reading": 90},
        {"timestamp": "2026-12-04", "cumulative_reading": 110},
    ], 200, "2026-12-10")
    assert [item["usage"] for item in result["valid_intervals"]] == [20, 20]
    assert result["valid_usage_units"] == 40
    assert result["average_daily_usage"] == 20
    assert result["invalid_intervals"][0]["from_reading"] == 120
    assert result["invalid_intervals"][0]["to_reading"] == 90
    assert result["total_usage_so_far"] is None
    assert result["remaining_target_units"] is None
    assert result["suggested_daily_allowance"] is None


def test_duplicate_reading_dates_create_one_explained_warning():
    result = analyze_meter_readings([
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
        {"timestamp": "2026-12-02", "cumulative_reading": 110},
        {"timestamp": "2026-12-02", "cumulative_reading": 120},
        {"timestamp": "2026-12-03", "cumulative_reading": 130},
    ], None, None)
    duplicates = [item for item in result["warnings"] if item["code"] == "DUPLICATE_METER_DATE"]
    assert len(duplicates) == 1
    assert duplicates[0]["evidence"]["timestamp"] == "2026-12-02"
    assert len(result["invalid_intervals"]) == 3


def test_target_exceeded_and_cycle_elapsed_are_explained():
    result = analyze_meter_readings([
        {"timestamp": "2026-12-01", "cumulative_reading": 100},
        {"timestamp": "2026-12-02", "cumulative_reading": 120},
    ], 10, "2026-12-02")
    codes = {item["code"] for item in result["warnings"]}
    assert result["remaining_target_units"] == -10
    assert result["suggested_daily_allowance"] is None
    assert {"TARGET_EXCEEDED", "CYCLE_ENDED"} <= codes