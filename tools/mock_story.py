"""Offline test for the story style: mock script, silent narration, stills or a clip."""
import os, sys, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, "src"))
import timeline  # noqa: E402


def sc(hi, **kw):
    toks = hi.split()
    d = dict(hi=hi, en=hi, hi_tokens=toks, en_tokens=toks, story=True)
    d.update(kw)
    return d


def make_plan():
    chars = dict(zoya=dict(kind="hijab", skin="light", top="black", accent="maroon"),
                 amma=dict(kind="woman", skin="wheat", top="teal", bottom="navy", hair="brown"),
                 raza=dict(kind="man", skin="tan", top="checks", bottom="navy", hair="black"))
    scenes = [
        sc("Zoya ki pehli salary aayi, aur teen din mein khatam.", bg="room", mood="day", shot="wide", who="zoya", emo="surprised", pose="phone",
           badge="Salary gayab?", hud=[dict(l="Salary", v="₹25,000"), dict(l="Bacha", v="₹0"), dict(l="Din", v="3")]),
        sc("Usne socha, ye paisa gaya kahan?", bg="room", mood="day", shot="close", who="zoya", emo="worried", pose="think", icon="coin"),
        sc("Amma boli, beta pehle savings alag karo.", bg="kitchen", mood="eve", shot="mid", who="amma", others=["zoya"], emo="happy", pose="point",
           emo2="worried", chips=["Pehle savings", "Phir kharch", "Auto transfer"]),
        sc("Ye teen rules zoya ne copy mein likhe.", kind="card", bg="abstract", mood="eve", who="zoya", emo="happy",
           card=dict(title="Rules", lines=["Pehle save", "Limit set", "Auto transfer"])),
        sc("Aur ek mahine baad pachas percent zyada bacha.", bg="balcony", mood="dawn", shot="wide", who="zoya", emo="happy", pose="hands_up",
           hud=[dict(l="Salary", v="₹25,000"), dict(l="Bacha", v="₹7,500"), dict(l="Din", v="30")]),
        sc("Poora step by step plan mere workbook mein hai.", kind="cta", bg="abstract", mood="night", who="zoya", price="₹99",
           product_title="Your First Salary Plan"),
    ]
    plan = dict(format="story", characters=chars, series="Zoya ki Salary", part=1, mood="day", scenes=scenes, link_line="Link description mein")
    return plan


def fake_audio(plan, d):
    durs, evs = [], []
    for i, s in enumerate(plan["scenes"]):
        p = os.path.join(d, f"s{i}.mp3")
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", "4", "-b:a", "64k", p], check=True)
        s["audio"] = p
        durs.append(4.0)
        evs.append([])
    return durs, evs


if __name__ == "__main__":
    import story, sfx
    out = sys.argv[1]
    os.makedirs(out, exist_ok=True)
    plan = make_plan()
    durs, evs = fake_audio(plan, out)
    voice, events = timeline.build(plan, durs, evs)
    r = story.StoryRenderer(plan, dict(handle="@uzmaazreen.studio"))
    from PIL import Image
    ts = []
    for s in plan["scenes"]:
        ts.append(s["t0"] + 2.6)
    g = Image.new("RGB", (len(ts) * 360, 640))
    for i, t in enumerate(ts):
        g.paste(r.frame(t).resize((360, 640)), (i * 360, 0))
    g.save(os.path.join(out, "grid.png"))
    print("ok", plan["total"])
