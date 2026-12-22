"""Image pre-processing and (if Tesseract is installed) real OCR."""

import shutil

import numpy as np
import pytest

from app import ocr
from app.routers.papers import sniff
from app.splitter import split_questions
from tests.helpers import pdf_bytes, png_bytes, text_page

has_tesseract = shutil.which("tesseract") is not None


def test_sniff_uses_file_content_not_name() -> None:
    assert sniff(pdf_bytes()) == ("pdf", "application/pdf")
    assert sniff(png_bytes()) == ("png", "image/png")
    assert sniff(b"\xff\xd8\xff\xe0rest") == ("jpg", "image/jpeg")
    assert sniff(b"MZ\x90\x00 an .exe renamed to .pdf") is None


def test_count_pdf_pages_and_render() -> None:
    data = pdf_bytes(pages=3)
    assert ocr.count_pdf_pages(data) == 3
    assert len(ocr.pdf_to_images(data)) == 3


def test_broken_pdf_is_reported_as_unreadable() -> None:
    with pytest.raises(ocr.UnreadableFileError):
        ocr.count_pdf_pages(b"%PDF-1.7 this is not really a pdf")


@pytest.mark.parametrize("angle", [0.0, 3.0, -4.0])
def test_deskew_finds_rotation(angle: float) -> None:
    import cv2

    gray = cv2.cvtColor(np.array(text_page(angle=angle)), cv2.COLOR_RGB2GRAY)
    # PIL rotates counter-clockwise for positive angles; we must rotate back by -angle.
    assert ocr.estimate_skew(gray) == pytest.approx(-angle, abs=0.6)


def test_rotation_keeps_corners() -> None:
    """Question numbers sit at the left edge; straightening must not cut them off."""
    gray = np.full((400, 300), 255, np.uint8)
    gray[370:390, 5:25] = 0  # a "question number" in the bottom-left corner
    assert (ocr._rotate(gray, -5.0) < 128).sum() < 250  # old behaviour: half cut off
    rotated = ocr._rotate(gray, -5.0, expand=True)
    assert rotated.shape[0] > 400 and rotated.shape[1] > 300
    assert (rotated < 128).sum() == pytest.approx(400, rel=0.15)  # the whole mark survives


def test_preprocess_outputs_binary_image_and_upscales_small_photos() -> None:
    prepared = ocr.preprocess(text_page(width=800))
    assert prepared.view.width >= ocr.MIN_WIDTH
    assert set(np.unique(prepared.ocr)).issubset({0, 255})


def test_blank_page_has_no_skew() -> None:
    import cv2

    blank = cv2.cvtColor(np.array(text_page(lines=[])), cv2.COLOR_RGB2GRAY)
    assert ocr.estimate_skew(blank) == 0.0


@pytest.mark.skipif(not has_tesseract, reason="tesseract binary not installed")
def test_real_ocr_reads_and_splits_a_rendered_paper() -> None:
    prepared = ocr.preprocess(text_page(angle=2.0))
    lines = ocr.ocr_lines(prepared.ocr)
    labels = [q.label for q in split_questions(lines)]
    assert labels == ["1", "2", "11(a)", "11(b)"]
    assert all(line.confidence > 50 for line in lines)
