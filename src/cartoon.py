"""Cartoon art for story videos, drawn with Pillow: flat vector characters with thick outlines
(poses, expressions, lip-sync mouths) and layered backgrounds. Everything is code, no external images."""
import math

from PIL import Image, ImageDraw, ImageFilter

from common import mix

OL = (44, 28, 26)          # outline colour
SP = 1.6                   # sprite pixels per design unit
SW, SH = 640, 1040         # sprite canvas in design units (character stands with feet near y=SH-50)
SKIN = {"light": (247, 208, 176), "wheat": (238, 190, 148), "tan": (218, 160, 112), "brown": (176, 116, 80),
        "dark": (128, 82, 56)}
COLORS = {
    "red": (206, 70, 70), "maroon": (140, 52, 62), "pink": (238, 130, 160), "orange": (240, 144, 62),
    "yellow": (244, 200, 70), "green": (86, 160, 104), "olive": (118, 130, 74), "teal": (50, 150, 156),
    "blue": (70, 120, 200), "navy": (44, 64, 120), "purple": (126, 90, 190), "lavender": (176, 150, 224),
    "brown": (140, 96, 66), "beige": (222, 200, 164), "grey": (140, 144, 156), "black": (50, 48, 58),
    "white": (246, 244, 240), "cream": (248, 232, 206), "checks": (214, 90, 74), "sky": (120, 180, 230),
}
HAIR = {"black": (44, 32, 30), "brown": (96, 62, 40), "dark": (60, 40, 32), "grey": (170, 170, 176), "auburn": (130, 62, 44),
        "blonde": (214, 170, 90)}


def col(v, table, default):
    if isinstance(v, (tuple, list)) and len(v) == 3:
        return tuple(v)
    return table.get(str(v).lower(), default)


# ------------------------------------------------------------------ tiny drawing helper (design units -> 2x canvas)
class Pen:
    def __init__(self, w, h, k=2.0):
        self.k = k
        self.im = Image.new("RGBA", (int(w * k), int(h * k)), (0, 0, 0, 0))
        self.d = ImageDraw.Draw(self.im)

    def P(self, pts):
        return [(x * self.k, y * self.k) for x, y in pts]

    def ell(self, cx, cy, rx, ry, fill, ow=9):
        k = self.k
        self.d.ellipse((( cx - rx) * k, (cy - ry) * k, (cx + rx) * k, (cy + ry) * k), fill=fill, outline=OL if ow else None,
                       width=int(ow * k))

    def rr(self, x0, y0, x1, y1, r, fill, ow=9):
        k = self.k
        self.d.rounded_rectangle((x0 * k, y0 * k, x1 * k, y1 * k), radius=r * k, fill=fill, outline=OL if ow else None,
                                 width=int(ow * k))

    def poly(self, pts, fill, ow=9, closed=True):
        k = self.k
        p = self.P(pts)
        if fill is not None:
            self.d.polygon(p, fill=fill)
        if ow:
            q = p + [p[0]] if closed else p
            self.d.line(q, fill=OL, width=int(ow * k), joint="curve")
            for x, y in q:
                r = ow * k / 2
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=OL)

    def line(self, pts, color, w, caps=True):
        k = self.k
        p = self.P(pts)
        self.d.line(p, fill=color, width=int(w * k), joint="curve")
        if caps:
            for x, y in (p[0], p[-1]):
                r = w * k / 2
                self.d.ellipse((x - r, y - r, x + r, y + r), fill=color)

    def tube(self, pts, color, w, ow=9):
        """Thick outlined limb."""
        self.line(pts, OL, w + 2 * ow)
        self.line(pts, color, w)

    def arc(self, box, a0, a1, color, w):
        k = self.k
        self.d.arc(tuple(v * k for v in box), a0, a1, fill=color, width=int(w * k))


# ------------------------------------------------------------------ character geometry
KIND = {
    #        head_cx head_cy rx  ry  shoulder_y hip_y  foot_y
    "man": dict(hc=(320, 222), r=(128, 144), sh=392, hip=640, foot=980, bw=230),
    "woman": dict(hc=(320, 222), r=(120, 140), sh=392, hip=640, foot=980, bw=200),
    "hijab": dict(hc=(320, 226), r=(112, 134), sh=396, hip=640, foot=985, bw=210),
    "elder": dict(hc=(320, 232), r=(126, 140), sh=402, hip=640, foot=975, bw=230),
    "kid": dict(hc=(320, 330), r=(142, 152), sh=500, hip=720, foot=960, bw=170),
    "girl": dict(hc=(320, 330), r=(138, 150), sh=500, hip=720, foot=960, bw=165),
}


def geo(kind):
    return KIND.get(kind, KIND["man"])


