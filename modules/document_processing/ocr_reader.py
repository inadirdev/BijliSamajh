"""OCR fallback for scanned PDFs (Tesseract). Owner: Nadir Hussain.
Configure the Tesseract path via environment/config, never hard-code it."""

import os
import re
from .providers import detect

import pymupdf
import pytesseract
from PIL import Image, ImageEnhance, ImageOps
from io import BytesIO


def ocr_pdf(file_path):
    """Render each PDF page and return OCR text page by page."""
    tesseract_cmd = os.environ.get("TESSERACT_CMD")
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd

    pages = []
    with pymupdf.open(file_path) as document:
        for page in document:
            image_bytes = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY, alpha=False).tobytes("png")
            with Image.open(BytesIO(image_bytes)) as source:
                image = ImageOps.autocontrast(source.convert("L"))
                image = ImageEnhance.Contrast(image).enhance(1.5)
                pages.append(pytesseract.image_to_string(image, config="--oem 3 --psm 3"))
    return pages


def ocr_pdf_with_layout(file_path):
    """Return OCR text and word bounding boxes for each PDF page."""
    _configure_tesseract()
    pages = []
    with pymupdf.open(file_path) as document:
        for page in document:
            image_bytes = page.get_pixmap(dpi=300, colorspace=pymupdf.csGRAY, alpha=False).tobytes("png")
            with Image.open(BytesIO(image_bytes)) as source:
                pages.append(_ocr_image_with_layout(source))
    return pages


def ocr_image_with_layout(file_path):
    """Return OCR text and word bounding boxes for a bill image."""
    _configure_tesseract()
    with Image.open(file_path) as source:
        return [_ocr_image_with_layout(source)]


def _configure_tesseract():
    tesseract_cmd = os.environ.get("TESSERACT_CMD")
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd


def _ocr_image_with_layout(source):
    image = ImageOps.exif_transpose(source).convert("L")
    if image.width < 1500 and image.height < 2400:
        scale = min(2, 1500 / image.width)
        image = image.resize((round(image.width * scale), round(image.height * scale)), Image.Resampling.LANCZOS)
    image = ImageOps.autocontrast(image, cutoff=0.2)
    primary = _read_layout(image, 3)
    if _quality(primary) < 8:
        # Sparse segmentation keeps independent cells in dense bilingual tables.
        try:
            retry = _read_layout(image.point(lambda v: 255 if v > 175 else 0), 11)
        except (RuntimeError, OSError):
            return primary
        if _quality(retry) > _quality(primary):
            return retry
    return primary


def _quality(page):
    text = page["text"].lower()
    labels = set(re.findall(r"\b(?:previous|present|reading|units|tariff|payable|due|month|charges|gst|arrears|consumed)\b",text))
    numbers = re.findall(r"\b\d{1,8}\b",text)
    return len(labels) + min(len(numbers), 4)/2 + 2*bool(detect(text))


def _read_layout(image, mode):
    data = pytesseract.image_to_data(
        image, config=f"--oem 3 --psm {mode}",
        output_type=pytesseract.Output.DICT, timeout=35,
    )
    lines = {}
    words = []
    for index, value in enumerate(data["text"]):
        text = value.strip()
        if not text:
            continue
        key = (data["block_num"][index], data["par_num"][index], data["line_num"][index])
        lines.setdefault(key, []).append(text)
        words.append({
            "text": text,
            "left": data["left"][index],
            "top": data["top"][index],
            "width": data["width"][index],
            "height": data["height"][index],
            "block_num": key[0],
            "par_num": key[1],
            "line_num": key[2],
        })
    return {
        "text": "\n".join(" ".join(line) for line in lines.values()),
        "words": words,
        "width": image.width,
        "height": image.height,
    }
