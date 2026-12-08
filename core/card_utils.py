import logging
import os
from io import BytesIO
from typing import Optional
from PIL import Image, ImageDraw, ImageFont

logger = logging.getLogger("AyakaCardUtils")
RGBColor = tuple[int, int, int]
RGBAColor = tuple[int, int, int, int]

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


def draw_horizontal_gradient(width: int, height: int, stops: list[tuple[float, RGBColor]]) -> Image.Image:
    """Tạo nền gradient ngang mượt mà theo danh sách điểm dừng màu RGB."""
    grad = Image.new("RGB", (width, 1))
    for x in range(width):
        t = x / max(1, width - 1)
        for (t0, c0), (t1, c1) in zip(stops, stops[1:]):
            if t0 <= t <= t1:
                k = (t - t0) / max(1e-6, t1 - t0)
                grad.putpixel(
                    (x, 0),
                    (
                        int(c0[0] + (c1[0] - c0[0]) * k),
                        int(c0[1] + (c1[1] - c0[1]) * k),
                        int(c0[2] + (c1[2] - c0[2]) * k),
                    ),
                )
                break
    return grad.resize((width, height)).convert("RGBA")


def composite_ayaka_art(card: Image.Image, scale_factor: float = 1.5, fade_ratio: float = 0.6, max_alpha: int = 220) -> None:
    """Ghép minh họa Ayaka bên phải thẻ, làm mờ dần sang trái."""
    width, height = card.size
    try:
        if not os.path.exists(ART_PATH):
            return
        art = Image.open(ART_PATH).convert("RGBA")
        scale = (height * scale_factor) / art.height
        art = art.resize((int(art.width * scale), int(art.height * scale)), Image.Resampling.LANCZOS)
        top = int(art.height * 0.08)
        art = art.crop((0, top, art.width, top + height))
        fade = Image.new("L", art.size, 0)
        fd = ImageDraw.Draw(fade)
        fade_w = max(1.0, art.width * fade_ratio)
        for x in range(art.width):
            fd.line([(x, 0), (x, height)], fill=int(max_alpha * min(1.0, (x / fade_w) ** 1.6)))
        art.putalpha(Image.composite(art.getchannel("A"), Image.new("L", art.size, 0), fade))
        card.alpha_composite(art, (width - art.width + 30, 0))
    except Exception as e:
        logger.warning(f"Lỗi load art cho card: {e}")


def draw_avatar_with_ring(
    card: Image.Image,
    avatar_bytes: Optional[bytes],
    cx: int,
    cy: int,
    size: int,
    ring_pad: int,
    glow_rgba: RGBAColor,
    ring_colors: tuple[RGBAColor, RGBAColor],
    blur_radius: float = 16.0,
) -> None:
    """Vẽ avatar bo tròn kèm vòng sáng gradient và hiệu ứng glow xung quanh."""
    from PIL import ImageFilter

    width, height = card.size
    ring = size + ring_pad
    glow = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    glow_pad = max(10, ring_pad)
    ImageDraw.Draw(glow).ellipse(
        (cx - ring // 2 - glow_pad, cy - ring // 2 - glow_pad, cx + ring // 2 + glow_pad, cy + ring // 2 + glow_pad),
        fill=glow_rgba,
    )
    card.alpha_composite(glow.filter(ImageFilter.GaussianBlur(blur_radius)))

    ring_img = Image.new("RGBA", (ring, ring), (0, 0, 0, 0))
    rg = Image.linear_gradient("L").rotate(45).resize((ring, ring))
    ring_color = Image.composite(
        Image.new("RGBA", (ring, ring), ring_colors[0]),
        Image.new("RGBA", (ring, ring), ring_colors[1]),
        rg,
    )
    ring_mask = Image.new("L", (ring, ring), 0)
    ImageDraw.Draw(ring_mask).ellipse((0, 0, ring - 1, ring - 1), fill=255)
    ring_img.paste(ring_color, (0, 0), ring_mask)
    card.alpha_composite(ring_img, (cx - ring // 2, cy - ring // 2))

    avatar = None
    if avatar_bytes:
        try:
            avatar = Image.open(BytesIO(avatar_bytes)).convert("RGBA")
        except Exception:
            avatar = None
    if avatar is None:
        avatar = Image.new("RGBA", (size, size), (88, 101, 242, 255))

    avatar = avatar.resize((size * 2, size * 2), Image.Resampling.LANCZOS)
    mask = Image.new("L", (size * 2, size * 2), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size * 2 - 1, size * 2 - 1), fill=255)
    avatar.putalpha(mask)
    avatar = avatar.resize((size, size), Image.Resampling.LANCZOS)
    card.alpha_composite(avatar, (cx - size // 2, cy - size // 2))