def _arm_points(g, pose):
    """Returns (left_arm, right_arm, front_flag) as lists of points shoulder->elbow->hand (image space)."""
    sy = g["sh"] + 28
    half = g["bw"] / 2 + 6
    L0, R0 = (320 - half, sy), (320 + half, sy)
    dn_l = [L0, (320 - half - 30, sy + 150), (320 - half - 36, sy + 270)]
    dn_r = [R0, (320 + half + 30, sy + 150), (320 + half + 36, sy + 270)]
    hc = g["hc"]
    P = {
        "down": (dn_l, dn_r, False),
        "wave": (dn_l, [R0, (320 + half + 80, sy - 40), (320 + half + 100, sy - 190)], False),
        "phone": (dn_l, [R0, (320 + half + 26, sy + 130), (320 + 44, sy + 120)], True),
        "point": (dn_l, [R0, (320 + half + 90, sy + 20), (320 + half + 210, sy - 30)], False),
        "think": ([L0, (320 - 60, sy + 150), (320 + 40, sy + 96)], [R0, (320 + half + 6, sy + 70), (hc[0] + 36, hc[1] + g["r"][1] - 8)], True),
        "stress": ([L0, (320 - half - 60, sy - 110), (hc[0] - g["r"][0] + 6, hc[1] - 6)],
                   [R0, (320 + half + 60, sy - 110), (hc[0] + g["r"][0] - 6, hc[1] - 6)], True),
        "shrug": ([L0, (320 - half - 70, sy + 100), (320 - half - 110, sy + 30)], [R0, (320 + half + 70, sy + 100), (320 + half + 110, sy + 30)], False),
        "book": ([L0, (320 - half - 10, sy + 150), (320 - 70, sy + 190)], [R0, (320 + half + 10, sy + 150), (320 + 70, sy + 190)], True),
        "hands_up": ([L0, (320 - half - 80, sy - 20), (320 - half - 100, sy - 170)], [R0, (320 + half + 80, sy - 20), (320 + half + 100, sy - 170)], False),
        "heart": ([L0, (320 - half - 10, sy + 90), (320 - 30, sy + 30)], [R0, (320 + half + 10, sy + 90), (320 + 30, sy + 30)], True),
    }
    return P.get(pose, P["down"])


def _hand(pen, p, skin):
    pen.ell(p[0], p[1], 27, 27, skin, ow=8)


def _prop_front(pen, prop, g, pose, accent):
    """Props held in front (drawn in the front layer)."""
    sy = g["sh"] + 28
    if prop == "phone" or (pose == "phone" and prop in (None, "", "none")):
        x, y = 320 + 46, sy + 82
        pen.rr(x - 38, y - 70, x + 38, y + 48, 10, (36, 36, 48), ow=7)
        pen.rr(x - 29, y - 60, x + 29, y + 38, 6, mix(accent, (255, 255, 255), 0.55), ow=0)
        pen.line([(x - 16, y - 40), (x + 16, y - 40)], (255, 255, 255), 6)
        pen.line([(x - 16, y - 20), (x + 8, y - 20)], (255, 255, 255), 6)
    elif prop == "book" or pose == "book":
        x, y = 320, sy + 170
        pen.rr(x - 92, y - 70, x + 92, y + 70, 8, accent, ow=8)
        pen.rr(x - 74, y - 54, x + 74, y + 54, 4, mix(accent, (255, 255, 255), 0.78), ow=0)
        pen.line([(x - 54, y - 22), (x + 54, y - 22)], mix(accent, (0, 0, 0), 0.2), 7)
        pen.line([(x - 54, y + 10), (x + 30, y + 10)], mix(accent, (0, 0, 0), 0.2), 7)
    elif prop == "money":
        x, y = 320 + 40, sy + 100
        for i in range(3):
            pen.rr(x - 50 + i * 12, y - 36 - i * 10, x + 38 + i * 12, y + 24 - i * 10, 6, (118, 188, 120), ow=6)
        pen.ell(x + 8, y - 10, 16, 16, (240, 214, 120), ow=5)


