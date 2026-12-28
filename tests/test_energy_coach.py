from services.energy_coach import coach


def bill(i, units, **fields):
    return dict(id=i, billing_month=f"2025-{i:02d}", billing_days=30,
                reported_units=units, **fields)


def test_real_forests_and_selection():
    first, second, later = bill(1,300), bill(2,310), bill(3,90000)
    screen = coach([first,second,later], second, {})
    assert screen == coach([first,second], second, {})
    assert screen["cities"] == 6 and "2025-01" in screen["comparison"]
    assert coach([first,second,later], later, {})["flagged"]
    assert "comparison" not in coach([first,later], later, {})
    assert "comparison" not in coach([bill(1,300,tariff_label="B"),second], second, {})


def test_screen_exclusions_and_target():
    b = bill(1,300)
    for overrides in [dict(billing_days=15),dict(reported_units=None),dict(billing_month=None),
                      dict(registers={"peak":20,"offpeak":40})]:
        assert "skip" in coach([], {**b,**overrides}, {})
    plan = coach([b], b, dict(remaining=10, used=200, total=300, target=270))
    assert "7.00 kWh/day" in plan["advice"][0]
    assert coach([], None, {}) == {}
