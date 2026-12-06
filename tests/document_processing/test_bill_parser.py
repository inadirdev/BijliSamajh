import pymupdf
from PIL import Image
from unittest.mock import patch

from modules.document_processing.bill_parser import parse_bill


def ocr_page(text, words=()):
    return {
        "text": text,
        "words": list(words),
        "width": 1000,
        "height": 1200,
    }


def word(text, left, top, line_num, width=40, height=16):
    return {
        "text": text,
        "left": left,
        "top": top,
        "width": width,
        "height": height,
        "block_num": 1,
        "par_num": 1,
        "line_num": line_num,
    }


def create_text_pdf(path, text):
    document = pymupdf.open()
    page = document.new_page()
    page.insert_textbox(pymupdf.Rect(50, 50, 550, 750), text)
    document.save(path)
    document.close()


def test_parser_extracts_common_fields_without_marking_verified(tmp_path):
    path = tmp_path / "sample.pdf"
    create_text_pdf(path, """Previous Reading: 12,500
Current Reading: 12,740
Units Consumed: 240
Billing Start Date: 01/11/2026
Billing End Date: 30/11/2026
Payable Amount: Rs. 8,650.00""")
    result = parse_bill(str(path))
    assert result["bill"]["previous_reading"] == 12500
    assert result["bill"]["current_reading"] == 12740
    assert result["bill"]["reported_units"] == 240
    assert result["bill"]["billing_start"] == "2026-11-01"
    assert result["bill"]["billing_end"] == "2026-11-30"
    assert result["bill"]["payable_amount"] == 8650
    assert result["bill"]["verified"] is False
    assert "tariff_label" not in result["review_required"]


def test_parser_returns_missing_fields_for_review(tmp_path):
    path = tmp_path / "partial.pdf"
    create_text_pdf(path, "Electricity bill\nUnits Consumed: 150")
    result = parse_bill(str(path))
    assert result["bill"]["reported_units"] == 150
    assert result["bill"]["payable_amount"] is None
    assert "payable_amount" in result["review_required"]
    assert result["errors"] == []
    assert result["bill"]["verified"] is False


def test_parser_reports_when_no_supported_fields_are_recognized(tmp_path):
    path = tmp_path / "unsupported-layout.pdf"
    create_text_pdf(path, "Electricity Distribution Company")
    with patch(
        "modules.document_processing.bill_parser.ocr_pdf_with_layout",
        return_value=[],
    ):
        result = parse_bill(str(path))
    assert result["errors"] == [
        "No supported labelled fields were recognized; the bill layout has not been selected/configured."
    ]


def test_scanned_pdf_uses_ocr_fallback(tmp_path):
    path = tmp_path / "scanned.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()
    with patch(
        "modules.document_processing.bill_parser.ocr_pdf_with_layout",
        return_value=[ocr_page("Units Consumed: 50")],
    ):
        result = parse_bill(str(path))
    assert result["extraction_metadata"]["method"] == "ocr"
    assert result["bill"]["reported_units"] == 50


def test_image_bill_uses_ocr_without_pdf_text_extraction(tmp_path):
    path = tmp_path / "bill.png"
    Image.new("RGB", (200, 100), "white").save(path)
    with patch(
        "modules.document_processing.bill_parser.ocr_image_with_layout",
        return_value=[ocr_page("Units Consumed: 75")],
    ):
        result = parse_bill(str(path))
    assert result["extraction_metadata"]["method"] == "ocr"
    assert result["bill"]["reported_units"] == 75
    assert result["bill"]["verified"] is False


def test_ocr_is_attempted_when_selectable_text_has_no_supported_labels(tmp_path):
    path = tmp_path / "unlabelled-text.pdf"
    create_text_pdf(path, "Electricity Distribution Company")
    with patch(
        "modules.document_processing.bill_parser.ocr_pdf_with_layout",
        return_value=[ocr_page("Units Consumed: 72")],
    ):
        result = parse_bill(str(path))
    assert result["extraction_metadata"]["method"] == "ocr"
    assert result["bill"]["reported_units"] == 72
    assert result["bill"]["verified"] is False


def test_extraction_evidence_marks_generic_units_as_uncertain(tmp_path):
    path = tmp_path / "generic-units.pdf"
    create_text_pdf(path, "Units: 72")
    result = parse_bill(str(path))
    assert result["extraction_metadata"]["field_evidence"]["reported_units"]["confidence"] == "medium"
    assert "verify" in result["extraction_metadata"]["field_evidence"]["reported_units"]["reason"]


def test_billing_period_date_order_uses_unambiguous_paired_date(tmp_path):
    path = tmp_path / "period.pdf"
    create_text_pdf(path, "Billing Period: 01/11/2026 to 30/11/2026\nUnits Consumed: 50")
    result = parse_bill(str(path))
    assert result["bill"]["billing_start"] == "2026-11-01"
    assert result["bill"]["billing_end"] == "2026-11-30"


def test_ambiguous_dates_are_left_for_human_review(tmp_path):
    path = tmp_path / "ambiguous-date.pdf"
    create_text_pdf(path, "Billing Start Date: 01/02/2026\nUnits Consumed: 50")
    with patch("modules.document_processing.bill_parser.ocr_pdf_with_layout", return_value=[]):
        result = parse_bill(str(path))
    assert result["bill"]["billing_start"] is None
    assert result["extraction_metadata"]["field_evidence"]["billing_start"]["confidence"] == "uncertain"


def test_lesco_net_metering_does_not_guess_reported_units(tmp_path):
    path = tmp_path / "lesco-net-metering.pdf"
    create_text_pdf(path, """LESCO
NET METERING
Units: 999
Import kWh: 300
Export kWh: 120
Net kWh: 180
""")
    result = parse_bill(str(path))
    assert result["bill"]["provider_format"] == "lesco_net_metering"
    assert result["bill"]["reported_units"] is None
    assert "reported_units" in result["review_required"]
    assert result["bill"]["verified"] is False


def test_lesco_payable_amount_must_be_spatially_associated_with_due_label(tmp_path):
    path = tmp_path / "scanned-lesco.pdf"
    document = pymupdf.open()
    document.new_page()
    document.save(path)
    document.close()
    text = "LESCO\nNET METERING\nPAYABLE WITHIN\nDUE DATE\n"
    words = [
        word("PAYABLE", 500, 400, 1, width=70),
        word("WITHIN", 575, 400, 1, width=60),
        word("DUE", 500, 420, 2),
        word("DATE", 545, 420, 2),
        word("12,345", 500, 455, 3, width=70),
        word("2026", 800, 455, 3),
    ]
    with patch(
        "modules.document_processing.bill_parser.ocr_pdf_with_layout",
        return_value=[ocr_page(text, words)],
    ):
        result = parse_bill(str(path))
    assert result["bill"]["payable_amount"] == 12345
    assert result["extraction_metadata"]["field_evidence"]["payable_amount"]["confidence"] == "medium"