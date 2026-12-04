"""PDF validation. Owner: Nadir Hussain."""

import os

MAX_UPLOAD_BYTES = 10 * 1024 * 1024  # 10 MB, matches config.py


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