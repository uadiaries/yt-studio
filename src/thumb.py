"""YouTube thumbnail (1280x720), curiosity style: saturated background + spotlight, huge hook text,
surprised mascot with a white sticker outline, '?' badge and an arrow. Built to stand out in search results."""
import math
import random

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

import char
from common import F, PILL_TEXT, Theme, mix, star_pts

# saturated duo per palette (far more contrast than the pastel video backgrounds)
BG = {
    "blush": ((226, 40, 104), (255, 132, 84)),
    "sage": ((8, 112, 84), (74, 196, 128)),
    "peach": ((238, 84, 28), (255, 178, 52)),
    "lavender": ((104, 60, 214), (216, 96, 224)),
    "teal": ((0, 122, 148), (34, 196, 186)),
    "sunset": ((206, 34, 82), (255, 120, 50)),
}
YELLOW = (255, 230, 0)
INK = (24, 16, 34)
W, H = 1280, 720


def _gradient(c1, c2):
    y = np.linspace(0, 1, H)[:, None, None]
    x = np.linspace(0, 1, W)[None, :, None]
    t = np.clip(0.65 * (1 - y) + 0.35 * x, 0, 1)
    a = np.array(c1, float)[None, None, :]
    b = np.array(c2, float)[None, None, :]
    return Image.fromarray((a * (1 - t) + b * t).astype("uint8"), "RGB")


def _spotlight(im, cx, cy, r, col, strength):
    yy, xx = np.mgrid[0:H, 0:W]
    d = np.sqrt((xx - cx) ** 2 + ((yy - cy) * 1.1) ** 2) / r
    m = np.clip(1 - d, 0, 1) ** 1.6 * strength
    layer = Image.new("RGB", (W, H), col)
    return Image.composite(layer, im, Image.fromarray((m * 255).astype("uint8"), "L"))


def _rays(im, cx, cy, col, n=14, alpha=34, seed=0):
    ov = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(ov)
    rot = random.Random(seed).random() * math.pi
    for i in range(n):
        a0 = rot + i * 2 * math.pi / n
        a1 = a0 + math.pi / n * 0.55
        R = 1600
        d.polygon([(cx, cy), (cx + R * math.cos(a0), cy + R * math.sin(a0)), (cx + R * math.cos(a1), cy + R * math.sin(a1))],
                  fill=col + (alpha,))
    im.alpha_composite(ov)


