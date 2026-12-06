"""PyMuPDF text extraction. Owner: Nadir Hussain."""


"""PyMuPDF text extraction. Owner: Nadir Hussain."""

import pymupdf


def extract_text(file_path):
    """Return page-by-page selectable text."""
    pages = []

    with pymupdf.open(file_path) as document:
        for page in document:
            pages.append(page.get_text("text"))

    return pages
