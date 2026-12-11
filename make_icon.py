#!/usr/bin/env python3
"""SmartCardToolkit icon — matches the A-z-exe GitHub family style.

Family style (cf. SchnellVPN icon): a sleek shield with a BLUE RIM and a
light/WHITE FACE, a single clean central glyph, a glossy top highlight,
a subtle orbit ring, and a soft drop shadow.

Central glyph = a clean gold contact CHIP (the real smart-card symbol),
no scattered dots.
"""

import math
from PIL import Image, ImageDraw, ImageFilter


# ---- palette -------------------------------------------------------------
RIM_TOP = (74, 132, 214)
RIM_BOT = (22, 74, 150)
FACE_TOP = (246, 249, 255)
FACE_BOT = (214, 227, 246)
GOLD = (250, 199, 70)
GOLD_DARK = (206, 156, 38)
GOLD_TRACE = (150, 108, 24)
ORBIT = (150, 205, 255)
SHADOW = (18, 30, 60)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(size, top, bot):
    g = Image.new("RGB", (1, size))
    for y in range(size):
        g.putpixel((0, y), _lerp(top, bot, y / max(1, size - 1)))
    return g.resize((size, size))


def shield_points(cx, cy, w, h, rr, n=4):
    """Clockwise outline: rounded top corners, straight upper sides,
    clean diagonal taper to a single bottom point (classic hero shield)."""
    hl, hr = w / 2, h / 2
    top, bot = cy - hl, cy + hl
    left, right = cx - hr, cx + hr
    ydiag = top + h * 0.60            # where straight side ends / diagonal begins

    def arc(cxr, cxt, a0, a1, cnt=6):
        pts = []
        for i in range(1, cnt + 1):
            a = a0 + (a1 - a0) * (i / cnt)
            pts.append((cxr + rr * math.cos(a), cxt + rr * math.sin(a)))
        return pts

    pts = []
    pts += arc(left + rr, top + rr, math.pi, math.pi * 1.5)      # top-left
    pts.append((right - rr, top))                                  # top edge
    pts += arc(right - rr, top + rr, math.pi * 1.5, math.pi * 2)  # top-right
    pts.append((right, ydiag))                                     # straight right side
    pts.append((cx, bot))                                          # bottom point
    pts.append((left, ydiag))                                       # straight left side
    pts.append((left, top + rr))                                    # close
    return pts


def _masked_fill(size, outline, gradient):
    """Paste a vertical gradient only inside the polygon outline."""
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).polygon(outline, fill=255)
    base = Image.new("RGB", (size, size), (0, 0, 0))
    base.paste(gradient, (0, 0), mask)
    return base, mask


def _rounded_rect_outline(d, box, r, fill):
    d.rounded_rectangle(box, radius=r, fill=fill)


def draw_chip(d, cx, cy, s):
    """Clean gold contact chip: rounded square + internal contact traces."""
    w = s * 0.42
    h = s * 0.34
    x0, y0 = cx - w / 2, cy - h / 2
    x1, y1 = cx + w / 2, cy + h / 2
    r = s * 0.06
    # body
    d.rounded_rectangle([x0, y0, x1, y1], radius=r, fill=GOLD, outline=GOLD_DARK,
                        width=max(1, int(s * 0.012)))
    lw = max(1, int(s * 0.016))
    trace = GOLD_TRACE
    # vertical center divider
    d.line([cx, y0 + h * 0.14, cx, y1 - h * 0.14], fill=trace, width=lw)
    # horizontal dividers
    d.line([x0 + w * 0.14, cy, cx - lw, cy], fill=trace, width=lw)
    d.line([cx + lw, cy, x1 - w * 0.14, cy], fill=trace, width=lw)
    # four contact pads (corners of inner area)
    for px, py in [(cx - w * 0.22, cy - h * 0.22), (cx + w * 0.22, cy - h * 0.22),
                   (cx - w * 0.22, cy + h * 0.22), (cx + w * 0.22, cy + h * 0.22)]:
        rr = s * 0.018
        d.rounded_rectangle([px - rr, py - rr, px + rr, py + rr], radius=1,
                            outline=trace, width=max(1, int(s * 0.008)))
    # top gloss on chip
    d.line([x0 + w * 0.12, y0 + h * 0.12, x1 - w * 0.12, y0 + h * 0.12],
           fill=(255, 235, 180), width=max(1, int(s * 0.008)))


