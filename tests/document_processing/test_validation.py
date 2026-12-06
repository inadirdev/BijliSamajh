import pytest
from PIL import Image

from modules.document_processing.validation import validate_image, validate_pdf


def test_missing_file_is_rejected(tmp_path):
    with pytest.raises(ValueError, match="could not be found"):
        validate_pdf(str(tmp_path / "nothing.pdf"))


def test_non_pdf_extension_is_rejected(tmp_path):
    f = tmp_path / "bill.jpg"
    f.write_bytes(b"not a pdf")
    with pytest.raises(ValueError, match="Only PDF"):
        validate_pdf(str(f))


def test_empty_file_is_rejected(tmp_path):
    f = tmp_path / "empty.pdf"
    f.write_bytes(b"")
    with pytest.raises(ValueError, match="empty"):
        validate_pdf(str(f))


def test_oversized_file_is_rejected(tmp_path):
    f = tmp_path / "big.pdf"
    f.write_bytes(b"x" * 100)
    with pytest.raises(ValueError, match="larger"):
        validate_pdf(str(f), max_bytes=50)


def test_corrupt_pdf_is_rejected(tmp_path):
    f = tmp_path / "corrupt.pdf"
    f.write_bytes(b"this is not a real pdf")
    with pytest.raises(ValueError, match="not a readable PDF"):
        validate_pdf(str(f))


def test_valid_image_bill_is_accepted(tmp_path):
    image_path = tmp_path / "bill.png"
    Image.new("RGB", (200, 100), "white").save(image_path)
    assert validate_image(str(image_path))


def test_corrupt_image_bill_is_rejected(tmp_path):
    image_path = tmp_path / "bill.png"
    image_path.write_bytes(b"not an image")
    with pytest.raises(ValueError, match="not a readable image"):
        validate_image(str(image_path))