from datetime import date
import pytest
from services.personal_forecast import forecast
from modules.ml.monthly import vector, predict


def record(**fields):
    return dict({"id":1, "billing_month":"2024-01", "billing_end":"2024-01-31",
                 "billing_days":30, "reported_units":300, "payable_amount":6100,
                 "current_reading":1000, "charges":{"arrears":"100"}}, **fields)


def reading(day, value):
    return {"timestamp":f"2024-02-{day:02}", "cumulative_reading":value}


def test_personal_cost_excludes_later_bills_and_arrears():
    b = record()
    future = record(id=2,billing_month="2024-02",billing_end="2024-02-29",payable_amount=30000)
    f = forecast([b,future], b, [reading(7,1090),reading(20,1500)], {}, today=date(2024,2,8))
    assert f["sources"] == [1] and f["rate"] == 20
    assert f["method"] == "Monthly Ridge model" and f["elapsed"] == 7
    assert f["used"] == 90 and f["total"] >= 90
    assert f["price"] == pytest.approx(f["total"]*20,abs=.11)


def test_later_meter_pace_and_budget():
    b = record()
    f = forecast([b],b,[reading(14,1210)],{"target_units":"400"})
    assert f["method"] == "Meter pace" and f["price"] == 9000
    assert f["total"] == 450 and f["target"] == 400


def test_reversed_reading_is_excluded():
    b = record()
    f = forecast([b],b,[reading(3,1100),reading(10,1050)],{})
    assert f["elapsed"] == 0 and "decreased" in " ".join(f["notes"])


def test_solar_segregation():
    b = record(registers={"peak":30,"offpeak":470,"exported":350})
    f = forecast([b],b,[reading(4,1400)],{})
    assert f["total"] == 500 and f["rate"] is None and f["price"] == 6100
    assert not f["actual"] and f["estimate"] is None


def test_meter_only_and_no_record():
    assert "empty" in forecast([],None,[],{})
    f = forecast([],None,[reading(1,1120),reading(15,1260)],{"cycle_end_date":"2024-03-02"})
    assert f["total"] == 300 and f["price"] is None


def test_no_model_fallback(tmp_path,monkeypatch):
    monkeypatch.setattr("services.personal_forecast.MODEL",tmp_path/"missing.json")
    b = record()
    assert forecast([b],b,[],{})["total"] == 300


def test_no_forecast_below_recorded_use():
    assert predict({"weights":[-100,0,0,0,0,0]},10,90,7,2) == 90
    assert vector(10,0,0,2)[0] == 10
