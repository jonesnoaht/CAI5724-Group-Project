"""PDF text-layer and OCR comparison stays a confirmation item."""

from src.pdf_dual_read import dual_read_report


def test_disagreement_is_not_a_silent_winner():
    report = dual_read_report("age 62", "age 26", ocr_available=True)
    assert report["text_layer"] == "age 62"
    assert report["ocr"] == "age 26"
    assert report["disagree"] is True


def test_missing_ocr_is_not_copied_from_the_text_layer():
    report = dual_read_report("age 62", "", ocr_available=False)
    assert report["ocr"] == ""
    assert report["ocr_available"] is False
    assert report["disagree"] is False
