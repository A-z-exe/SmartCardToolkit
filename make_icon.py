#!/usr/bin/env python3
"""Professional SmartCard Toolkit icon — matches A-z-exe GitHub family style.

Style: blue/gold security shield with smart-card chip in the center
(similar design language to SchnellVPN icon).
"""

from PIL import Image, ImageDraw

NAVY = (20, 30, 60)
BLUE = (40, 110, 200)          # shield main like SchnellVPN
BLUE_LIGHT = (90, 160, 240)    # shield highlight
BLUE_DARK = (20, 70, 140)      # shield shadow side
GOLD = (255, 212, 68)          # chip body
GOLD_DARK = (190, 150, 30)     # chip shading / pads
GOLD_LIGHT = (255, 232, 140)   # chip highlight


def draw_shield(draw, cx, cy, r):
    """Security shield shape (matches SchnellVPN family)."""
    h = int(r * 2.35)
    points = [
        (cx - r, cy - h / 4),       # top-left shoulder
        (cx - r * 0.90, cy - h / 2),
        (cx + r * 0.90, cy - h / 2),
        (cx + r, cy - h / 4),       # top-right shoulder
        (cx + r * 0.90, cy - h / 10),
        (cx + r * 0.70, cy + h / 2),
        (cx, cy + h * 0.80),        # bottom point
        (cx - r * 0.70, cy + h / 2),
        (cx - r * 0.90, cy - h / 10),
    ]
    return points


def draw_chip(draw, cx, cy, size):
    """Smart-card contact chip with 8 pads around it."""
    pad_r = size * 0.055
    chip_w = size * 0.52
    chip_h = size * 0.30
    chip_r = size * 0.055
    draw.rounded_rectangle(
        [cx - chip_w / 2, cy - chip_h / 2, cx + chip_w / 2, cy + chip_h / 2],
        radius=chip_r,
        fill=GOLD,
    )
    # inner groove highlight
    draw.rounded_rectangle(
        [cx - chip_w / 2 + size * 0.045, cy - chip_h / 2 + size * 0.035,
         cx + chip_w / 2 - size * 0.045, cy + chip_h / 2 - size * 0.035],
        radius=chip_r * 0.55,
        outline=GOLD_DARK,
        width=max(1, int(size * 0.018)),
    )
    # 8 contact pads around chip
    pads = [
        (cx - chip_w / 2 - size * 0.055, cy - chip_h / 2 - size * 0.045),
        (cx + chip_w / 2 + size * 0.055, cy - chip_h / 2 - size * 0.045),
        (cx - chip_w / 3.6, cy - chip_h / 2 - size * 0.095),
        (cx + chip_w / 3.6, cy - chip_h / 2 - size * 0.095),
        (cx - chip_w / 2 - size * 0.055, cy + chip_h / 2 + size * 0.045),
        (cx + chip_w / 2 + size * 0.055, cy + chip_h / 2 + size * 0.045),
        (cx - chip_w / 3.6, cy + chip_h / 2 + size * 0.095),
        (cx + chip_w / 3.6, cy + chip_h / 2 + size * 0.095),
    ]
    for px, py in pads:
        draw.ellipse([px - pad_r, py - pad_r, px + pad_r, py + pad_r], fill=GOLD_DARK)
    # center contact
    draw.ellipse([cx - pad_r * 1.7, cy - pad_r * 1.7, cx + pad_r * 1.7, cy + pad_r * 1.7], fill=GOLD_DARK)


def draw_icon(size: int) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    m = size / 256.0
    cx = cy = 128 * m

    # Drop shadow (bottom-right)
    shield_pts = draw_shield(d, cx + 7 * m, cy + 9 * m, 88 * m)
    d.polygon(shield_pts, fill=(0, 0, 0, 70))

    # Shield body
    shield_pts = draw_shield(d, cx, cy, 88 * m)
    d.polygon(shield_pts, fill=BLUE)
    # Shield right-side depth stripe
    d.polygon([
        (cx + 88 * m * 0.90, cy - 88 * m / 2),
        (cx + 88 * m, cy - 88 * m / 4),
        (cx + 88 * m * 0.90, cy - 88 * m / 10),
        (cx + 88 * m * 0.70, cy + 88 * m / 2),
    ], fill=BLUE_DARK)
    # Shield left highlight stripe
    d.polygon([
        (cx - 88 * m * 0.90, cy - 88 * m / 2),
        (cx - 88 * m * 0.90, cy - 88 * m / 10),
        (cx - 88 * m * 0.60, cy + 88 * m / 2),
        (cx - 88 * m * 0.70, cy + 88 * m / 2),
    ], fill=BLUE_LIGHT)

    # Smart-card chip center
    draw_chip(d, cx, cy - 4 * m, size)

    # Top arc highlight
    d.arc([cx - 72 * m, cy - 100 * m, cx + 72 * m, cy - 10 * m],
          start=180, end=360, fill=GOLD_LIGHT, width=max(2, int(4 * m)))

    return img


if __name__ == "__main__":
    import os
    out_dir = os.path.dirname(os.path.abspath(__file__))
    sizes = [16, 32, 48, 64, 128, 256]
    images = [draw_icon(s) for s in sizes]
    ico_path = os.path.join(out_dir, "icon.ico")
    images[0].save(
        ico_path,
        format="ICO",
        sizes=[(s, s) for s in sizes],
        append_images=images[1:],
    )
    preview = draw_icon(512)
    preview.save(os.path.join(out_dir, "icon_preview.png"))
    print("Saved", ico_path, "with sizes", sizes)
    print("Saved preview", os.path.join(out_dir, "icon_preview.png"))