def build_body(spec, pose="down", prop=None):
    """Returns (back, front) RGBA images at SP px/unit. Head included in back, without the face features."""
    kind = spec.get("kind", "man")
    g = geo(kind)
    skin = col(spec.get("skin", "wheat"), SKIN, SKIN["wheat"])
    top = col(spec.get("top", "blue"), COLORS, COLORS["blue"])
    bot = col(spec.get("bottom", "navy"), COLORS, COLORS["navy"])
    hair = col(spec.get("hair", "black"), HAIR, HAIR["black"])
    accent = col(spec.get("accent", spec.get("top", "teal")), COLORS, COLORS["teal"])
    k = 2.0
    back, front = Pen(SW, SH, k), Pen(SW, SH, k)
    hx, hy = g["hc"]
    rx, ry = g["r"]
    bw = g["bw"]
    sh, hip, foot = g["sh"], g["hip"], g["foot"]
    larm, rarm, front_arm = _arm_points(g, pose)
    shoe = (58, 44, 44)
    sleeve = top

    # legs / skirt
    if kind == "hijab":
        # long abaya flaring to the floor, small shoes
        back.poly([(320 - bw / 2, sh + 10), (320 + bw / 2, sh + 10), (320 + bw / 2 + 70, foot - 20), (320 - bw / 2 - 70, foot - 20)], top, ow=9)
        back.ell(320 - 46, foot - 14, 44, 20, shoe, ow=7)
        back.ell(320 + 46, foot - 14, 44, 20, shoe, ow=7)
        back.line([(320, sh + 130), (320, foot - 40)], mix(top, (0, 0, 0), 0.18), 5)
    elif kind == "woman":
        back.poly([(320 - bw / 2, hip - 70), (320 + bw / 2, hip - 70), (320 + bw / 2 + 36, hip + 200), (320 - bw / 2 - 36, hip + 200)], bot, ow=9)
        back.tube([(320 - 44, hip + 190), (320 - 44, foot - 30)], skin, 44)
        back.tube([(320 + 44, hip + 190), (320 + 44, foot - 30)], skin, 44)
        back.ell(320 - 48, foot - 12, 46, 20, shoe, ow=7)
        back.ell(320 + 48, foot - 12, 46, 20, shoe, ow=7)
    else:
        leg_top = hip - 20
        back.tube([(320 - 50, leg_top), (320 - 54, foot - 30)], bot, 62 if kind not in ("kid", "girl") else 52)
        back.tube([(320 + 50, leg_top), (320 + 54, foot - 30)], bot, 62 if kind not in ("kid", "girl") else 52)
        back.ell(320 - 58, foot - 12, 52, 22, shoe, ow=7)
        back.ell(320 + 58, foot - 12, 52, 22, shoe, ow=7)
        if kind == "girl":
            back.poly([(320 - bw / 2, hip - 90), (320 + bw / 2, hip - 90), (320 + bw / 2 + 40, hip + 100), (320 - bw / 2 - 40, hip + 100)], top, ow=9)

    # hair behind head
    if kind == "woman":
        back.rr(hx - rx - 14, hy - 40, hx + rx + 14, sh + 150, 70, hair, ow=9)
    elif kind == "girl":
        back.ell(hx - rx - 8, hy + 70, 44, 78, hair, ow=8)
        back.ell(hx + rx + 8, hy + 70, 44, 78, hair, ow=8)

    # torso (non-hijab)
    if kind not in ("hijab", "girl"):
        back.rr(320 - bw / 2, sh - 4, 320 + bw / 2, hip + 30, 46, top, ow=9)
        if kind in ("man", "elder"):
            back.line([(320, sh + 20), (320, hip + 10)], mix(top, (0, 0, 0), 0.22), 4)
            for i in range(4):
                back.ell(320, sh + 80 + i * 60, 5, 5, mix(top, (0, 0, 0), 0.35), ow=0)
        if spec.get("top") == "checks":
            for i in range(5):
                back.line([(320 - bw / 2 + 12, sh + 40 + i * 48), (320 + bw / 2 - 12, sh + 40 + i * 48)], mix(top, (0, 0, 0), 0.22), 5)
                back.line([(320 - bw / 2 + 28 + i * 38, sh + 10), (320 - bw / 2 + 28 + i * 38, hip + 20)], mix(top, (0, 0, 0), 0.22), 5)
        back.rr(320 - bw / 2, hip + 4, 320 + bw / 2, hip + 40, 12, mix(bot, (0, 0, 0), 0.1), ow=8) if kind != "woman" else None
    elif kind == "girl":
        back.rr(320 - bw / 2, sh - 4, 320 + bw / 2, hip, 44, top, ow=9)

    # neck
    if kind != "hijab":
        back.rr(320 - 38, hy + ry - 36, 320 + 38, sh + 24, 14, mix(skin, (0, 0, 0), 0.08), ow=8)

    # arms: back layer unless pose raises them in front of the face
    def arm(pen, pts, hand_skin=True):
        pen.tube(pts, sleeve, 56 if kind not in ("kid", "girl") else 46)
        _hand(pen, pts[-1], skin)

    tgt = front if front_arm else back
    arm(tgt, larm)
    arm(tgt, rarm)

    # head
    if kind == "hijab":
        back.ell(hx, hy + 4, rx + 24, ry + 26, accent, ow=9)          # scarf around the face
        U = [(hx - rx - 20, hy + 50)] + [(hx + math.cos(math.radians(a)) * (rx + 58), sh + 14 + math.sin(math.radians(a)) * 98)
                                         for a in range(0, 181, 15)][::-1] + [(hx + rx + 20, hy + 50)]
        back.poly(U[::-1], accent, ow=9)                                  # scarf draped over the chest
        back.ell(hx, hy + 8, rx - 4, ry - 10, skin, ow=9)             # visible face
        back.line([(hx - rx + 10, hy - ry + 36), (hx, hy - ry + 4), (hx + rx - 10, hy - ry + 36)], mix(accent, (0, 0, 0), 0.2), 5)
    else:
        back.ell(hx - rx + 4, hy + 20, 24, 34, skin, ow=8)             # ears
        back.ell(hx + rx - 4, hy + 20, 24, 34, skin, ow=8)
        back.ell(hx, hy, rx, ry, skin, ow=9)

    # hair in front
    if kind in ("man", "kid"):
        back.poly([(hx - rx - 4, hy - 6), (hx - rx + 6, hy - ry + 20), (hx - 60, hy - ry - 22), (hx + 40, hy - ry - 26),
                   (hx + rx - 6, hy - ry + 20), (hx + rx + 4, hy - 6), (hx + rx - 24, hy - 70), (hx + 40, hy - 104),
                   (hx - 30, hy - 84), (hx - rx + 28, hy - 72)], hair, ow=9)
    elif kind == "woman":
        back.poly([(hx - rx - 8, hy + 10), (hx - rx, hy - ry + 14), (hx - 40, hy - ry - 18), (hx + 60, hy - ry - 10),
                   (hx + rx, hy - ry + 20), (hx + rx + 8, hy + 10), (hx + rx - 30, hy - 56), (hx + 30, hy - 96),
                   (hx - 50, hy - 70), (hx - rx + 30, hy - 40)], hair, ow=9)
        back.ell(hx + 40, hy - ry - 38, 46, 40, hair, ow=9)             # bun
    elif kind == "girl":
        back.poly([(hx - rx - 4, hy), (hx - rx, hy - ry + 12), (hx - 30, hy - ry - 22), (hx + 70, hy - ry - 14),
                   (hx + rx, hy - ry + 14), (hx + rx + 4, hy), (hx + rx - 24, hy - 64), (hx + 10, hy - 100),
                   (hx - 70, hy - 76), (hx - rx + 24, hy - 50)], hair, ow=9)
        back.ell(hx - rx + 6, hy - 70, 20, 16, accent, ow=7)
    elif kind == "elder":
        back.ell(hx - rx + 10, hy - 30, 16, 40, hair, ow=7)
        back.ell(hx + rx - 10, hy - 30, 16, 40, hair, ow=7)
        back.poly([(hx - 70, hy - ry + 10), (hx, hy - ry - 8), (hx + 70, hy - ry + 10), (hx + 40, hy - ry + 24), (hx - 40, hy - ry + 24)],
                  hair, ow=7)

    _prop_front(front, prop, g, pose, accent)
    return back.im.resize((int(SW * SP), int(SH * SP)), Image.LANCZOS), front.im.resize((int(SW * SP), int(SH * SP)), Image.LANCZOS)


