#!/usr/bin/env python3
"""A-z-exe unified brand kit.

One visual language for every tool in the account:
  - a white-faced, blue-rimmed shield (the SmartCardToolkit family mark)
  - a single clean central glyph that names the tool
  - navy gradient OG card + tool name + tagline + A-z-exe watermark

Outputs, per tool:  favicon.ico  icon.png  og-image.png
Run:  python brandkit.py
"""
import math
import os
from PIL import Image, ImageDraw, ImageFilter, ImageFont

# ---- shared palette ------------------------------------------------------
NAVY_TOP = (18, 26, 54)
NAVY_BOT = (34, 50, 96)
RIM_TOP = (74, 132, 214)
RIM_BOT = (22, 74, 150)
FACE_TOP = (247, 250, 255)
FACE_BOT = (210, 224, 246)
GOLD = (250, 199, 70)
GOLD_DARK = (206, 156, 38)
BLUE_GLYPH = (30, 95, 185)
BLUE_GLYPH_DARK = (18, 66, 138)
WHITE = (255, 255, 255)
TEXT_MAIN = (240, 246, 255)
TEXT_DIM = (150, 170, 210)
GOLD_LINE = (250, 199, 70)


def _lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def _vgrad(w, h, top, bot):
    g = Image.new("RGB", (w, h))
    px = g.load()
    for y in range(h):
        c = _lerp(top, bot, y / max(1, h - 1))
        for x in range(w):
            px[x, y] = c
    return g


def _font(size, bold=True):
    candidates = [
        r"C:\Windows\Fonts\segoeuib.ttf" if bold else r"C:\Windows\Fonts\segoeui.ttf",
        r"C:\Windows\Fonts\arialbd.ttf" if bold else r"C:\Windows\Fonts\arial.ttf",
    ]
    for c in candidates:
        if os.path.exists(c):
            return ImageFont.truetype(c, size)
    return ImageFont.load_default()


def shield_points(cx, cy, w, h, rr, n=6):
    hl, hr = w / 2, h / 2
    top, bot = cy - hl, cy + hl
    left, right = cx - hr, cx + hr
    ydiag = top + h * 0.60

    def arc(cxr, cxt, a0, a1):
        out = []
        for i in range(1, n + 1):
            a = a0 + (a1 - a0) * (i / n)
            out.append((cxr + rr * math.cos(a), cxt + rr * math.sin(a)))
        return out

    pts = []
    pts += arc(left + rr, top + rr, math.pi, math.pi * 1.5)
    pts.append((right - rr, top))
    pts += arc(right - rr, top + rr, math.pi * 1.5, math.pi * 2)
    pts.append((right, ydiag))
    pts.append((cx, bot))
    pts.append((left, ydiag))
    pts.append((left, top + rr))
    return pts


def _masked_fill(size, outline, grad):
    mask = Image.new("L", (size, size), 0)
    ImageDraw.Draw(mask).polygon(outline, fill=255)
    base = Image.new("RGB", (size, size), (0, 0, 0))
    base.paste(grad, (0, 0), mask)
    return base, mask


# ---- glyphs (drawn centered at cx,cy with size s on the white face) -------
def glyph_bolt(d, cx, cy, s, color=GOLD):
    pts = [(cx + 0.16 * s, cy - 0.42 * s), (cx - 0.22 * s, cy + 0.06 * s),
           (cx - 0.02 * s, cy + 0.06 * s), (cx - 0.16 * s, cy + 0.42 * s),
           (cx + 0.24 * s, cy - 0.06 * s), (cx + 0.02 * s, cy - 0.06 * s)]
    d.polygon(pts, fill=color, outline=color, width=max(1, int(s * 0.01)))


def glyph_bug(d, cx, cy, s, color=BLUE_GLYPH):
    bw, bh = s * 0.40, s * 0.46
    d.ellipse([cx - bw / 2, cy - bh / 2 + s * 0.04, cx + bw / 2, cy + bh / 2 + s * 0.04],
              fill=color, outline=BLUE_GLYPH_DARK, width=max(1, int(s * 0.012)))
    d.ellipse([cx - s * 0.14, cy - bh / 2 - s * 0.02, cx + s * 0.14, cy - bh / 2 + s * 0.20],
              fill=GOLD, outline=GOLD_DARK, width=max(1, int(s * 0.01)))
    lw = max(2, int(s * 0.02))
    for side in (-1, 1):
        for i, fy in enumerate((-0.34, 0.0, 0.34)):
            y = cy + fy * s
            d.line([cx + side * bw / 2, y, cx + side * (bw / 2 + s * 0.14), y + (i - 1) * s * 0.06],
                   fill=color, width=lw)
        d.line([cx + side * s * 0.10, cy - s * 0.18, cx + side * s * 0.20, cy - s * 0.30],
               fill=color, width=lw)


