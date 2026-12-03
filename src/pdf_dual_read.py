"""Compare a PDF text layer with a second OCR read.

A missing OCR tool stays a visible second read. It is not copied from the
text layer, and a disagreement is a confirmation item.
"""

from __future__ import annotations

import io
import shutil


def dual_read_report(text_layer: str, ocr_text: str, *, ocr_available: bool) -> dict:
    """Return both reads. Disagreement is explicit. OCR is never invented."""
    layer = text_layer or ""
    second = ocr_text or "" if ocr_available else ""
    disagree = bool(ocr_available) and layer.strip() != second.strip()
    return {
        "text_layer": layer,
        "ocr": second,
        "ocr_available": bool(ocr_available),
        "disagree": disagree,
    }


def text_layer_from_pdf(data: bytes) -> str:
    """Extract the PDF text layer. An unreadable file is an empty layer."""
    try:
        import pypdf
    except ImportError:
        return ""
    try:
        reader = pypdf.PdfReader(io.BytesIO(data))
    except Exception:
        return ""
    parts: list[str] = []
    for page in reader.pages:
        try:
            parts.append(page.extract_text() or "")
        except Exception:
            parts.append("")
    return "\n".join(parts)


def ocr_from_pdf(data: bytes) -> tuple[str, bool]:
    """Return (text, available). Unavailable means the tool is not installed."""
    if shutil.which("tesseract") is None:
        return "", False
    try:
        import importlib

        pytesseract = importlib.import_module("pytesseract")
        pdf2image = importlib.import_module("pdf2image")
    except ImportError:
        return "", False
    try:
        images = pdf2image.convert_from_bytes(data)
        text = "\n".join(pytesseract.image_to_string(image) for image in images)
    except Exception:
        return "", False
    return text, True


def compare_pdf_bytes(data: bytes) -> dict:
    """Read both layers from PDF bytes. Neither read overwrites the other."""
    layer = text_layer_from_pdf(data)
    ocr_text, available = ocr_from_pdf(data)
    return dual_read_report(layer, ocr_text, ocr_available=available)
