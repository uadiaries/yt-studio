"""Cartoon story videos (9:16): scene prep (timings + sfx), frame renderer, video assembly."""
import bisect
import math
import multiprocessing as mp
import os
import subprocess

from PIL import Image, ImageDraw, ImageFilter

import cartoon as C
import doodles
from common import Ctx, F, S2, Theme, clamp, ease_back, ease_out, mix

WALK_T = 1.0
FPS = 24
W, H = 720, 1280
VISEMES = ["wide", "small", "o", "e", "wide", "small", "e", "o"]
YELLOW = (255, 214, 10)
GREEN = (96, 226, 130)

# shot layouts: (n_chars, shot) -> list of (x_center, scale px/unit, head_y or None for ground-based)
GROUND = 1010
SHOTS = {
    (1, "wide"): [(360, 0.80, None)],
    (1, "mid"): [(360, 1.12, 440)],
    (1, "close"): [(360, 1.85, 470)],
    (2, "wide"): [(200, 0.66, None), (520, 0.66, None)],
    (2, "mid"): [(190, 0.92, 520), (530, 0.92, 520)],
    (2, "close"): [(190, 0.92, 520), (530, 0.92, 520)],
    (3, "wide"): [(125, 0.56, None), (360, 0.56, None), (595, 0.56, None)],
    (3, "mid"): [(125, 0.56, None), (360, 0.56, None), (595, 0.56, None)],
    (3, "close"): [(125, 0.56, None), (360, 0.56, None), (595, 0.56, None)],
}


def _cast(sc):
    ids = [sc["who"]] + [o for o in sc.get("others", []) if o != sc["who"]]
    return ids[:3]


# ------------------------------------------------------------------ prep: element timings + sound effects
def prep(sc, tl):
    R, ev = {}, []
    lead, dur = sc["lead"], sc["dur"]
    kind = sc.get("kind", "char")
    if sc.get("badge"):
        R["badge"] = lead + min(0.5, dur * 0.2)
        ev.append((R["badge"], "pop2", 0.9))
    chips = sc.get("chips") or []
    R["chips"] = [lead + dur * (0.22 + 0.3 * i) for i in range(len(chips))]
    for t in R["chips"]:
        ev.append((t, "ding", 0.8))
    if sc.get("icon"):
        R["icon"] = lead + dur * 0.15
        ev.append((R["icon"], "pop", 0.7))
    if kind == "card":
        lines = (sc.get("card") or {}).get("lines") or []
        R["lines"] = [lead + 0.3 + dur * 0.7 * i / max(1, len(lines)) for i in range(len(lines))]
        for i, t in enumerate(R["lines"]):
            for j in range(5):
                ev.append((t + 0.05 * j, "key", 0.6))
    if kind == "cta":
        R["cover"] = 0.15
        R["price"] = lead + 0.5
        R["btn"] = lead + min(dur * 0.55, 2.0)
        ev.append((R["price"], "coin", 0.9))
        ev.append((R["btn"], "pop2", 0.9))
    sc["R"] = R
    return ev


