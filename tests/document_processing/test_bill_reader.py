
import pymupdf
from modules.document_processing.bill_reader import extract_text


def test_extract_text_from_pdf(tmp_path):
    pdf_path = tmp_path / "sample.pdf"

    document = pymupdf.open()
    page = document.new_page()
    page.insert_text((72, 72), "LESCO Electricity Bill")
    document.save(pdf_path)
    document.close()

    result = extract_text(str(pdf_path))

    assert len(result) == 1
    assert "LESCO Electricity Bill" in result[0]