# ------------------------------------------------------------------ face (expression + mouth), drawn per frame variant
FACE_W, FACE_H = 360, 400


def build_face(spec, emo="neutral", mouth="closed", blink=False):
    """RGBA face layer (eyes, brows, nose, mouth) centred on the head; returns (img, ox_units, oy_units)."""
    kind = spec.get("kind", "man")
    g = geo(kind)
    hx, hy = g["hc"]
    rx, ry = g["r"]
    skin = col(spec.get("skin", "wheat"), SKIN, SKIN["wheat"])
    hair = col(spec.get("hair", "black"), HAIR, HAIR["black"])
    k = 2.0
    pen = Pen(FACE_W, FACE_H, k)
    cx, cy = FACE_W / 2, FACE_H / 2 + 4
    ex = 0.46 * rx
    ey = cy - 4
    big = kind in ("kid", "girl")
    er = (30 if not big else 34, 34 if not big else 38)
    look = {"surprised": 0, "worried": 6, "sad": 4, "angry": 0, "thinking": -8}.get(emo, 0)

    def eye(x):
        if blink:
            pen.arc((x - er[0], ey - 12, x + er[0], ey + 22), 20, 160, OL, 7)
            return
        h = er[1] * (1.12 if emo == "surprised" else (0.78 if emo in ("sad", "angry", "worried") else 1.0))
        pen.ell(x, ey, er[0] + (4 if emo == "surprised" else 0), h, (255, 255, 255), ow=7)
        pr = 13 if emo != "surprised" else 9
        pen.ell(x + look, ey + (4 if emo in ("sad", "worried") else 0), pr, pr, (46, 30, 28), ow=0)
        pen.ell(x + look + 5, ey - 5, 4.5, 4.5, (255, 255, 255), ow=0)
        if emo == "angry":
            pen.poly([(x - er[0] - 4, ey - h - 4), (x + er[0] + 4, ey - h - 4), (x + er[0] + 4, ey - 6), (x - er[0] - 4, ey - 6)], None, ow=0)

    eye(cx - ex)
    eye(cx + ex)

    # eyebrows
    by = ey - er[1] - 22
    bw_ = 34
    brow = (46, 32, 30) if kind != "elder" else (150, 150, 156)
    if kind == "hijab":
        brow = (60, 44, 40)
    def b(x, side, dy_in, dy_out, raise_=0.0):
        xi = x - side * bw_ * 0.55
        xo = x + side * bw_ * 0.55
        pen.line([(xi, by + dy_in + raise_), (x, by + (dy_in + dy_out) / 2 - 3 + raise_), (xo, by + dy_out + raise_)], brow, 9)
    if emo == "angry":
        b(cx - ex, -1, 16, -2); b(cx + ex, 1, 16, -2)
    elif emo in ("worried", "sad"):
        b(cx - ex, -1, -4, 12, -2); b(cx + ex, 1, -4, 12, -2)
    elif emo == "surprised":
        b(cx - ex, -1, 4, 4, -14); b(cx + ex, 1, 4, 4, -14)
    elif emo == "happy":
        b(cx - ex, -1, 2, 2, -6); b(cx + ex, 1, 2, 2, -6)
    elif emo == "thinking":
        b(cx - ex, -1, 8, 8, 0); b(cx + ex, 1, 0, 0, -8)
    else:
        b(cx - ex, -1, 3, 3); b(cx + ex, 1, 3, 3)

    # nose
    pen.arc((cx - 14, cy + 6, cx + 14, cy + 34), 20, 160, mix(skin, (0, 0, 0), 0.38), 6)
    # blush
    if emo in ("happy", "worried", "surprised") or big:
        for sx in (-1, 1):
            pen.ell(cx + sx * (ex + 36), cy + 34, 18, 11, mix(skin, (232, 90, 100), 0.45), ow=0)

    # mustache (man / elder)
    my = cy + 56
    if kind in ("man", "elder"):
        mc = hair if kind == "man" else (160, 160, 166)
        pen.poly([(cx - 62, my + 4), (cx - 30, my - 16), (cx, my - 6), (cx + 30, my - 16), (cx + 62, my + 4),
                  (cx + 40, my + 22), (cx, my + 8), (cx - 40, my + 22)], mc, ow=6)
    # glasses (elder, hijab)
    if kind in ("elder",) or spec.get("glasses"):
        for sx in (-1, 1):
            pen.ell(cx + sx * ex, ey, er[0] + 10, er[1] + 8, None, ow=0)
            pen.d.ellipse(tuple(v * k for v in (cx + sx * ex - er[0] - 10, ey - er[1] - 8, cx + sx * ex + er[0] + 10, ey + er[1] + 8)),
                          outline=(60, 50, 50), width=int(6 * k))
        pen.line([(cx - ex + er[0] + 10, ey), (cx + ex - er[0] - 10, ey)], (60, 50, 50), 6)

    # mouth
    my = cy + 78 if kind in ("man", "elder") else cy + 84
    lip = (150, 70, 70)
    inner = (96, 36, 44)
    if mouth == "closed":
        if emo in ("happy",):
            pen.arc((cx - 40, my - 28, cx + 40, my + 24), 15, 165, OL, 8)
        elif emo in ("sad", "worried", "angry"):
            pen.arc((cx - 34, my - 6, cx + 34, my + 40), 200, 340, OL, 8)
        elif emo == "surprised":
            pen.ell(cx, my + 6, 16, 20, inner, ow=7)
        else:
            pen.line([(cx - 26, my + 6), (cx + 26, my + 6)], OL, 8)
    else:
        if mouth == "small":
            pen.ell(cx, my + 8, 22, 14, inner, ow=7)
        elif mouth == "o":
            pen.ell(cx, my + 12, 20, 26, inner, ow=7)
        elif mouth == "e":
            pen.ell(cx, my + 8, 34, 15, inner, ow=7)
            pen.line([(cx - 24, my + 2), (cx + 24, my + 2)], (255, 255, 255), 6, caps=False)
        else:  # wide
            pen.poly([(cx - 42, my - 4), (cx - 20, my - 8), (cx + 20, my - 8), (cx + 42, my - 4), (cx + 34, my + 28),
                      (cx, my + 40), (cx - 34, my + 28)], inner, ow=7)
            pen.ell(cx, my + 28, 18, 10, (214, 100, 110), ow=0)
            pen.line([(cx - 30, my - 2), (cx + 30, my - 2)], (255, 255, 255), 7, caps=False)
    img = pen.im.resize((int(FACE_W * SP), int(FACE_H * SP)), Image.LANCZOS)
    return img, hx - FACE_W / 2, hy - FACE_H / 2 + (0 if kind != "hijab" else 4)


