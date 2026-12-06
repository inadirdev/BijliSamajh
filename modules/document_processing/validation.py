"""PDF validation. Owner: Nadir Hussain."""

import os

from PIL import Image

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB, matches config.py
MAX_IMAGE_PIXELS = 40_000_000
SUPPORTED_IMAGE_EXTENSIONS = frozenset({".png", ".jpg", ".jpeg", ".webp", ".tif", ".tiff"})
SUPPORTED_BILL_EXTENSIONS = frozenset({".pdf", *SUPPORTED_IMAGE_EXTENSIONS})


def validate_pdf(file_path, max_bytes=MAX_UPLOAD_BYTES):
    """Raise ValueError with a clear message if the file cannot be used.

    Checks: file exists, is not empty, has a .pdf extension,
    is within the size limit, and opens as a PDF with at least one page.
    """
    if not isinstance(file_path, str) or not file_path:
        raise ValueError("No file was provided.")

    if not os.path.isfile(file_path):
        raise ValueError("The file could not be found.")

    if not file_path.lower().endswith(".pdf"):
        raise ValueError("Only PDF files are supported.")

    size = os.path.getsize(file_path)
    if size == 0:
        raise ValueError("The file is empty.")
    if size > max_bytes:
        raise ValueError("The file is larger than the 10 MB limit.")

    try:
        import pymupdf
        with pymupdf.open(file_path) as doc:
            if doc.page_count < 1:
                raise ValueError("The PDF has no pages.")
    except ValueError:
        raise
    except Exception:
        raise ValueError("The file is not a readable PDF.")

    return True


def validate_image(file_path, max_bytes=MAX_UPLOAD_BYTES):
    """Validate an image bill before OCR."""
    if not isinstance(file_path, str) or not file_path:
        raise ValueError("No file was provided.")
    if not os.path.isfile(file_path):
        raise ValueError("The file could not be found.")
    if os.path.splitext(file_path)[1].lower() not in SUPPORTED_IMAGE_EXTENSIONS:
        raise ValueError("Only PNG, JPEG, TIFF, and WebP images are supported.")

    size = os.path.getsize(file_path)
    if size == 0:
        raise ValueError("The file is empty.")
    if size > max_bytes:
        raise ValueError("The file is larger than the 10 MB limit.")

    try:
        with Image.open(file_path) as image:
            width, height = image.size
            image.verify()
        if width * height > MAX_IMAGE_PIXELS:
            raise ValueError("The image dimensions are too large to process.")
    except ValueError:
        raise
    except (OSError, Image.DecompressionBombError) as error:
        raise ValueError("The file is not a readable image.") from error

    return True


def validate_bill_file(file_path, max_bytes=MAX_UPLOAD_BYTES):
    """Validate a supported bill PDF or image."""
    if not isinstance(file_path, str) or not file_path:
        raise ValueError("No file was provided.")
    extension = os.path.splitext(file_path)[1].lower()
    if extension == ".pdf":
        return validate_pdf(file_path, max_bytes)
    if extension in SUPPORTED_IMAGE_EXTENSIONS:
        return validate_image(file_path, max_bytes)
    raise ValueError("Choose a PDF, PNG, JPEG, TIFF, or WebP bill image.")