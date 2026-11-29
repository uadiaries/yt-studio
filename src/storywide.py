"""16:9 (1280x720) cartoon story renderer for long videos. Reuses every piece of the 9:16 engine, only layout differs."""
import bisect
import math

from PIL import Image, ImageDraw, ImageFilter

import cartoon as C
import story
from common import F, clamp, ease_back
from story import GREEN, YELLOW, StoryRenderer

CX = 640


class WideRenderer(StoryRenderer):
    W, H = 1280, 720
    GROUND = 655
    SHOTS = {
        (1, "wide"): [(CX, 0.56, None)],
        (1, "mid"): [(CX, 0.66, 262)],
        (1, "close"): [(CX, 0.98, 300)],
        (2, "wide"): [(430, 0.54, None), (850, 0.54, None)],
        (2, "mid"): [(400, 0.66, 262), (880, 0.66, 262)],
        (2, "close"): [(400, 0.66, 262), (880, 0.66, 262)],
        (3, "wide"): [(290, 0.48, None), (640, 0.48, None), (990, 0.48, None)],
        (3, "mid"): [(290, 0.48, None), (640, 0.48, None), (990, 0.48, None)],
        (3, "close"): [(290, 0.48, None), (640, 0.48, None), (990, 0.48, None)],
    }

    def __init__(self, plan, cfg):
        chs = plan.get("chapters") or []
        self.ch_starts = [c["scene"] for c in chs]
        self.ch_titles = [c["title"] for c in chs]
        super().__init__(plan, cfg)

    @staticmethod
    def _make_bg(name, mood):
        return C.bg_wide(name, mood)

    # ------------------------------------------------------------ pieces
    def _bg_frame(self, sc, ta):
        W, H = self.W, self.H
        key = (sc.get("bg", "room"), sc.get("mood", self.plan.get("mood", "day")))
        close = sc.get("shot") == "close" and sc.get("kind", "char") == "char"
        src = self.bgs_blur[key] if close else self.bgs[key]
        z = 1.0 + 0.04 * clamp(ta / max(1.0, sc["len"]))
        w, h = W / z, H / z
        x0, y0 = (W - w) / 2, (H - h) * 0.7
        return src.resize((W, H), Image.BILINEAR, box=(x0, y0, x0 + w, y0 + h)) if z > 1.001 else src.copy()

    def _caption(self, f, sc, ta, y=672):
        rel = ta - sc["lead"]
        cur = self._active(sc, rel)
        if cur is None or rel > sc["wt"][-1][2] + 0.45:
            return
        idx = cur[0]
        words = [w for w, _a, _b in sc["wt"]]
        d = ImageDraw.Draw(f)
        font = F("Bold", 50)
        space = d.textlength(" ", font=font) + 6
        for n in (4, 3, 2, 1):
            g0 = (idx // n) * n
            chunk = list(range(g0, min(len(words), g0 + n)))
            widths = [d.textlength(words[i], font=font) for i in chunk]
            total = sum(widths) + space * (len(chunk) - 1)
            if total <= 1100:
                break
        x = CX - total / 2
        for i, wd in zip(chunk, widths):
            w_ = words[i]
            colr = (255, 255, 255)
            if i == idx:
                colr = GREEN if any(ch.isdigit() or ch == "₹" for ch in w_) else YELLOW
            d.text((x, y), w_, font=font, fill=colr, anchor="lm", stroke_width=8, stroke_fill=(18, 12, 14))
            x += wd + space

    def _chapter_idx(self, si):
        return max(0, bisect.bisect_right(self.ch_starts, si) - 1) if self.ch_starts else None

    def _hud(self, f, sc_i, ta, stats_on=True):
        d = ImageDraw.Draw(f, "RGBA")
        label = (self.plan.get("series") or "STORY").upper()
        ci = self._chapter_idx(sc_i)
        if ci is not None and self.ch_titles:
            label += f"  ·  {ci + 1}/{len(self.ch_titles)}  {self.ch_titles[ci].upper()}"
        font = F("Bold", 20)
        tw = d.textlength(label, font=font)
        d.rounded_rectangle((26, 24, 26 + tw + 44, 66), radius=21, fill=(18, 14, 22, 185), outline=(255, 214, 10, 230), width=2)
        d.text((48, 45), label, font=font, fill=(255, 255, 255), anchor="lm")
        stats = self.hud[sc_i] if stats_on else []
        if stats:
            bw, gap = 190, 12
            x0 = self.W - 26 - (len(stats) * bw + (len(stats) - 1) * gap)
            for i, s in enumerate(stats[:3]):
                x = x0 + i * (bw + gap)
                d.rounded_rectangle((x, 24, x + bw, 88), radius=14, fill=(18, 14, 22, 175), outline=(255, 255, 255, 60), width=1)
                d.text((x + 16, 42), str(s.get("l", "")).upper(), font=F("Medium", 15), fill=(205, 200, 215), anchor="lm")
                d.text((x + 16, 70), str(s.get("v", "-")), font=F("Bold", 26), fill=(255, 255, 255), anchor="lm")

    def _chips(self, f, chips, times, ta, y0=130):
        d = ImageDraw.Draw(f, "RGBA")
        font = F("Bold", 28)
        for i, (txt, t0) in enumerate(zip(chips, times)):
            p = ease_back((ta - t0) / 0.3) if ta >= t0 else 0
            if p <= 0:
                continue
            w = d.textlength(txt.upper(), font=font) + 88
            x, y = 40, y0 + i * 68
            slide = (1 - min(1, p)) * -300
            d.rounded_rectangle((x + slide, y, x + slide + w, y + 56), radius=28, fill=(255, 255, 255, 245), outline=(30, 24, 30), width=3)
            d.ellipse((x + slide + 10, y + 10, x + slide + 46, y + 46), fill=(70, 184, 100))
            d.line([(x + slide + 19, y + 29), (x + slide + 26, y + 36), (x + slide + 38, y + 20)], fill=(255, 255, 255), width=5, joint="curve")
            d.text((x + slide + 58, y + 29), txt.upper(), font=font, fill=(30, 24, 30), anchor="lm")

    def _card(self, f, sc, ta):
        # same notebook page, drawn by the parent into a scratch canvas then pasted centred and scaled
        tmp = Image.new("RGBA", (720, 1280), (0, 0, 0, 0))
        story.StoryRenderer._card(self, tmp, sc, ta)
        bbox = tmp.getbbox()
        if not bbox:
            return
        crop = tmp.crop(bbox)
        k = 560 / crop.height
        crop = crop.resize((max(1, int(crop.width * k)), 560), Image.LANCZOS)
        f.paste(crop, (CX - crop.width // 2, 340 - crop.height // 2), crop)

    def _cta(self, f, sc, ta):
        R = sc.get("R", {})
        d = ImageDraw.Draw(f, "RGBA")
        p = ease_back((ta - R.get("cover", 0.15)) / 0.5)
        tmp = Image.new("RGBA", (720, 1280), (0, 0, 0, 0))
        # cover (parent draws cover + price + button stacked; reuse only the cover bit by drawing here)
        if self.cover is not None:
            im = self.cover
        else:
            im = Image.new("RGBA", (340, 470), (0, 0, 0, 0))
            dd = ImageDraw.Draw(im)
            dd.rounded_rectangle((0, 0, 339, 469), radius=22, fill=(250, 246, 232), outline=(60, 44, 40), width=5)
            words, lines, cur = str(sc.get("product_title", "")).upper().split(), [], ""
            for w_ in words:
                if cur and dd.textlength(cur + " " + w_, font=F("Bold", 34)) > 290:
                    lines.append(cur)
                    cur = w_
                else:
                    cur = (cur + " " + w_).strip()
            lines.append(cur)
            for j, ln in enumerate(lines):
                dd.text((170, 235 + (j - (len(lines) - 1) / 2) * 44), ln, font=F("Bold", 34), fill=(50, 40, 44), anchor="mm")
        k = 460 / im.height
        im = im.resize((max(1, int(im.width * k)), 460), Image.LANCZOS)
        sh = Image.new("RGBA", (im.width + 60, im.height + 60), (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle((30, 40, im.width + 30, im.height + 40), radius=20, fill=(0, 0, 0, 120))
        sh = sh.filter(ImageFilter.GaussianBlur(10))
        sh.alpha_composite(im, (30, 30))
        sh = sh.rotate(-3, expand=True, resample=Image.BICUBIC)
        if abs(p - 1) > 0.02:
            sh = sh.resize((max(1, int(sh.width * p)), max(1, int(sh.height * p))), Image.BILINEAR)
        f.paste(sh, (int(400 - sh.width / 2), int(345 - sh.height / 2 + math.sin(ta * 1.6) * 4)), sh)
        if ta >= R.get("price", 99):
            pp = ease_back((ta - R["price"]) / 0.35)
            font = F("Bold", 62)
            txt = str(sc.get("price", ""))
            w = (d.textlength(txt, font=font) + 90) * pp
            d.rounded_rectangle((900 - w / 2, 250 - 48, 900 + w / 2, 250 + 48), radius=48, fill=(255, 214, 10), outline=(30, 24, 30), width=4)
            if pp > 0.8:
                d.text((900, 250), txt, font=font, fill=(30, 24, 30), anchor="mm")
        if ta >= R.get("btn", 99):
            bp = ease_back((ta - R["btn"]) / 0.4)
            pulse = 1 + 0.03 * math.sin((ta - R["btn"]) * 6)
            font = F("Bold", 34)
            txt = self.platform_line
            w, h = (d.textlength(txt, font=font) + 80) * bp * pulse, 70 * bp * pulse
            d.rounded_rectangle((900 - w / 2, 380 - h / 2, 900 + w / 2, 380 + h / 2), radius=35, fill=(226, 60, 56), outline=(255, 255, 255), width=4)
            if bp > 0.8:
                d.text((900, 380), txt, font=font, fill=(255, 255, 255), anchor="mm")

    # ------------------------------------------------------------ frame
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
                self._bubble(f, sc["icon"], R.get("icon", 99), ta, 930, 200)
            if sc.get("chips"):
                self._chips(f, sc["chips"], R.get("chips", []), ta)
            if sc.get("badge"):
                self._badge(f, sc["badge"], 330, 150, ta, R.get("badge", 99))
        elif kind == "card":
            self._card(f, sc, ta)
        elif kind == "cta":
            self._cta(f, sc, ta)
        self._hud(f, si, ta, stats_on=kind != "cta")
        self._caption(f, sc, ta)
        ImageDraw.Draw(f).rectangle((0, 0, int(self.W * clamp(t / self.total)), 5), fill=(255, 214, 10))
        return f
