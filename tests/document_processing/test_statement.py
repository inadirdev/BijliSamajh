import shutil
import pytest
import pymupdf

from modules.document_processing.bill_parser import parse_bill, _extract_labeled_fields


def test_conflicting_charges_and_ambiguous_dates():
    bill, evidence = _extract_labeled_fields("GST: 100\nGST: 200\nDue Date: 03/04/2026\nGST on FPA: 15")
    assert bill["charge_conflicts"] == ["gst"]
    assert not bill.get("charges")
    assert bill["due_date"] is None
    assert evidence["due_date"]["confidence"] == "uncertain"


@pytest.mark.skipif(not shutil.which("tesseract"), reason="requires local OCR")
@pytest.mark.parametrize("extension", ["png", "pdf"])
def test_real_ocr_on_rendered_statement(tmp_path, extension):
    path = tmp_path / ("sample." + extension)
    with pymupdf.open() as doc:
        page = doc.new_page(width=530, height=430)
        for i, line in enumerate(["Electricity Bill", "Units Consumed: 240", "Energy Charges: 5000",
                                  "Fixed Charges: 300", "Payable Amount: 5300"]):
            page.insert_text((40, 60 + i*60), line, fontsize=20)
        png = page.get_pixmap(dpi=200).tobytes("png")
    if extension == "png":
        path.write_bytes(png)
    else:
        with pymupdf.open() as scan:
            page = scan.new_page(width=530, height=430)
            page.insert_image(page.rect, stream=png)
            scan.save(path)
    bill = parse_bill(str(path))["bill"]
    assert bill["reported_units"] == 240
    assert bill["payable_amount"] == 5300
    assert bill["charges"] == {"energy": "5000", "fixed": "300"}


def test_native_pdf_columns(tmp_path):
    path = tmp_path / "columns.pdf"
    with pymupdf.open() as doc:
        page = doc.new_page()
        for y, headings, values in [
            (65, ["BILL MONTH", "READING DATE", "DUE DATE"], ["NOV 2026", "21 NOV 2026", "02 DEC 2026"]),
            (135, ["PREVIOUS", "PRESENT", "UNITS"], ["1400", "1680", "280"]),
        ]:
            for i, (label, value) in enumerate(zip(headings, values)):
                page.insert_text((40 + 160*i, y), label)
                page.insert_text((40 + 160*i, y + 20), value)
        doc.save(path)
    bill = parse_bill(str(path))["bill"]
    assert bill["billing_month"] == "2026-11"
    assert bill["due_date"] == "2026-12-02"
    assert bill["reading_date"] == "2026-11-21"
    assert (bill["previous_reading"], bill["current_reading"], bill["reported_units"]) == (1400, 1680, 280)


def test_net_meter_grid_checks_independent_totals_and_registers(monkeypatch):
    from modules.document_processing import grid
    from PIL import Image
    data = dict.fromkeys(grid.CELLS, "")
    data.update(solar="NetMetering", previous_reading="1050", current_reading="1150",
                offpeak="100", peak="8", prev_peak="200", present_peak="208",
                charge_energy="3200", charge_tax="550", current="3750",
                payable_amount="4,500", grand="4500", charge_fuel="750")
    monkeypatch.setattr(grid, "page_image", lambda path: Image.new("L", (800, 900)))
    monkeypatch.setattr(grid, "locate", lambda image: grid.CELLS)
    monkeypatch.setattr(grid, "read_cells", lambda *args, **kwargs: data)
    values, registers, charges, regions = grid.extract_grid("sample.png")
    assert registers == {"offpeak": 100, "peak": 8}
    assert values["previous_reading"] == 1050 and "reported_units" not in values
    assert charges["tax"] == "550" and "charge_tax" in regions
    data.update(previous_reading="2", grand="5100", current="3210")
    values, registers, charges, regions = grid.extract_grid("sample.png")
    assert "previous_reading" not in values and "payable_amount" not in values
    assert "charge_tax" not in regions and "energy" not in charges
