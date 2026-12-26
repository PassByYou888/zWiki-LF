#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Generate the complete zWiki-LF icon family (ICO + PNG + SVG).

Icons are drawn procedurally with Pillow at 4x supersampling; no AI image
generator is involved.  Run from the repo root:

    python installer/icons/generate_icons.py

Outputs:
  installer/icons/*.ico             Windows multi-size icons (16..256 px)
  web/static/icon.svg               master web icon
  web/static/icon-192.png           PWA / Android icon
  web/static/icon-512.png           PWA / Android icon
  web/static/apple-touch-icon.png   iOS home screen icon (180 px)
  web/static/favicon-32.png         browser favicon
  web/static/favicon-16.png         browser favicon
"""
from __future__ import annotations

import math
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

ROOT = Path(__file__).resolve().parents[2]
ICON_DIR = ROOT / "installer" / "icons"
STATIC_DIR = ROOT / "web" / "static"
SCALE = 4
BASE = 256 * SCALE


def _font(size: int, bold: bool = True):
    candidates = []
    windir = os.environ.get("WINDIR") or os.environ.get("SystemRoot") or ""
    if windir:
        fonts = Path(windir) / "Fonts"
        candidates.extend([
            str(fonts / ("segoeuib.ttf" if bold else "segoeui.ttf")),
            str(fonts / ("arialbd.ttf" if bold else "arial.ttf")),
        ])
    candidates.extend([
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ])
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except Exception:
            continue
    return ImageFont.load_default()


def _gradient(c1, c2):
    img = Image.new("RGBA", (BASE, BASE), c1 + (255,))
    top = Image.new("RGBA", (BASE, BASE), c2 + (255,))
    mask = Image.new("L", (BASE, BASE), 0)
    md = ImageDraw.Draw(mask)
    for y in range(BASE):
        value = int(255 * (y / max(1, BASE - 1)))
        md.line([(0, y), (BASE, y)], fill=value)
    img.paste(top, (0, 0), mask)
    # Soft diagonal sheen for depth.
    sheen = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    sd = ImageDraw.Draw(sheen)
    sd.polygon([(0, 0), (int(BASE * 0.62), 0), (int(BASE * 0.28), BASE), (0, BASE)],
               fill=(255, 255, 255, 26))
    img = Image.alpha_composite(img, sheen)
    # Rounded-square mask (Windows 11 style radius).
    mask = Image.new("L", (BASE, BASE), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, BASE - 1, BASE - 1], radius=int(BASE * 0.22), fill=255)
    out = Image.new("RGBA", (BASE, BASE), (0, 0, 0, 0))
    out.paste(img, (0, 0), mask)
    return out


def _shadowed(base: Image.Image, draw_fn, shadow=(0, 0, 0, 48), offset=(0, 14), blur=16):
    # Glyphs are authored on a 256 px grid; upscale to the 1024 px supersample
    # canvas before compositing so every motif fills the rounded square.
    layer = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer), shadow=True)
    layer = layer.resize((BASE, BASE), Image.LANCZOS).filter(ImageFilter.GaussianBlur(blur))
    shifted = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shifted.paste(layer, offset)
    base = Image.alpha_composite(base, shifted)
    fg = Image.new("RGBA", (256, 256), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(fg), shadow=False)
    fg = fg.resize((BASE, BASE), Image.LANCZOS)
    return Image.alpha_composite(base, fg)


def _doc(draw, x, y, w, h, fill=(255, 255, 255, 245), fold=True):
    r = int(w * 0.10)
    draw.rounded_rectangle([x, y, x + w, y + h], radius=r, fill=fill)
    if fold:
        cut = int(w * 0.26)
        draw.polygon([(x + w - cut, y), (x + w, y + cut), (x + w - cut, y + cut)],
                     fill=(191, 219, 254, 255))


def _glyph_brand(draw, shadow=False):
    fill = (15, 23, 42, 55) if shadow else (255, 255, 255, 248)
    _doc(draw, 54, 38, 148, 176, fill=fill)
    if shadow:
        return
    f = _font(112)
    draw.text((128, 118), "Z", font=f, anchor="mm", fill=(37, 99, 235, 255))
    for i, yy in enumerate((148, 170, 192)):
        draw.rounded_rectangle([78, yy, 78 + (92 if i < 2 else 66), yy + 9], radius=5,
                               fill=(96, 165, 250, 255))
    # Network node badge.
    draw.ellipse([168, 166, 226, 224], fill=(14, 165, 233, 255), outline=(255, 255, 255, 255), width=8)
    for a in (0, 120, 240):
        cx = 197 + int(15 * math.cos(math.radians(a - 90)))
        cy = 195 + int(15 * math.sin(math.radians(a - 90)))
        draw.ellipse([cx - 5, cy - 5, cx + 5, cy + 5], fill=(255, 255, 255, 255))
    draw.line([(197, 195), (197, 181)], fill=(255, 255, 255, 255), width=4)
    draw.line([(197, 195), (209, 203)], fill=(255, 255, 255, 255), width=4)
    draw.line([(197, 195), (185, 203)], fill=(255, 255, 255, 255), width=4)


def _glyph_studio(draw, shadow=False):
    fill = (15, 23, 42, 55) if shadow else (255, 255, 255, 248)
    _doc(draw, 48, 38, 144, 178, fill=fill)
    if shadow:
        return
    for i, yy in enumerate((104, 132, 160)):
        draw.rounded_rectangle([74, yy, 74 + (90 if i < 2 else 62), yy + 10], radius=5,
                               fill=(14, 165, 233, 255))
    # Pencil.
    draw.polygon([(176, 70), (218, 112), (132, 198), (90, 208), (100, 166)],
                 fill=(37, 99, 235, 255), outline=(255, 255, 255, 255))
    draw.polygon([(90, 208), (100, 166), (132, 198)], fill=(191, 219, 254, 255))
    draw.line([(160, 92), (198, 130)], fill=(255, 255, 255, 255), width=8)


def _glyph_submitter(draw, shadow=False):
    fill = (6, 78, 59, 55) if shadow else (255, 255, 255, 246)
    # Tray.
    draw.rounded_rectangle([42, 144, 214, 214], radius=26, fill=fill)
    if shadow:
        return
    draw.rounded_rectangle([64, 166, 192, 192], radius=12, fill=(16, 185, 129, 255))
    # Up arrow.
    draw.rounded_rectangle([116, 52, 140, 162], radius=12, fill=(255, 255, 255, 250))
    draw.polygon([(128, 28), (186, 96), (70, 96)], fill=(255, 255, 255, 250))


def _glyph_review(draw, shadow=False):
    fill = (120, 53, 15, 55) if shadow else (255, 255, 255, 248)
    _doc(draw, 58, 38, 140, 180, fill=fill)
    if shadow:
        return
    draw.rounded_rectangle([94, 26, 162, 56], radius=14, fill=(234, 88, 12, 255))
    draw.line([(96, 124), (122, 152), (170, 96)], fill=(234, 88, 12, 255), width=20, joint="curve")
    for yy in (176, 196):
        draw.rounded_rectangle([92, yy, 164, yy + 9], radius=4, fill=(253, 186, 116, 255))


def _glyph_mcp(draw, shadow=False):
    fill = (76, 29, 149, 55) if shadow else (255, 255, 255, 248)
    nodes = [(128, 72), (72, 174), (184, 174)]
    for i, (x, y) in enumerate(nodes):
        for j in range(i + 1, len(nodes)):
            x2, y2 = nodes[j]
            draw.line([(x, y), (x2, y2)], fill=fill, width=18)
    c = (15, 23, 42, 55) if shadow else (255, 255, 255, 250)
    for x, y in nodes:
        draw.ellipse([x - 30, y - 30, x + 30, y + 30], fill=c)
    if shadow:
        return
    for x, y in nodes:
        draw.ellipse([x - 13, y - 13, x + 13, y + 13], fill=(124, 58, 237, 255))
    draw.ellipse([116, 60, 140, 84], fill=(255, 255, 255, 255))


def _glyph_agenthub(draw, shadow=False):
    fill = (6, 78, 59, 55) if shadow else (255, 255, 255, 248)
    # Chat bubble / robot head.
    draw.rounded_rectangle([38, 58, 218, 190], radius=38, fill=fill)
    draw.polygon([(98, 184), (86, 224), (140, 188)], fill=fill)
    if shadow:
        return
    # Antenna nodes.
    draw.line([(128, 58), (128, 36)], fill=(255, 255, 255, 250), width=10)
    draw.ellipse([114, 22, 142, 50], fill=(255, 255, 255, 250))
    for x in (86, 128, 170):
        draw.ellipse([x - 15, 108, x + 15, 138], fill=(6, 148, 162, 255))


def _glyph_server(draw, shadow=False):
    fill = (30, 27, 75, 55) if shadow else (255, 255, 255, 248)
    for y, h in ((48, 66), (130, 66)):
        draw.rounded_rectangle([46, y, 210, y + h], radius=18, fill=fill)
    if shadow:
        return
    for y in (48, 130):
        for i, color in enumerate(((96, 165, 250, 255), (52, 211, 153, 255), (251, 191, 36, 255))):
            draw.ellipse([68 + i * 26, y + 25, 84 + i * 26, y + 41], fill=color)
        draw.rounded_rectangle([152, y + 23, 190, y + 37], radius=7, fill=(199, 210, 254, 255))


def _glyph_installer(draw, shadow=False):
    fill = (23, 37, 84, 55) if shadow else (255, 255, 255, 248)
    draw.rounded_rectangle([42, 140, 214, 216], radius=26, fill=fill)
    if shadow:
        return
    draw.rounded_rectangle([112, 34, 144, 142], radius=14, fill=(255, 255, 255, 250))
    draw.polygon([(128, 176), (74, 108), (182, 108)], fill=(255, 255, 255, 250))
    draw.rounded_rectangle([66, 170, 190, 196], radius=12, fill=(59, 130, 246, 255))


def _glyph_llama(draw, shadow=False):
    fill = (127, 29, 29, 55) if shadow else (255, 255, 255, 248)
    draw.polygon([(142, 24), (64, 136), (118, 136), (96, 232), (192, 104), (134, 104)],
                 fill=fill)
    if shadow:
        return
    draw.ellipse([182, 40, 206, 64], fill=(255, 255, 255, 250))
    draw.ellipse([46, 190, 70, 214], fill=(255, 255, 255, 250))


def _glyph_cli(draw, shadow=False):
    fill = (15, 23, 42, 55) if shadow else (255, 255, 255, 248)
    draw.rounded_rectangle([28, 50, 228, 206], radius=26, fill=fill)
    if shadow:
        return
    c = (71, 85, 105, 255)
    draw.line([(66, 104), (98, 128), (66, 152)], fill=c, width=14, joint="curve")
    draw.rounded_rectangle([112, 144, 154, 158], radius=7, fill=c)


def _glyph_web(draw, shadow=False):
    _glyph_brand(draw, shadow)


ICONS = {
    "zwiki_control": ((37, 99, 235), (56, 189, 248), _glyph_brand),
    "zwiki_server": ((79, 70, 229), (30, 64, 175), _glyph_server),
    "zwiki_studio": ((2, 132, 199), (37, 99, 235), _glyph_studio),
    "zwiki_submitter": ((16, 185, 129), (13, 148, 136), _glyph_submitter),
    "zwiki_review": ((245, 158, 11), (234, 88, 12), _glyph_review),
    "zwiki_mcp": ((139, 92, 246), (67, 56, 202), _glyph_mcp),
    "zwiki_agenthub": ((34, 197, 94), (14, 165, 233), _glyph_agenthub),
    "zwiki_installer": ((37, 99, 235), (56, 189, 248), _glyph_installer),
    "zwiki_llama": ((244, 63, 94), (245, 158, 11), _glyph_llama),
    "zwiki_cli": ((71, 85, 105), (15, 23, 42), _glyph_cli),
    "zwiki_web": ((31, 111, 235), (56, 189, 248), _glyph_web),
    "zwiki": ((31, 111, 235), (56, 189, 248), _glyph_brand),
}


def render_icon(name: str) -> Image.Image:
    c1, c2, glyph = ICONS[name]
    base = _gradient(c1, c2)
    base = _shadowed(base, glyph)
    return base.resize((256, 256), Image.LANCZOS)


def save_ico(img: Image.Image, path: Path):
    # Use uncompressed DIB frames only (max 128px): Lazarus/LCL's FPImage
    # loader rejects PNG-compressed 256px ICO entries with
    # "Bitmap with unknown compression" when the GUI starts.
    sizes = [(128, 128), (64, 64), (48, 48), (32, 32), (24, 24), (16, 16)]
    frames = [img.resize(s, Image.LANCZOS) for s in sizes]
    path.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(path, format="ICO", sizes=sizes, append_images=frames[1:], bitmap_format="bmp")


def main():
    ICON_DIR.mkdir(parents=True, exist_ok=True)
    STATIC_DIR.mkdir(parents=True, exist_ok=True)
    for name in ICONS:
        img = render_icon(name)
        save_ico(img, ICON_DIR / f"{name}.ico")
        img.save(ICON_DIR / f"{name}.png")
    web = render_icon("zwiki_web")
    web.resize((512, 512), Image.LANCZOS).save(STATIC_DIR / "icon-512.png")
    web.resize((192, 192), Image.LANCZOS).save(STATIC_DIR / "icon-192.png")
    web.resize((180, 180), Image.LANCZOS).save(STATIC_DIR / "apple-touch-icon.png")
    web.resize((32, 32), Image.LANCZOS).save(STATIC_DIR / "favicon-32.png")
    web.resize((16, 16), Image.LANCZOS).save(STATIC_DIR / "favicon-16.png")
    # Keep the existing vector path, upgraded to include a Wiki page motif.
    svg = '''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 128 128">
  <defs>
    <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#1f6feb"/>
      <stop offset="1" stop-color="#38bdf8"/>
    </linearGradient>
  </defs>
  <rect width="128" height="128" rx="28" fill="url(#g)"/>
  <rect x="27" y="19" width="74" height="88" rx="9" fill="#ffffff"/>
  <path d="M82 19 L101 38 L82 38 Z" fill="#bfdbfe"/>
  <text x="62" y="79" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-weight="800" font-size="54" fill="#2563eb">Z</text>
  <rect x="39" y="83" width="34" height="5" rx="2.5" fill="#60a5fa"/>
  <rect x="39" y="93" width="24" height="5" rx="2.5" fill="#93c5fd"/>
  <circle cx="98" cy="97" r="15" fill="#0ea5e9" stroke="#ffffff" stroke-width="4"/>
  <circle cx="98" cy="91" r="3" fill="#ffffff"/>
  <circle cx="91" cy="101" r="3" fill="#ffffff"/>
  <circle cx="105" cy="101" r="3" fill="#ffffff"/>
</svg>
'''
    (STATIC_DIR / "icon.svg").write_bytes(svg.encode("utf-8"))
    # Small inline favicon for templates that prefer link rel=icon png.
    print("generated", len(ICONS), "ico files + web icons")


if __name__ == "__main__":
    main()