def glyph_dns(d, cx, cy, s, color=BLUE_GLYPH):
    r = s * 0.30
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=color, width=max(2, int(s * 0.022)))
    for lx in (-0.18, 0.0, 0.18):
        d.ellipse([cx + lx * s - s * 0.30 * abs(lx) * 0.5, cy - r,
                   cx + lx * s + s * 0.30 * abs(lx) * 0.5, cy + r], outline=color,
                  width=max(1, int(s * 0.012)))
    d.line([cx - r, cy, cx + r, cy], fill=color, width=max(2, int(s * 0.02)))
    d.line([cx - r * 0.7, cy - r * 0.7, cx + r * 0.7, cy + r * 0.7], fill=color,
           width=max(1, int(s * 0.012)))


def glyph_eye(d, cx, cy, s, color=BLUE_GLYPH):
    w, h = s * 0.56, s * 0.34
    d.polygon([(cx - w / 2, cy), (cx + w / 2, cy)], fill=None)
    pts = []
    for i in range(13):
        t = i / 12
        x = cx - w / 2 + w * t
        y = cy - h / 2 * math.sin(t * math.pi)
        pts.append((x, y))
    for i in range(13):
        t = i / 12
        x = cx - w / 2 + w * t
        y = cy + h / 2 * math.sin(t * math.pi)
        pts.append((x, y))
    d.polygon(pts, fill=None, outline=color, width=max(2, int(s * 0.022)))
    pr = s * 0.13
    d.ellipse([cx - pr, cy - pr, cx + pr, cy + pr], fill=GOLD, outline=GOLD_DARK,
              width=max(1, int(s * 0.01)))


def glyph_term(d, cx, cy, s, color=BLUE_GLYPH):
    w, h = s * 0.54, s * 0.40
    d.rounded_rectangle([cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2],
                        radius=s * 0.05, fill=WHITE, outline=color,
                        width=max(2, int(s * 0.022)))
    f = _font(int(s * 0.22), True)
    d.text((cx - w * 0.34, cy - h * 0.16), ">_", font=f, fill=color)


def glyph_A(d, cx, cy, s, color=BLUE_GLYPH):
    f = _font(int(s * 0.52), True)
    bbox = d.textbbox((0, 0), "A", font=f)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    d.text((cx - tw / 2 - bbox[0], cy - th / 2 - bbox[1]), "A", font=f, fill=color)


GLYPHS = {
    "bolt": glyph_bolt,
    "bug": glyph_bug,
    "dns": glyph_dns,
    "eye": glyph_eye,
    "term": glyph_term,
    "A": glyph_A,
}

# ---- tool definitions -----------------------------------------------------
TOOLS = [
    # key,     title,            tagline,                     glyph, favicon target
    ("schnellvpn", "SchnellVPN", "Fast, secure VPN",          "bolt"),
    ("bbt",        "BugBounty",  "Bug bounty OSINT toolkit",  "bug"),
    ("dnsintel",  "DNS Intel",   "DNS recon & asset discovery","dns"),
    ("unhide",     "Unhide",     "Reveal the hidden",         "eye"),
    ("bbtos",      "BBT OS",     "Bug bounty operating system","term"),
    ("profile",    "A-z-exe",    "Security tools & guides",   "A"),
]


