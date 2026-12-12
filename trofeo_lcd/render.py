"""Draw a theme: background + optional mask, then text elements on top."""
from __future__ import annotations

from io import BytesIO

from PIL import Image, ImageDraw, ImageFont

from .panel import MAX_JPEG_BYTES


class Theme:
    def __init__(self, cfg: dict, size: tuple[int, int]) -> None:
        base = Image.open(cfg["background"]).convert("RGB")
        if base.size != size:
            base = base.resize(size, Image.Resampling.LANCZOS)
        if cfg.get("mask"):
            mask = Image.open(cfg["mask"]).convert("RGBA")
            cx, cy = cfg.get("mask_center", (size[0] // 2, size[1] // 2))
            base.paste(mask, (cx - mask.width // 2, cy - mask.height // 2), mask)
        self.base = base
        self.elements = []
        for el in cfg["elements"]:
            px = round(el["size_pt"] * 96 / 72)  # TRCC stores GDI+ point sizes
            font = ImageFont.truetype(el["font"], px, index=el.get("font_index", 0))
            self.elements.append((el, font))

    def texts(self, readings: dict[str, float | None]) -> tuple[str, ...]:
        out = []
        for el, _ in self.elements:
            if "metric" in el:
                value = readings.get(el["metric"])
                out.append(el["format"].format(value) if value is not None else el.get("missing", "--"))
            else:
                out.append(el["text"])
        return tuple(out)

    def draw(self, texts: tuple[str, ...]) -> Image.Image:
        im = self.base.copy()
        pen = ImageDraw.Draw(im)
        for (el, font), text in zip(self.elements, texts):
            pen.text((el["x"], el["y"]), text, font=font, fill=el["color"], anchor=el.get("anchor", "mm"))
        return im


def encode(im: Image.Image, rotation: int, quality: int) -> bytes:
    if rotation % 360 == 180:
        im = im.transpose(Image.Transpose.ROTATE_180)
    for q in (quality, 80, 70, 60):
        buf = BytesIO()
        im.save(buf, "JPEG", quality=q)
        if buf.tell() < MAX_JPEG_BYTES:
            return buf.getvalue()
    raise ValueError("frame will not fit under the panel's JPEG size limit")
