import os
from PIL import ImageFont

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FONT_DIR = os.path.join(ROOT_DIR, "assets", "fonts")
ART_PATH = os.path.join(ROOT_DIR, "web", "dashboard", "assets", "emojis", "ayaka_model.png")


def load_font(weight: str, size: int):
    """Tải font Be Vietnam Pro đi kèm repo (hỗ trợ đầy đủ tiếng Việt)."""
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, f"BeVietnamPro-{weight}.ttf"), size)
    except Exception:
        try:
            return ImageFont.load_default(size=size)
        except TypeError:
            return ImageFont.load_default()


def fit_text(draw, text: str, weight: str, max_size: int, min_size: int, max_width: int):
    """Thu nhỏ cỡ chữ cho vừa khung, nếu vẫn dài thì cắt kèm dấu …"""
    for size in range(max_size, min_size - 1, -2):
        font = load_font(weight, size)
        if draw.textlength(text, font=font) <= max_width:
            return text, font
    font = load_font(weight, min_size)
    while text and draw.textlength(text + "…", font=font) > max_width:
        text = text[:-1]
    return text + "…", font