# ------------------------------------------------------------------ renderer
class StoryRenderer:
    W, H = W, H
    GROUND = GROUND
    SHOTS = SHOTS

    def __init__(self, plan, cfg):
        self.plan = plan
        self.sc = plan["scenes"]
        self.starts = [s["t0"] for s in self.sc]
        self.total = plan["total"]
        self.chars = plan["characters"]
        self.th = Theme("sage")
        self.handle = cfg.get("handle", "@uzmaazreen.studio")
        self.platform_line = plan.get("link_line", "Link description mein")
        self.cover = None
        cp = plan.get("cover")
        if isinstance(cp, Image.Image):
            self.cover = cp.convert("RGBA")
        elif cp and os.path.exists(cp):
            try:
                self.cover = Image.open(cp).convert("RGBA")
            except Exception:  # noqa: BLE001
                self.cover = None
        self.bgs, self.bgs_blur, self.bodies, self.faces, self.hud_cache = {}, {}, {}, {}, {}
        # HUD values carry forward from scene to scene
        cur = list(plan.get("hud") or [])
        self.hud = []
        for s in self.sc:
            if s.get("hud"):
                cur = s["hud"]
            self.hud.append(cur)
        mood0 = plan.get("mood", "day")
        # who walks in at the start of each scene: everybody in the first scene, and anyone new or after a change of place
        self.enter = []
        for i, s in enumerate(self.sc):
            cast = _cast(s) if s.get("kind", "char") == "char" else []
            prev = self.sc[i - 1] if i else None
            prev_cast = _cast(prev) if prev and prev.get("kind", "char") == "char" else []
            moved = prev is None or prev.get("bg") != s.get("bg")
            self.enter.append({cid: (+1 if k % 2 == 0 else -1) for k, cid in enumerate(cast) if moved or cid not in prev_cast})
        for i, s in enumerate(self.sc):
            s["_i"] = i
            key = (s.get("bg", "room"), s.get("mood", mood0))
            if key not in self.bgs:
                im = self._make_bg(*key)
                self.bgs[key] = im
                self.bgs_blur[key] = im.filter(ImageFilter.GaussianBlur(5))
            if s.get("kind", "char") == "char":
                for slot, cid in enumerate(_cast(s)):
                    pose = s.get("pose", "down") if cid == s["who"] else s.get("pose2", "down")
                    prop = s.get("prop") if cid == s["who"] else None
                    sc_ = self._slot(s, slot)[1]
                    self._body(cid, pose, prop, sc_)
        if self.cover is not None:
            self.cover = self._fit_cover(self.cover)

    @staticmethod
    def _make_bg(name, mood):
        return C.bg(name, mood)

    # -------------------------------------------------------------- caches
    def _slot(self, sc, slot):
        n = len(_cast(sc))
        return self.SHOTS[(n, sc.get("shot", "wide"))][slot]

    def _body(self, cid, pose, prop, scale):
        key = (cid, pose, prop or "", round(scale, 3))
        if key not in self.bodies:
            back, front = C.build_body(self.chars[cid], pose, prop)
            f = scale / C.SP
            size = (max(1, int(back.width * f)), max(1, int(back.height * f)))
            self.bodies[key] = (back.resize(size, Image.LANCZOS), front.resize(size, Image.LANCZOS))
        return self.bodies[key]

    def _face(self, cid, emo, mouth, blink, scale):
        key = (cid, emo, mouth, blink, round(scale, 3))
        if key not in self.faces:
            img, ox, oy = C.build_face(self.chars[cid], emo, mouth, blink)
            f = scale / C.SP
            self.faces[key] = (img.resize((max(1, int(img.width * f)), max(1, int(img.height * f))), Image.LANCZOS), ox * scale, oy * scale)
        return self.faces[key]

    @staticmethod
    def _fit_cover(im):
        w = 400
        h = int(im.height * w / im.width)
        if h > 470:
            h = 470
            w = int(im.width * h / im.height)
        return im.resize((w, h), Image.LANCZOS)

    # -------------------------------------------------------------- lipsync
    @staticmethod
    def _active(sc, rel):
        cur = None
        for i, (w, a, b) in enumerate(sc["wt"]):
            if a <= rel:
                cur = (i, w, a, b)
            else:
                break
        return cur

    def _mouth(self, sc, ta):
        rel = ta - sc["lead"]
        cur = self._active(sc, rel)
        if cur is None:
            return "closed"
        i, w, a, b = cur
        if rel > b + 0.03:
            return "closed"
        dur = max(0.05, b - a)
        syll = max(1, round(len(w) / 2.6))
        k = (rel - a) / dur * syll
        op = math.sin(math.pi * (k - int(k))) ** 0.8
        if op < 0.22:
            return "closed"
        if op < 0.45:
            return "small"
        return VISEMES[(sum(ord(c) for c in w) + int(k)) % len(VISEMES)]

    @staticmethod
    def _blink(t):
        return (t % 3.4) < 0.13 or ((t + 1.9) % 5.6) < 0.12

    # -------------------------------------------------------------- pieces
    def _caption(self, f, sc, ta, y=830):
        rel = ta - sc["lead"]
        cur = self._active(sc, rel)
        if cur is None or rel > sc["wt"][-1][2] + 0.45:
            return
        idx = cur[0]
        words = [w for w, _a, _b in sc["wt"]]
        d = ImageDraw.Draw(f)
        font = F("Bold", 56)
        space = d.textlength(" ", font=font) + 6
        for n in (3, 2, 1):
            g0 = (idx // n) * n
            chunk = list(range(g0, min(len(words), g0 + n)))
            widths = [d.textlength(words[i], font=font) for i in chunk]
            total = sum(widths) + space * (len(chunk) - 1)
            if total <= 650:
                break
        x = 360 - total / 2
        for i, wd in zip(chunk, widths):
            w_ = words[i]
            colr = (255, 255, 255)
            if i == idx:
                colr = GREEN if any(ch.isdigit() or ch == "₹" for ch in w_) else YELLOW
            d.text((x, y), w_, font=font, fill=colr, anchor="lm", stroke_width=9, stroke_fill=(18, 12, 14))
            x += wd + space

    def _hud(self, f, sc_i, ta, stats_on=True):
        d = ImageDraw.Draw(f, "RGBA")
        label = (self.plan.get("series") or "STORY").upper()
        part = self.plan.get("part")
        if part:
            label += f" · PART {part}"
        font = F("Bold", 22)
        tw = d.textlength(label, font=font)
        d.rounded_rectangle((360 - tw / 2 - 26, 96, 360 + tw / 2 + 26, 138), radius=21, fill=(18, 14, 22, 175), outline=(255, 214, 10, 220), width=2)
        d.text((360, 117), label, font=font, fill=(255, 255, 255), anchor="mm")
        stats = self.hud[sc_i] if stats_on else []
        if stats:
            n = len(stats)
            bw = 190
            gap = 14
            x0 = 360 - (n * bw + (n - 1) * gap) / 2
            for i, s in enumerate(stats[:3]):
                x = x0 + i * (bw + gap)
                d.rounded_rectangle((x, 152, x + bw, 218), radius=14, fill=(18, 14, 22, 165), outline=(255, 255, 255, 60), width=1)
                d.text((x + 16, 170), str(s.get("l", "")).upper(), font=F("Medium", 15), fill=(205, 200, 215), anchor="lm")
                d.text((x + 16, 198), str(s.get("v", "-")), font=F("Bold", 26), fill=(255, 255, 255), anchor="lm")

    def _badge(self, f, text, x, y, ta, t0, ang=-8):
        p = ease_back((ta - t0) / 0.35) if ta >= t0 else 0
        if p <= 0:
            return
        font = F("Bold", 46)
        tmp = ImageDraw.Draw(Image.new("RGB", (4, 4)))
        tw = tmp.textlength(text.upper(), font=font)
        im = Image.new("RGBA", (int(tw) + 70, 92), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((4, 8, im.width - 4, 88), radius=14, fill=(0, 0, 0, 80))
        d.rounded_rectangle((0, 0, im.width - 8, 80), radius=14, fill=(226, 60, 56), outline=(255, 255, 255), width=4)
        d.text(((im.width - 8) / 2, 41), text.upper(), font=font, fill=(255, 255, 255), anchor="mm")
        im = im.rotate(ang, expand=True, resample=Image.BICUBIC)
        if abs(p - 1) > 0.02:
            im = im.resize((max(1, int(im.width * p)), max(1, int(im.height * p))), Image.BILINEAR)
        f.paste(im, (int(x - im.width / 2), int(y - im.height / 2)), im)

    def _chips(self, f, chips, times, ta, y0=250):
        d = ImageDraw.Draw(f, "RGBA")
        font = F("Bold", 30)
        for i, (txt, t0) in enumerate(zip(chips, times)):
            p = ease_back((ta - t0) / 0.3) if ta >= t0 else 0
            if p <= 0:
                continue
            tw = d.textlength(txt.upper(), font=font)
            w = tw + 92
            x = 70
            y = y0 + i * 74
            slide = (1 - min(1, p)) * -260
            d.rounded_rectangle((x + slide, y, x + slide + w, y + 60), radius=30, fill=(255, 255, 255, 245), outline=(30, 24, 30), width=3)
            d.ellipse((x + slide + 12, y + 12, x + slide + 48, y + 48), fill=(70, 184, 100))
            d.line([(x + slide + 21, y + 31), (x + slide + 28, y + 38), (x + slide + 40, y + 22)], fill=(255, 255, 255), width=5, joint="curve")
            d.text((x + slide + 62, y + 31), txt.upper(), font=font, fill=(30, 24, 30), anchor="lm")

    def _bubble(self, f, icon, t0, ta, x, y):
        if ta < t0:
            return
        p = ease_back((ta - t0) / 0.4)
        r = 120
        S = 2
        im = Image.new("RGBA", (int((r * 2 + 30) * S), int((r * 2 + 60) * S)), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx, cy = (r + 15) * S, (r + 10) * S
        d.ellipse((cx - r * S, cy - r * S * 0.9, cx + r * S, cy + r * S * 0.9), fill=(255, 255, 255), outline=(30, 24, 30), width=5 * S)
        for (bx, by, br) in [(-60, 1.1, 22), (-86, 1.32, 13)]:
            d.ellipse((cx + bx * S - br * S, cy + by * r * S * 0.95 - br * S, cx + bx * S + br * S, cy + by * r * S * 0.95 + br * S),
                      fill=(255, 255, 255), outline=(30, 24, 30), width=4 * S)
        ctx = Ctx(im, self.th, im.width // S, im.height // S)
        doodles.draw(ctx, icon, cx / S, cy / S, 78, prog=clamp((ta - t0 - 0.15) / 0.9), ink=(40, 30, 40))
        im = im.reduce(S)
        if abs(p - 1) > 0.02:
            im = im.resize((max(1, int(im.width * p)), max(1, int(im.height * p))), Image.BILINEAR)
        f.paste(im, (int(x - im.width / 2), int(y - im.height / 2)), im)

    # -------------------------------------------------------------- scene kinds
    def _bg_frame(self, sc, ta):
        key = (sc.get("bg", "room"), sc.get("mood", self.plan.get("mood", "day")))
        close = sc.get("shot") == "close" and sc.get("kind", "char") == "char"
        src = self.bgs_blur[key] if close else self.bgs[key]
        z = 1.0 + 0.05 * clamp(ta / max(1.0, sc["len"]))
        w, h = W / z, H / z
        x0, y0 = (W - w) / 2, (H - h) * 0.55
        return src.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h)) if z > 1.001 else src.copy()

    def _draw_chars(self, f, sc, t, ta):
        ids = _cast(sc)
        R = sc.get("R", {})
        pop = ease_back(ta / 0.4)
        for slot, cid in enumerate(ids):
            x, s, head_y = self._slot(sc, slot)
            g = C.geo(self.chars[cid].get("kind", "man"))
            speaker = cid == sc["who"]
            pose = sc.get("pose", "down") if speaker else sc.get("pose2", "down")
            prop = sc.get("prop") if speaker else None
            back, front = self._body(cid, pose, prop, s)
            if head_y is None:
                top = self.GROUND - g["foot"] * s
            else:
                top = head_y - g["hc"][1] * s
            left = x - 320 * s
            bob = math.sin(t * 2.0 + slot) * 4 * s
            side = self.enter[sc["_i"]].get(cid) if "_i" in sc else None
            if side and ta < WALK_T:            # walking in from the edge, with a step-bob
                u = clamp(ta / WALK_T)
                x += -side * ((1 - u) ** 2) * self.W * 0.45
                bob = -abs(math.sin(ta * 9.5)) * 16 * s * (1 - u * 0.5)
            elif side:
                pass
            else:
                bob += (1 - clamp(pop)) * 40
            left = x - 320 * s
            emo = sc.get("emo", "neutral") if speaker else sc.get("emo2", "neutral")
            mouth = self._mouth(sc, ta) if speaker else "closed"
            face, ox, oy = self._face(cid, emo, mouth, self._blink(t + slot * 0.7), s)
            y = int(top + bob)
            sh = Image.new("RGBA", (int(300 * s * 1.1), int(46 * s * 1.1)), (0, 0, 0, 0))
            ImageDraw.Draw(sh).ellipse((0, 0, sh.width - 1, sh.height - 1), fill=(0, 0, 0, 70))
            if head_y is None:
                f.paste(sh, (int(x - sh.width / 2), int(self.GROUND - 6 * s)), sh)
            f.paste(back, (int(left), y), back)
            f.paste(face, (int(left + ox), int(y + oy)), face)
            f.paste(front, (int(left), y), front)

    def _card(self, f, sc, ta):
        R = sc.get("R", {})
        card = sc.get("card") or {}
        p = ease_back(ta / 0.45)
        im = Image.new("RGBA", (560, 640), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((14, 22, 548, 632), radius=22, fill=(0, 0, 0, 70))
        d.rounded_rectangle((0, 0, 534, 610), radius=22, fill=(250, 246, 232), outline=(60, 44, 40), width=5)
        for yy in range(150, 590, 46):
            d.line([(30, yy), (504, yy)], fill=(190, 206, 226), width=2)
        d.line([(70, 0), (70, 610)], fill=(232, 150, 150), width=3)
        d.text((267, 70), str(card.get("title", "")).upper(), font=F("Bold", 44), fill=(50, 40, 44), anchor="mm")
        d.line([(120, 104), (414, 104)], fill=(50, 40, 44), width=4)
        font = F("Medium", 34)
        y = 160
        for i, ln in enumerate(card.get("lines", [])):
            t0 = R.get("lines", [0] * 9)[i] if i < len(R.get("lines", [])) else 0
            if ta < t0:
                continue
            k = int(len(ln) * clamp((ta - t0) / 0.6)) + (1 if ta - t0 >= 0.6 else 0)
            txt = f"{i + 1}. " + ln[:k] if card.get("numbered", True) else ln[:k]
            d.text((88, y + 20), txt, font=font, fill=(48, 36, 120), anchor="lm")
            y += 92
        im = im.rotate(-2.5, expand=True, resample=Image.BICUBIC)
        if abs(p - 1) > 0.02:
            im = im.resize((max(1, int(im.width * p)), max(1, int(im.height * p))), Image.BILINEAR)
        f.paste(im, (int(360 - im.width / 2), int(560 - im.height / 2)), im)

    def _ch(self):
        return self.cover.height if self.cover is not None else 470

    def _cta(self, f, sc, ta):
        R = sc.get("R", {})
        d = ImageDraw.Draw(f, "RGBA")
        p = ease_back((ta - R.get("cover", 0.15)) / 0.5)
        if self.cover is not None:
            im = self.cover
        else:
            im = Image.new("RGBA", (340, 470), (0, 0, 0, 0))
            dd = ImageDraw.Draw(im)
            dd.rounded_rectangle((0, 0, 339, 469), radius=22, fill=(250, 246, 232), outline=(60, 44, 40), width=5)
            words, lines, cur = str(sc.get("product_title", "")).upper().split(), [], ""
            for w_ in words:
                if cur and dd.textlength(cur + " " + w_, font=F("Bold", 36)) > 290:
                    lines.append(cur)
                    cur = w_
                else:
                    cur = (cur + " " + w_).strip()
            lines.append(cur)
            for j, ln in enumerate(lines):
                dd.text((170, 235 + (j - (len(lines) - 1) / 2) * 46), ln, font=F("Bold", 36), fill=(50, 40, 44), anchor="mm")
        sh = Image.new("RGBA", (im.width + 60, im.height + 60), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((30, 40, im.width + 30, im.height + 40), radius=20, fill=(0, 0, 0, 120))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        sh.alpha_composite(im, (30, 30))
        sh = sh.rotate(-3, expand=True, resample=Image.BICUBIC)
        if abs(p - 1) > 0.02:
            sh = sh.resize((max(1, int(sh.width * p)), max(1, int(sh.height * p))), Image.BILINEAR)
        cy = 150 + self._ch() / 2 + 10
        f.paste(sh, (int(360 - sh.width / 2), int(cy - sh.height / 2 + math.sin(ta * 1.6) * 4)), sh)
        by = 150 + self._ch() + 66
        if ta >= R.get("price", 99):
            pp = ease_back((ta - R["price"]) / 0.35)
            font = F("Bold", 50)
            txt = str(sc.get("price", ""))
            tw = d.textlength(txt, font=font)
            w = (tw + 70) * pp
            d.rounded_rectangle((360 - w / 2, by - 36, 360 + w / 2, by + 36), radius=36, fill=(255, 214, 10), outline=(30, 24, 30), width=4)
            if pp > 0.8:
                d.text((360, by), txt, font=font, fill=(30, 24, 30), anchor="mm")
        if ta >= R.get("btn", 99):
            bp = ease_back((ta - R["btn"]) / 0.4)
            pulse = 1 + 0.03 * math.sin((ta - R["btn"]) * 6)
            font = F("Bold", 34)
            txt = self.platform_line
            tw = d.textlength(txt, font=font)
            w, h = (tw + 80) * bp * pulse, 70 * bp * pulse
            by2 = by + 84
            d.rounded_rectangle((360 - w / 2, by2 - h / 2, 360 + w / 2, by2 + h / 2), radius=35, fill=(226, 60, 56), outline=(255, 255, 255), width=4)
            if bp > 0.8:
                d.text((360, by2), txt, font=font, fill=(255, 255, 255), anchor="mm")

    # -------------------------------------------------------------- frame
    def frame(self, t):
        si = max(0, bisect.bisect_right(self.starts, t) - 1)
        sc = self.sc[si]
        ta = t - sc["t0"]
        kind = sc.get("kind", "char")
        f = self._bg_frame(sc, ta)
        R = sc.get("R", {})
        if kind == "char":
            self._draw_chars(f, sc, t, ta)
            if sc.get("icon"):
                self._bubble(f, sc["icon"], R.get("icon", 99), ta, 520, 330)
            if sc.get("chips"):
                self._chips(f, sc["chips"], R.get("chips", []), ta)
            if sc.get("badge"):
                self._badge(f, sc["badge"], 230, 275, ta, R.get("badge", 99))
        elif kind == "card":
            self._card(f, sc, ta)
        elif kind == "cta":
            self._cta(f, sc, ta)
        self._hud(f, si, ta, stats_on=kind != "cta")
        self._caption(f, sc, ta, y=890 if kind == "cta" else 830)
        # soft vignette at the edges via a thin gradient bar at the bottom (keeps UI overlays readable)
        d = ImageDraw.Draw(f)
        d.rectangle((0, 0, int(W * clamp(t / self.total)), 5), fill=(255, 214, 10))
        return f


_R = None


def _work(i):
    return _R.frame(i / FPS).tobytes()


def render_video(plan, cfg, wav, out_mp4, workers=None, max_seconds=None, renderer=None):
    global _R
    _R = (renderer or StoryRenderer)(plan, cfg)
    total = plan["total"] if max_seconds is None else min(plan["total"], max_seconds)
    n = int(total * FPS)
    workers = workers or max(1, mp.cpu_count())
    cmd = ["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{_R.W}x{_R.H}",
           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "21",
           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "160k", "-t", f"{total:.2f}", "-movflags", "+faststart", out_mp4]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    ctx = mp.get_context("fork")
    with ctx.Pool(workers) as pool:
        for k, b in enumerate(pool.imap(_work, range(n), chunksize=6)):
            p.stdin.write(b)
            if k % 300 == 0:
                print(f"  frame {k}/{n}", flush=True)
    p.stdin.close()
    p.wait()
    if p.returncode != 0:
        raise RuntimeError("ffmpeg failed")
    return _R