def make_shield(size, glyph_name):
    S = size / 512.0
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    cx, cy = size / 2, size / 2 - 4 * S
    w, h = 320 * S, 380 * S
    rr = 44 * S
    outline = shield_points(cx, cy, w, h, rr)

    sh = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    ImageDraw.Draw(sh).polygon(shield_points(cx, cy + 10 * S, w, h, rr),
                               fill=(10, 16, 40, 90))
    sh = sh.filter(ImageFilter.GaussianBlur(10 * S))
    img = Image.alpha_composite(img, sh)

    rim, rmask = _masked_fill(size, outline, _vgrad(size, size, RIM_TOP, RIM_BOT))
    rim_rgba = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    rim_rgba.paste(rim, (0, 0), rmask)
    img = Image.alpha_composite(img, rim_rgba)
    iw, ih = w * 0.86, h * 0.86
    inner = shield_points(cx, cy - 3 * S, iw, ih, rr * 0.86)
    face, fmask = _masked_fill(size, inner, _vgrad(size, size, FACE_TOP, FACE_BOT))
    fr = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    fr.paste(face, (0, 0), fmask)
    img = Image.alpha_composite(img, fr)

    d = ImageDraw.Draw(img)
    GLYPHS[glyph_name](d, cx, cy + 6 * S, size * 0.62)
    d.polygon(outline, outline=(10, 40, 90, 255), width=max(1, int(1.4 * S)))
    return img


def make_og(tool, title, tagline, glyph_name):
    W, H = 1200, 630
    img = _vgrad(W, H, NAVY_TOP, NAVY_BOT).convert("RGBA")
    # subtle top-left glow
    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow)
    gd.ellipse([-200, -200, 500, 500], fill=(60, 110, 200, 40))
    glow = glow.filter(ImageFilter.GaussianBlur(80))
    img = Image.alpha_composite(img, glow)

    # shield mark on the left: paste with the shield's own alpha as mask
    shield = make_shield(440, glyph_name)
    img.paste(shield, (110, 95), shield)

    d = ImageDraw.Draw(img)
    # tool name — auto-shrink so long titles always fit the text column
    tx, tw = 620, W - 620 - 40
    for size_try in range(110, 30, -6):
        f_title = _font(size_try, True)
        if d.textbbox((0, 0), title, font=f_title)[2] <= tw:
            break
    d.text((tx, 150), title, font=f_title, fill=TEXT_MAIN)
    # tagline
    f_tag = _font(44, False)
    ty = 150 + f_title.size + 26
    d.text((tx + 4, ty), tagline, font=f_tag, fill=TEXT_DIM)
    # gold divider
    by = ty + 88
    d.line([(tx + 4, by), (tx + 264, by)], fill=GOLD_LINE, width=4)
    # A-z-exe watermark (auto-shrink to fit the text column)
    for size_try in range(40, 10, -2):
        f_brand = _font(size_try, True)
        if d.textbbox((0, 0), "A-z-exe  |  github.com/A-z-exe", font=f_brand)[2] <= tw - 8:
            break
    d.text((tx + 4, by + 22), "A-z-exe  |  github.com/A-z-exe", font=f_brand, fill=GOLD_LINE)
    # bottom strip
    d.rectangle([(0, H - 60), (W, H)], fill=(10, 16, 38, 255))
    d.text((60, H - 44), "Security  \u2022  OSINT  \u2022  Card tech  \u2022  Open source",
           font=_font(26, False), fill=TEXT_DIM)

    return img.convert("RGB")


def build_all(out_root):
    for key, title, tagline, glyph in TOOLS:
        odir = os.path.join(out_root, key)
        os.makedirs(odir, exist_ok=True)
        # favicon multi-size
        sizes = [16, 32, 48, 64, 128, 256]
        images = [make_shield(s, glyph) for s in sizes]
        images[0].save(os.path.join(odir, "favicon.ico"), format="ICO",
                       sizes=[(s, s) for s in sizes], append_images=images[1:])
        images[-1].save(os.path.join(odir, "icon.png"))
        og = make_og(key, title, tagline, glyph)
        og.save(os.path.join(odir, "og-image.png"))
        print("built", key, "->", odir)


if __name__ == "__main__":
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "out")
    build_all(root)
    # montage preview of all shields
    thumbs = [make_shield(128, g) for (_, _, _, g) in TOOLS]
    pad = 40
    mw = len(thumbs) * (128 + pad) + pad
    m = Image.new("RGBA", (mw, 128 + pad * 2), NAVY_TOP + (255,))
    x = pad
    for t in thumbs:
        m.alpha_composite(t, (x, pad))
        x += 128 + pad
    m.convert("RGB").save(os.path.join(root, "montage.png"))
    print("montage ->", os.path.join(root, "montage.png"))