# ================================================================== BACKGROUNDS
BW, BH = 720, 1280


def _grad(w, h, c1, c2, vertical=True):
    a = Image.new("RGB", (1, 2), c1)
    a.putpixel((0, 1), c2)
    return a.resize((w, h), Image.BILINEAR) if vertical else a.rotate(90, expand=True).resize((w, h), Image.BILINEAR)


SKY = {"day": ((118, 190, 238), (214, 238, 252)), "eve": ((70, 60, 120), (250, 168, 110)), "night": ((14, 20, 52), (46, 52, 104)),
       "dawn": ((120, 150, 214), (252, 208, 170))}


def _sun_moon(d, mood, x, y, r):
    if mood == "night":
        d.ellipse((x - r, y - r, x + r, y + r), fill=(250, 244, 214))
        d.ellipse((x - r + r * 0.5, y - r - r * 0.1, x + r + r * 0.5, y + r - r * 0.1), fill=SKY["night"][0])
    else:
        glow = (255, 236, 170) if mood != "eve" else (255, 214, 140)
        d.ellipse((x - r * 1.6, y - r * 1.6, x + r * 1.6, y + r * 1.6), fill=mix(glow, SKY[mood][1], 0.6))
        d.ellipse((x - r, y - r, x + r, y + r), fill=glow if mood != "eve" else (255, 196, 120))


def _stars(d, k, n=40, seed=3):
    import random
    rnd = random.Random(seed)
    for _ in range(n):
        x, y = rnd.uniform(0, BW), rnd.uniform(0, BH * 0.5)
        r = rnd.uniform(1.5, 3.5)
        d.ellipse((x * k - r * k, y * k - r * k, x * k + r * k, y * k + r * k), fill=(255, 250, 220))


def _buildings(d, k, base_y, mood, seed=1, layers=2, top=420):
    import random
    rnd = random.Random(seed)
    tone = {"day": [(166, 190, 214), (136, 160, 190)], "eve": [(116, 96, 140), (84, 72, 112)], "night": [(40, 48, 88), (28, 34, 68)],
            "dawn": [(150, 160, 196), (120, 130, 170)]}[mood]
    for li in range(layers):
        x = -20
        while x < BW + 20:
            w = rnd.randint(70, 140)
            h = rnd.randint(150, 330) * (1 - li * 0.25)
            c = tone[li]
            d.rectangle((x * k, (base_y - h) * k, (x + w) * k, base_y * k), fill=c)
            for wy in range(int(base_y - h + 24), int(base_y - 30), 44):
                for wx in range(int(x + 14), int(x + w - 18), 32):
                    lit = mood in ("night", "eve") and rnd.random() < 0.45
                    d.rectangle((wx * k, wy * k, (wx + 14) * k, (wy + 20) * k), fill=(255, 220, 130) if lit else mix(c, (255, 255, 255), 0.22))
            x += w + rnd.randint(-8, 10)


