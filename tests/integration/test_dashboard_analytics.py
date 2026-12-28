from services.dashboard import dashboard


def bill(i, month, units=None, days=30, **extra):
    return dict(id=i, billing_month=month, reported_units=units, billing_days=days, **extra)


def test_comparison_normalizes_days_and_skips_gaps():
    before = bill(1, "2026-01", 300)
    after = bill(2, "2026-02", 336, 28)
    assert dashboard([after, before])["delta"] == "+20.0% vs 2026-01"
    assert dashboard([before, bill(3, "2026-04", 400)])["delta"] is None


def test_period_selection_excludes_duplicate_and_undated_bills():
    data = dashboard([bill(3, "", 21), bill(1, "2026-01", 13),
                      bill(2, "2026-01", 0), bill(4, "2026-03", 50)], 2)
    assert [row["units"] for row in data["chart"]["rows"]] == [0]
    assert data["latest"]["id"] == 2


def test_solar_charges_and_missing_consumption():
    data = dashboard([bill(1, "2026-01", registers={"peak":20,"offpeak":70,"exported":110},
                           payable_amount=950, charges={"energy":"1000","fuel":"-50"})])
    assert data["grid_total"] == 90
    assert data["rate"] is None
    assert data["charges"]["difference"] == 0
    assert data["chart"]["rows"][0]["units"] is None
    assert dashboard([bill(2, "2026-02", registers={"peak":10})])["grid_total"] is None
