"""Builders for test files: real images and PDFs rendered with Pillow."""

import io

from PIL import Image, ImageDraw, ImageFont

PAPER_TEXT = [
    "EC3401 NETWORKS AND SECURITY",
    "PART A - (10 x 2 = 20 marks)",
    "1. Define a computer network.",
    "2. What is the purpose of the transport layer?",
    "PART B - (5 x 13 = 65 marks)",
    "11. (a) Explain the OSI reference model.",
    "(Or)",
    "(b) Compare circuit and packet switching.",
]


def text_page(lines: list[str] = PAPER_TEXT, width: int = 1700, angle: float = 0.0) -> Image.Image:
    img = Image.new("RGB", (width, 2200), "white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=40)
    y = 120
    for line in lines:
        draw.text((100, y), line, fill="black", font=font)
        y += 80
    if angle:
        img = img.rotate(angle, expand=False, fillcolor="white")
    return img


def png_bytes(img: Image.Image | None = None) -> bytes:
    buf = io.BytesIO()
    (img or text_page()).save(buf, format="PNG")
    return buf.getvalue()


def pdf_bytes(pages: int = 1) -> bytes:
    buf = io.BytesIO()
    imgs = [text_page() for _ in range(pages)]
    imgs[0].save(buf, format="PDF", save_all=True, append_images=imgs[1:])
    return buf.getvalue()