def _tree(d, k, x, y, s, mood):
    lt = {"day": (96, 172, 104), "eve": (74, 120, 92), "night": (26, 62, 64), "dawn": (92, 150, 108)}[mood]
    dk = mix(lt, (0, 0, 0), 0.18)
    d.rectangle(((x - 14 * s) * k, y * k, (x + 14 * s) * k, (y + 110 * s) * k), fill=(110, 78, 58))
    for dx, dy, r in [(0, -40, 74), (-52, 0, 54), (52, 0, 54), (0, 10, 62)]:
        d.ellipse(((x + (dx - r) * s) * k, (y + (dy - r) * s) * k, (x + (dx + r) * s) * k, (y + (dy + r) * s) * k), fill=lt)
    d.ellipse(((x - 34 * s) * k, (y - 90 * s) * k, (x + 20 * s) * k, (y - 46 * s) * k), fill=dk)


def _plant(d, k, x, y, s, mood):
    pot = (206, 120, 90) if mood != "night" else (130, 82, 70)
    gr = (82, 164, 102) if mood != "night" else (40, 100, 80)
    for a in (-50, -20, 0, 20, 50):
        ax = x + math.sin(math.radians(a)) * 70 * s
        ay = y - math.cos(math.radians(a)) * 90 * s
        d.polygon([((x - 8 * s) * k, y * k), ((x + 8 * s) * k, y * k), (ax * k, ay * k)], fill=gr)
        d.ellipse(((ax - 20 * s) * k, (ay - 14 * s) * k, (ax + 20 * s) * k, (ay + 14 * s) * k), fill=gr)
    d.polygon([((x - 36 * s) * k, y * k), ((x + 36 * s) * k, y * k), ((x + 26 * s) * k, (y + 56 * s) * k), ((x - 26 * s) * k, (y + 56 * s) * k)], fill=pot)


def _window(d, k, x0, y0, x1, y1, mood, frame=(246, 240, 230)):
    c1, c2 = SKY[mood]
    sky = _grad(int(x1 - x0), int(y1 - y0), c1, c2)
    return sky