def draw_icon(size):
    S = size / 512.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))

    cx, cy = size / 2, size / 2 - 6 * S
    w, h = 300 * S, 340 * S
    rr = 40 * S
    outline = shield_points(cx, cy, w, h, rr)

    # ---- soft drop shadow ------------------------------------------------
    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(shield_points(cx, cy + 14 * S, w, h, rr),
                               fill=SHADOW + (110,))
    sh = sh.filter(ImageFilter.GaussianBlur(12 * S))
    img = Image.alpha_composite(img, sh)

    # ---- blue rim (outer shield) -----------------------------------------
    rim, rim_mask = _masked_fill(size, outline, _vgrad(size, RIM_TOP, RIM_BOT))
    rim_rgba = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rim_rgba.paste(rim, (0, 0), rim_mask)
    img = Image.alpha_composite(img, rim_rgba)

    # ---- light face (inset shield) --------------------------------------
    iw, ih = w * 0.86, h * 0.86
    icx, icy = cx, cy - 4 * S
    inner = shield_points(icx, icy, iw, ih, rr * 0.86)
    face, face_mask = _masked_fill(size, inner, _vgrad(size, FACE_TOP, FACE_BOT))
    # alpha = face_mask
    face_rgba = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    face_rgba.paste(face, (0, 0), face_mask)
    img = Image.alpha_composite(img, face_rgba)

    # ---- glossy top highlight --------------------------------------------
    gloss = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    gd = ImageDraw.Draw(gloss)
    gd.polygon([
        (icx - iw / 2 + iw * 0.06, icy - ih / 2 + ih * 0.06),
        (icx + iw / 2 - iw * 0.06, icy - ih / 2 + ih * 0.06),
        (icx + iw * 0.06, icy - ih * 0.02),
        (icx - iw * 0.06, icy - ih * 0.02),
    ], fill=(255, 255, 255, 90))
    gloss = gloss.filter(ImageFilter.GaussianBlur(6 * S))
    img = Image.alpha_composite(img, gloss)

    # ---- orbit ring (behind chip, in front of face) ---------------------
    ring = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rd = ImageDraw.Draw(ring)
    rx0, ry0, rx1, ry1 = cx - w * 0.52, cy - h * 0.18, cx + w * 0.52, cy + h * 0.10
    rd.ellipse([rx0, ry0, rx1, ry1], outline=ORBIT + (150,), width=max(1, int(3 * S)))
    # clip ring to face so it looks contained
    ring = Image.composite(ring, Image.new("RGBA", (size, size), (0, 0, 0, 0)), face_mask)
    img = Image.alpha_composite(img, ring)

    # ---- central chip ----------------------------------------------------
    d = ImageDraw.Draw(img)
    draw_chip(d, cx, cy + 6 * S, size)

    # thin rim edge for crispness
    d.polygon(outline, outline=(10, 40, 90, 255), width=max(1, int(1.2 * S)))
    return img


if __name__ == "__main__":
    import os
    out_dir = os.path.dirname(os.path.abspath(__file__))
    sizes = [16, 32, 48, 64, 128, 256]
    images = [draw_icon(s) for s in sizes]
    ico = os.path.join(out_dir, "icon.ico")
    images[0].save(ico, format="ICO", sizes=[(s, s) for s in sizes],
                   append_images=images[1:])
    preview = draw_icon(512)
    preview.save(os.path.join(out_dir, "icon_preview.png"))
    print("Saved", ico)
    print("Saved preview", os.path.join(out_dir, "icon_preview.png"))
