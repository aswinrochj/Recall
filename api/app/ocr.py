"""Turn uploaded files into page images, clean them up, and read them with Tesseract.

Pre-processing (OpenCV), in order:
  1. grayscale            - colour adds nothing for printed text
  2. upscale small images - Tesseract works best at roughly 300 DPI
  3. deskew               - rotate so text lines are horizontal (projection-profile search);
                            the canvas grows so no corner (question numbers!) is cut off
  4. denoise              - a median blur removes salt-and-pepper scanner noise
  5. adaptive threshold   - black text on white even with uneven phone-camera lighting
"""

import io
from dataclasses import dataclass

import cv2
import numpy as np
import pypdfium2 as pdfium
import pytesseract
from PIL import Image

from app.splitter import Line

PDF_DPI = 300
MIN_WIDTH = 1600
TESSERACT_CONFIG = "--oem 1 --psm 4"  # LSTM engine; one column of text of varying sizes
OCR_PADDING = 60  # white border: Tesseract often drops characters that touch the image edge


class UnreadableFileError(ValueError):
    pass


# ---------- Files -> page images ----------


def count_pdf_pages(data: bytes) -> int:
    try:
        pdf = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        raise UnreadableFileError("This PDF could not be opened") from exc
    try:
        return len(pdf)
    finally:
        pdf.close()


def pdf_to_images(data: bytes) -> list[Image.Image]:
    pdf = pdfium.PdfDocument(data)
    try:
        return [page.render(scale=PDF_DPI / 72).to_pil().convert("RGB") for page in pdf]
    finally:
        pdf.close()


def load_image(data: bytes) -> Image.Image:
    try:
        img = Image.open(io.BytesIO(data))
        img.load()
    except Exception as exc:
        raise UnreadableFileError("This image could not be opened") from exc
    return img.convert("RGB")


# ---------- Pre-processing ----------


def _rotate(gray: np.ndarray, angle: float, expand: bool = False) -> np.ndarray:
    """Rotate around the centre. With expand=True the canvas grows so no corner is cut off
    (question numbers sit at the left edge, so cropping them would break splitting)."""
    h, w = gray.shape
    matrix = cv2.getRotationMatrix2D((w / 2, h / 2), angle, 1.0)
    size = (w, h)
    if expand:
        cos, sin = abs(matrix[0, 0]), abs(matrix[0, 1])
        size = (int(h * sin + w * cos), int(h * cos + w * sin))
        matrix[0, 2] += size[0] / 2 - w / 2
        matrix[1, 2] += size[1] / 2 - h / 2
    return cv2.warpAffine(
        gray, matrix, size, flags=cv2.INTER_CUBIC, borderMode=cv2.BORDER_REPLICATE
    )


def estimate_skew(gray: np.ndarray, max_angle: float = 10.0, step: float = 0.5) -> float:
    """Angle (degrees) that makes text lines horizontal.

    When lines are horizontal, the row sums of ink are 'peaky' (ink rows vs blank rows), so
    their variance is highest. We try angles on a small copy and keep the best one.
    """
    scale = 800 / max(gray.shape[1], 1)
    small = cv2.resize(gray, None, fx=min(scale, 1.0), fy=min(scale, 1.0))
    ink = cv2.threshold(small, 0, 255, cv2.THRESH_BINARY_INV | cv2.THRESH_OTSU)[1]
    if cv2.countNonZero(ink) < 100:
        return 0.0
    best_angle, best_score = 0.0, -1.0
    for angle in np.arange(-max_angle, max_angle + step / 2, step):
        rows = _rotate(ink, float(angle)).sum(axis=1, dtype=np.float64)
        score = float(np.var(rows))
        if score > best_score:
            best_angle, best_score = float(angle), score
    return best_angle


@dataclass
class Prepared:
    view: Image.Image  # deskewed grayscale, shown to the reviewer
    ocr: np.ndarray  # binarised, given to Tesseract
    skew: float


def preprocess(img: Image.Image) -> Prepared:
    gray = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2GRAY)
    if gray.shape[1] < MIN_WIDTH:
        factor = MIN_WIDTH / gray.shape[1]
        gray = cv2.resize(gray, None, fx=factor, fy=factor, interpolation=cv2.INTER_CUBIC)
    skew = estimate_skew(gray)
    if abs(skew) >= 0.25:
        gray = _rotate(gray, skew, expand=True)
    denoised = cv2.medianBlur(gray, 3)
    binary = cv2.adaptiveThreshold(
        denoised, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 15
    )
    return Prepared(view=Image.fromarray(gray), ocr=binary, skew=skew)


# ---------- OCR ----------


def ocr_lines(binary: np.ndarray) -> list[Line]:
    """Tesseract words grouped back into lines, each with its average word confidence."""
    padded = cv2.copyMakeBorder(binary, *(OCR_PADDING,) * 4, cv2.BORDER_CONSTANT, value=255)
    data = pytesseract.image_to_data(
        padded, lang="eng", config=TESSERACT_CONFIG, output_type=pytesseract.Output.DICT
    )
    lines: dict[tuple[int, int, int], list[tuple[str, float]]] = {}
    for i, word in enumerate(data["text"]):
        conf = float(data["conf"][i])
        if conf < 0 or not word.strip():
            continue  # -1 = layout box, not a word
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append((word, conf))
    out = []
    for key in sorted(lines):
        words = lines[key]
        out.append(Line(" ".join(w for w, _ in words), sum(c for _, c in words) / len(words)))
    return out