def bg(name, mood="day"):
    """Returns an RGB image BW x BH."""
    k = 2.0
    im = Image.new("RGB", (int(BW * k), int(BH * k)), (255, 255, 255))
    d = ImageDraw.Draw(im)
    night = mood == "night"
    eve = mood == "eve"
    wall = {"day": (246, 226, 204), "eve": (226, 176, 150), "night": (52, 56, 96), "dawn": (240, 214, 196)}[mood]
    floor = {"day": (186, 138, 100), "eve": (140, 96, 80), "night": (36, 34, 62), "dawn": (180, 136, 104)}[mood]
    dark = lambda c, a=0.2: mix(c, (0, 0, 0), a)  # noqa: E731

    def sky_rect(x0, y0, x1, y1):
        c1, c2 = SKY[mood]
        im.paste(_grad(int((x1 - x0) * k), int((y1 - y0) * k), c1, c2), (int(x0 * k), int(y0 * k)))

    if name in ("room", "bedroom", "kidsroom", "office", "kitchen", "shop"):
        d.rectangle((0, 0, BW * k, BH * k), fill=wall)
        fy = 880
        # skirting + floor
        d.rectangle((0, fy * k, BW * k, BH * k), fill=floor)
        d.rectangle((0, (fy - 14) * k, BW * k, fy * k), fill=dark(wall, 0.16))
        for i in range(0, BW + 200, 130):
            d.line([(i * k, fy * k), ((i - 160 + (i - 360) * 0.5) * k, BH * k)], fill=dark(floor, 0.18), width=int(3 * k))
        if name in ("room", "bedroom", "kidsroom", "kitchen", "office"):
            # window
            wx0, wy0, wx1, wy1 = (410, 250, 650, 580) if name != "office" else (60, 220, 320, 560)
            d.rectangle(((wx0 - 14) * k, (wy0 - 14) * k, (wx1 + 14) * k, (wy1 + 14) * k), fill=(250, 246, 238) if not night else (170, 170, 200))
            sky_rect(wx0, wy0, wx1, wy1)
            wd = ImageDraw.Draw(im)
            if night:
                _stars(wd, k, 16, seed=5)
            _sun_moon(wd, mood, (wx0 + wx1) / 2 + 40, wy0 + 90, 40)
            _buildings(wd, k, wy1, mood, seed=7, layers=1)
            d.rectangle((wx0 * k, wy0 * k, wx1 * k, wy1 * k), outline=(250, 246, 238) if not night else (170, 170, 200), width=int(10 * k))
            d.line([((wx0 + wx1) / 2 * k, wy0 * k), ((wx0 + wx1) / 2 * k, wy1 * k)], fill=(250, 246, 238) if not night else (170, 170, 200), width=int(10 * k))
            d.line([(wx0 * k, (wy0 + wy1) / 2 * k), (wx1 * k, (wy0 + wy1) / 2 * k)], fill=(250, 246, 238) if not night else (170, 170, 200), width=int(10 * k))
            # curtains
            cc = (226, 120, 130) if not night else (120, 80, 120)
            d.polygon([((wx0 - 40) * k, (wy0 - 40) * k), ((wx0 + 40) * k, (wy0 - 40) * k), ((wx0 + 20) * k, (wy1 + 60) * k), ((wx0 - 40) * k, (wy1 + 60) * k)], fill=cc)
            d.polygon([((wx1 + 40) * k, (wy0 - 40) * k), ((wx1 - 40) * k, (wy0 - 40) * k), ((wx1 - 20) * k, (wy1 + 60) * k), ((wx1 + 40) * k, (wy1 + 60) * k)], fill=cc)
        if name == "room":
            # sofa
            sc_ = (112, 168, 170) if not night else (60, 90, 110)
            d.rounded_rectangle((20 * k, 700 * k, 400 * k, 880 * k), radius=40 * k, fill=sc_)
            d.rounded_rectangle((0, 760 * k, 440 * k, 890 * k), radius=30 * k, fill=dark(sc_, 0.12))
            d.rounded_rectangle((50 * k, 740 * k, 190 * k, 820 * k), radius=26 * k, fill=mix(sc_, (255, 255, 255), 0.35))
            d.ellipse((0 * k, 600 * k, 24 * k, 624 * k), fill=wall)
            # frame on wall
            d.rectangle((70 * k, 330 * k, 250 * k, 470 * k), fill=(250, 244, 236), outline=dark(wall, 0.4), width=int(8 * k))
            d.rectangle((90 * k, 350 * k, 230 * k, 450 * k), fill=mix(wall, (120, 170, 150), 0.5))
            _plant(d, k, 620, 880, 1.2, mood)
        elif name == "bedroom":
            bc = (150, 120, 190) if not night else (84, 74, 130)
            d.rounded_rectangle((0, 640 * k, 470 * k, 890 * k), radius=30 * k, fill=(246, 240, 236) if not night else (150, 150, 180))
            d.rounded_rectangle((0, 730 * k, 490 * k, 900 * k), radius=26 * k, fill=bc)
            d.rounded_rectangle((20 * k, 660 * k, 200 * k, 740 * k), radius=30 * k, fill=(252, 250, 246) if not night else (190, 190, 214))
            d.rectangle((520 * k, 700 * k, 640 * k, 880 * k), fill=(160, 112, 84))
            d.ellipse((540 * k, 650 * k, 620 * k, 700 * k), fill=(250, 220, 140) if night else (240, 236, 224))
            if night:
                d.ellipse((470 * k, 560 * k, 690 * k, 780 * k), fill=mix(wall, (255, 214, 120), 0.18))
                d.ellipse((540 * k, 650 * k, 620 * k, 700 * k), fill=(255, 232, 160))
        elif name == "kidsroom":
            d.rectangle((0, 860 * k, BW * k, 900 * k), fill=dark(floor, 0.1))
            d.ellipse((60 * k, 880 * k, 660 * k, 1060 * k), fill=(240, 132, 140) if not night else (140, 70, 100))
            d.ellipse((120 * k, 905 * k, 600 * k, 1030 * k), fill=(252, 214, 118) if not night else (176, 140, 90))
            for i, c in enumerate([(236, 90, 90), (90, 170, 236), (250, 200, 70), (110, 200, 130)]):
                d.rectangle(((40 + i * 60) * k, (800 - (i % 2) * 20) * k, (92 + i * 60) * k, 870 * k), fill=c)
                d.rectangle(((52 + i * 60) * k, (820 - (i % 2) * 20) * k, (80 + i * 60) * k, (846 - (i % 2) * 20) * k), fill=(255, 255, 255))
            d.rectangle((60 * k, 300 * k, 300 * k, 316 * k), fill=(190, 140, 100))
            for i, c in enumerate([(236, 90, 130), (90, 150, 236), (250, 200, 70)]):
                d.rectangle(((80 + i * 66) * k, 236 * k, (130 + i * 66) * k, 300 * k), fill=c)
        elif name == "office":
            d.rectangle((0, 690 * k, BW * k, 730 * k), fill=(150, 110, 80))
            d.rectangle((40 * k, 730 * k, 80 * k, 880 * k), fill=(130, 92, 66))
            d.rectangle((640 * k, 730 * k, 680 * k, 880 * k), fill=(130, 92, 66))
            d.rounded_rectangle((330 * k, 560 * k, 620 * k, 690 * k), radius=10 * k, fill=(60, 64, 78))
            d.rectangle((340 * k, 570 * k, 610 * k, 678 * k), fill=(150, 200, 230) if not night else (90, 120, 190))
            d.rectangle((460 * k, 690 * k, 490 * k, 700 * k), fill=(60, 64, 78))
            d.ellipse((120 * k, 660 * k, 200 * k, 692 * k), fill=(248, 244, 238))
            d.rectangle((200 * k, 640 * k, 214 * k, 690 * k), fill=(230, 100, 90))
        elif name == "kitchen":
            d.rectangle((0, 560 * k, BW * k, 880 * k), fill=mix(wall, (255, 255, 255), 0.4))
            for tx in range(0, BW, 60):
                for ty in range(560, 700, 60):
                    d.rectangle((tx * k, ty * k, (tx + 58) * k, (ty + 58) * k), outline=dark(wall, 0.1), width=int(2 * k))
            cabc = (234, 170, 96) if not night else (130, 96, 90)
            d.rectangle((0, 120 * k, 340 * k, 330 * k), fill=cabc, outline=dark(cabc, 0.3), width=int(6 * k))
            d.line([(170 * k, 120 * k), (170 * k, 330 * k)], fill=dark(cabc, 0.3), width=int(6 * k))
            d.rectangle((0, 690 * k, BW * k, 880 * k), fill=mix(cabc, (255, 255, 255), 0.1), outline=dark(cabc, 0.3), width=int(6 * k))
            d.rectangle((0, 676 * k, BW * k, 700 * k), fill=(236, 234, 230))
            d.rounded_rectangle((470 * k, 610 * k, 560 * k, 676 * k), radius=18 * k, fill=(206, 80, 80))
            d.rectangle((560 * k, 630 * k, 590 * k, 642 * k), fill=(206, 80, 80))
        elif name == "shop":
            d.rectangle((0, 0, BW * k, 130 * k), fill=(220, 90, 80))
            for i in range(0, BW, 80):
                d.polygon([(i * k, 0), ((i + 40) * k, 0), ((i + 40) * k, 130 * k), (i * k, 130 * k)], fill=(250, 240, 230))
            for r_, y in enumerate((220, 400, 580)):
                d.rectangle((0, y * k, BW * k, (y + 14) * k), fill=(156, 108, 76))
                for i in range(12):
                    c = [(236, 90, 90), (250, 200, 70), (90, 160, 236), (110, 196, 130), (170, 120, 220)][(i + r_) % 5]
                    d.rectangle(((10 + i * 60) * k, (y - 110) * k, (60 + i * 60) * k, y * k), fill=c)
                    d.rectangle(((10 + i * 60) * k, (y - 110) * k, (60 + i * 60) * k, (y - 98) * k), fill=mix(c, (255, 255, 255), 0.3))
    elif name in ("street", "balcony", "park"):
        sky_rect(0, 0, BW, 900)
        d = ImageDraw.Draw(im)
        if night:
            _stars(d, k, 60)
        _sun_moon(d, mood, 520, 220, 56)
        # clouds
        if not night:
            for cx_, cy_, s in [(130, 190, 1.0), (360, 120, 0.8), (620, 330, 0.9)]:
                for dx, dy, r in [(0, 0, 40), (44, -12, 34), (-44, -6, 30), (22, 14, 30)]:
                    d.ellipse(((cx_ + (dx - r) * s) * k, (cy_ + (dy - r) * s) * k, (cx_ + (dx + r) * s) * k, (cy_ + (dy + r) * s) * k),
                              fill=(255, 255, 255))
        if name == "street":
            _buildings(d, k, 880, mood, seed=11, layers=2)
            road = (84, 88, 104) if not night else (30, 32, 52)
            d.rectangle((0, 880 * k, BW * k, BH * k), fill=road)
            d.rectangle((0, 880 * k, BW * k, 930 * k), fill=(190, 186, 176) if not night else (80, 80, 110))
            for x in range(20, BW, 150):
                d.rectangle((x * k, 1100 * k, (x + 80) * k, 1116 * k), fill=(240, 220, 110))
            for x in (90, 560):
                d.rectangle((x * k, 560 * k, (x + 10) * k, 880 * k), fill=(70, 72, 84))
                d.ellipse(((x - 20) * k, 530 * k, (x + 30) * k, 580 * k), fill=(255, 236, 160) if night or eve else (230, 230, 220))
        elif name == "park":
            d.ellipse((-200 * k, 760 * k, 920 * k, 1500 * k), fill=(110, 186, 110) if not night else (40, 84, 72))
            d.rectangle((0, 900 * k, BW * k, BH * k), fill=(104, 176, 104) if not night else (36, 78, 66))
            _tree(d, k, 120, 640, 1.5, mood)
            _tree(d, k, 600, 700, 1.2, mood)
            d.rectangle((0, 940 * k, BW * k, 980 * k), fill=(214, 184, 140) if not night else (100, 90, 90))
        else:  # balcony
            _buildings(d, k, 700, mood, seed=21, layers=2)
            d.rectangle((0, 760 * k, BW * k, BH * k), fill=(198, 156, 120) if not night else (60, 52, 74))
            d.rectangle((0, 700 * k, BW * k, 770 * k), fill=(240, 236, 228) if not night else (130, 130, 160))
            for x in range(10, BW, 46):
                d.rectangle((x * k, 600 * k, (x + 12) * k, 700 * k), fill=(240, 236, 228) if not night else (130, 130, 160))
            d.rectangle((0, 590 * k, BW * k, 610 * k), fill=(240, 236, 228) if not night else (130, 130, 160))
            _plant(d, k, 90, 870, 1.5, mood)
            _plant(d, k, 620, 870, 1.2, mood)
    else:  # abstract / generic soft gradient with shapes
        top, bot_ = {"day": ((255, 236, 200), (250, 196, 170)), "eve": ((92, 70, 130), (240, 150, 110)),
                     "night": ((22, 28, 66), (60, 56, 120)), "dawn": ((250, 214, 190), (200, 170, 220))}[mood]
        im.paste(_grad(int(BW * k), int(BH * k), top, bot_), (0, 0))
        d = ImageDraw.Draw(im)
        for (cx_, cy_, r) in [(140, 200, 170), (620, 420, 220), (200, 1000, 260), (640, 1120, 170)]:
            d.ellipse(((cx_ - r) * k, (cy_ - r) * k, (cx_ + r) * k, (cy_ + r) * k), fill=mix(bot_, (255, 255, 255), 0.14))
    out = im.resize((BW, BH), Image.LANCZOS)
    if night and name not in ("bedroom",):
        pass
    if mood == "eve":
        out = Image.blend(out, Image.new("RGB", out.size, (255, 150, 90)), 0.1)
    return out


def bg_wide(name, mood="day", w=1280, h=720, y0=540):
    """16:9 backdrop for long videos: a landscape band cut out of the portrait scene (floor line lands ~y=0.78h)."""
    im = bg(name, mood)
    bh = int(BW * h / w)
    return im.crop((0, y0, BW, y0 + bh)).resize((w, h), Image.LANCZOS)