def _sticker(img, width=14):
    """White outline + soft shadow around an RGBA cut-out."""
    a = img.getchannel("A")
    pad = width * 2 + 24
    big = Image.new("L", (img.width + pad * 2, img.height + pad * 2), 0)
    big.paste(a, (pad, pad))
    out = big
    for _ in range(width // 2):
        out = out.filter(ImageFilter.MaxFilter(5))
    out = out.filter(ImageFilter.GaussianBlur(1.2))
    white = Image.new("RGBA", big.size, (255, 255, 255, 0))
    white.putalpha(out)
    shadow = Image.new("RGBA", big.size, (0, 0, 0, 0))
    sh = out.filter(ImageFilter.GaussianBlur(14)).point(lambda v: int(v * 0.55))
    shadow.putalpha(sh)
    res = Image.new("RGBA", big.size, (0, 0, 0, 0))
    res.alpha_composite(shadow, (0, 12))
    res.alpha_composite(white)
    body = Image.new("RGBA", big.size, (0, 0, 0, 0))
    body.paste(img, (pad, pad))
    res.alpha_composite(body)
    return res, pad


def _wrap(d, words, size, maxw):
    f = F("Bold", size)
    lines, cur = [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if cur and d.textlength(t, font=f) > maxw:
            lines.append(cur)
            cur = w
        else:
            cur = t
    if cur:
        lines.append(cur)
    return lines


def _fit(d, text, maxw, maxh, max_lines=3, hi=170, lo=70):
    words = (text or "DEKHO YE").upper().split()
    for size in range(hi, lo - 1, -6):
        lines = _wrap(d, words, size, maxw)
        if len(lines) <= max_lines and size * 1.12 * len(lines) <= maxh and all(
                d.textlength(l, font=F("Bold", size)) <= maxw for l in lines):
            return size, lines
    return lo, _wrap(d, words, lo, maxw)[:max_lines]


def _arrow(d, x0, y0, x1, y1, col, width=22):
    ang = math.atan2(y1 - y0, x1 - x0)
    hx, hy = x1 - 40 * math.cos(ang), y1 - 40 * math.sin(ang)
    mx, my = (x0 + hx) / 2, (y0 + hy) / 2 - 50
    pts = []
    for i in range(21):
        t = i / 20
        pts.append(((1 - t) ** 2 * x0 + 2 * (1 - t) * t * mx + t ** 2 * hx, (1 - t) ** 2 * y0 + 2 * (1 - t) * t * my + t ** 2 * hy))
    d.line(pts, fill=col, width=width, joint="curve")
    a = math.atan2(pts[-1][1] - pts[-3][1], pts[-1][0] - pts[-3][0])
    L = 62
    tip = (pts[-1][0] + 30 * math.cos(a), pts[-1][1] + 30 * math.sin(a))
    d.polygon([tip, (pts[-1][0] + L * 0.5 * math.cos(a + 2.3), pts[-1][1] + L * 0.5 * math.sin(a + 2.3)),
               (pts[-1][0] + L * 0.5 * math.cos(a - 2.3), pts[-1][1] + L * 0.5 * math.sin(a - 2.3))], fill=col)


def make(text, palette, pillar, out_path, channel="Uzma Azreen Studio", top="", seed=0, layer=None):
    c1, c2 = BG.get(palette, BG["blush"])
    th = Theme(palette)
    im = _gradient(c1, c2).convert("RGBA")
    # darken left edge a little so the text always has contrast
    shade = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    ImageDraw.Draw(shade).rectangle((0, 0, 760, H), fill=(0, 0, 0, 46))
    im.alpha_composite(shade.filter(ImageFilter.GaussianBlur(120)))
    _rays(im, 960, 330, (255, 255, 255), seed=seed)
    im = _spotlight(im.convert("RGB"), 960, 360, 520, mix(c2, (255, 255, 255), 0.55), 0.85).convert("RGBA")

    # mascot (surprised "o" mouth), sticker outline, bleeding off the bottom edge
    if layer is not None:
        st, pad = _sticker(layer, width=12)
        im.alpha_composite(st, (-pad, -pad))
    else:
        variants, (cw, chh) = char.build(560, kinds=("o",))
        ch = variants[("o", False)]
        st, pad = _sticker(ch, width=14)
        im.alpha_composite(st, (W - cw - 10 - pad, 34 - pad))

    d = ImageDraw.Draw(im)
    for x, y, r in [(700, 70, 30), (1230, 60, 22), (640, 640, 18), (1210, 330, 18)]:
        d.polygon(star_pts(x, y, r, 4, 0.25), fill=(255, 255, 255))

    # '?' badge near her head
    bx, by, br = 770, 150, 58
    d.ellipse((bx - br - 6, by - br - 6, bx + br + 6, by + br + 6), fill=(255, 255, 255))
    d.ellipse((bx - br, by - br, bx + br, by + br), fill=(235, 30, 60))
    d.text((bx, by - 4), "?", font=F("Bold", 104), fill=(255, 255, 255), anchor="mm")

    # setup line (small, on a tilted white tag)
    y = 54
    if top:
        tt = top.upper()
        f = F("Bold", 46)
        tw = d.textlength(tt, font=f)
        tag = Image.new("RGBA", (int(tw) + 70, 84), (0, 0, 0, 0))
        td = ImageDraw.Draw(tag)
        td.rounded_rectangle((0, 0, tag.width - 1, 83), radius=18, fill=(255, 255, 255))
        td.text((tag.width / 2, 44), tt, font=f, fill=INK, anchor="mm")
        tag = tag.rotate(3, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(tag, (46, y))
        d = ImageDraw.Draw(im)
        y += 108
    else:
        label = PILL_TEXT.get(pillar, "TIPS")
        f = F("Bold", 34)
        tw = d.textlength(label, font=f)
        d.rounded_rectangle((50, y, 50 + tw + 56, y + 62), radius=31, fill=(255, 255, 255))
        d.text((78, y + 32), label, font=f, fill=INK, anchor="lm")
        y += 92

    # hook text: big, yellow, hard outline. Last line sits on a dark box.
    maxw, avail = 700, 640 - y - 6
    size, lines = _fit(d, text, maxw, avail)
    f = F("Bold", size)
    lh = size * 1.1
    y0 = y + (avail - lh * len(lines)) / 2 + 4
    for i, ln in enumerate(lines):
        yy = y0 + i * lh
        last = i == len(lines) - 1 and len(lines) > 1
        if last:
            w = d.textlength(ln, font=f)
            d.rounded_rectangle((38, yy + size * 0.02, 38 + w + 40, yy + size * 1.0), radius=18, fill=INK)
            d.text((58, yy), ln, font=f, fill=YELLOW, anchor="lt")
        else:
            d.text((54, yy + 8), ln, font=f, fill=(0, 0, 0, 255), anchor="lt", stroke_width=14, stroke_fill=(0, 0, 0, 255))
            d.text((50, yy), ln, font=f, fill=(255, 255, 255) if len(lines) > 1 else YELLOW, anchor="lt",
                   stroke_width=12, stroke_fill=INK)

    # channel strip
    fs = F("Bold", 28)
    sw = d.textlength(channel, font=fs)
    d.rounded_rectangle((50, 646, 50 + sw + 40, 696), radius=25, fill=INK)
    d.text((70, 671), channel, font=fs, fill=(255, 255, 255), anchor="lm")
    im.convert("RGB").save(out_path, quality=92)
    return out_path


def _char_layer(spec, pose, emo, mouth, s, cx, head_y):
    """One cartoon character (from the story engine) pasted on a transparent 1280x720 layer."""
    import cartoon as C
    lay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    g = C.geo(spec.get("kind", "man"))
    back, front = C.build_body(spec, pose, None)
    f = s / C.SP
    size = (int(back.width * f), int(back.height * f))
    back, front = back.resize(size, Image.LANCZOS), front.resize(size, Image.LANCZOS)
    face, ox, oy = C.build_face(spec, emo, mouth, False)
    face = face.resize((int(face.width * f), int(face.height * f)), Image.LANCZOS)
    left, top = int(cx - 320 * s), int(head_y - g["hc"][1] * s)
    lay.alpha_composite(back, (left, top)) if left >= 0 and top >= 0 else lay.paste(back, (left, top), back)
    lay.paste(face, (int(left + ox * s), int(top + oy * s)), face)
    lay.paste(front, (left, top), front)
    return lay


def make_story(plan, text, palette, pillar, out_path, top="", seed=0):
    """Thumbnail for the long story videos: two of the cartoon characters (one shocked, one explaining) + big hook text."""
    ids = list(plan["characters"])
    a, b = plan["characters"][ids[0]], plan["characters"][ids[1 % len(ids)]]
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    lb = _char_layer(b, "point", "happy", "wide", 0.70, 1165, 322)
    la = _char_layer(a, "hands_up", "surprised", "o", 0.80, 945, 300)
    layer.alpha_composite(lb)
    layer.alpha_composite(la)
    return make(text, palette, pillar, out_path, top=top, seed=seed, layer=layer)
