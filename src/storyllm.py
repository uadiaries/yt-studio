"""Gemini script writer for cartoon story videos (single stories and 3-part series), built around one of Uzma's books."""
import json

import cartoon as C
import doodles
from llm import SYSTEM, _s, _tags, ask

BGS = ["room", "bedroom", "kitchen", "street", "balcony", "park", "office", "kidsroom", "shop", "abstract"]
MOODS = ["day", "eve", "night", "dawn"]
SHOTS = ["wide", "mid", "close"]
EMOS = ["neutral", "happy", "sad", "worried", "surprised", "angry", "thinking"]
POSES = ["down", "wave", "phone", "point", "think", "stress", "shrug", "book", "hands_up", "heart"]
KINDS = ["man", "woman", "hijab", "kid", "girl", "elder"]
PROPS = ["phone", "book", "money", "none"]

SPEC = f"""
Output JSON (sirf JSON):
{{
 "series": "2-3 words ka naam jaise 'Zoya ki Salary'",
 "title": "YouTube title Hinglish, max 60 characters, curiosity hook (sawal ya adhoori baat), jhoot nahi",
 "tags": ["3-5 tags"],
 "mood": "{'|'.join(MOODS)}",
 "characters": {{"zoya": {{"kind": "{'|'.join(KINDS)}", "skin": "light|wheat|tan|brown|dark", "top": "colour", "bottom": "colour", "hair": "black|brown|dark|grey|auburn|blonde", "accent": "colour"}}}},
 "hud": [{{"l": "SALARY", "v": "₹25,000"}}],
 "parts": [{{"scenes": [SCENE, ...]}}]
}}
- characters: 1-3 kirdaar, ids chhote lowercase naam. Main kirdaar ka naam kahani mein use ho. Colours: red maroon pink orange yellow green olive teal blue navy purple lavender brown beige grey black white cream checks sky.
  "hijab" kind = hijab wali ladki/aurat (abaya), "woman" = baal khule/bun wali, "kid"/"girl" = bachche, "elder" = buzurg.
- hud: 0-3 chhote counters jo kahani ke saath badalte hain (jaise Salary, Bacha, Din). Sirf tab do jab kahani mein numbers ho, warna [].
SCENE:
{{"hi": "...", "en": "...", "kind": "char|card|cta", "bg": "{'|'.join(BGS)}", "mood": "optional", "shot": "{'|'.join(SHOTS)}",
  "who": "boltaa hua kirdaar id", "others": ["id"], "emo": "{'|'.join(EMOS)}", "emo2": "dusre kirdaar ka emo", "pose": "{'|'.join(POSES)}",
  "prop": "{'|'.join(PROPS)}", "badge": "max 3 words (optional)", "chips": ["max 3 words", "..."], "icon": "doodle name (optional, thought bubble)",
  "card": {{"title": "max 2 words", "lines": ["max 4 words", "..."]}}, "hud": [optional naye counters]}}
- "hi": narration DEVANAGARI mein, 8-14 shabd, 1-2 chhote vakya, bolne jaisi Hindi. English words bhi Devanagari mein (सैलरी, बजट). Numbers shabdon mein. Vakya ke end mein । ? !
- "en": wahi narration Roman Hinglish mein (captions). SAME order, ek Devanagari word = ek Roman word. Numbers shabdon mein (jaise "pachchis hazaar").
- Har scene mein BG/shot/emo badlo (wide, mid, close ka mix; hamesha ek hi shot nahi). Pose ko baat se milao (phone, think, stress, hands_up...).
- chips sirf checklist/rule moments ke liye (2-3 chips), badge sirf punch words ke liye ("Salary gayab?"), icon sirf sochne/yaad karne ke liye.
- kind "card": notebook page jisme title + 2-3 lines (rules/steps) typed hote hain; kirdaar nahi dikhta (kam use karo, max 1-2 baar).
- kind "cta": SIRF aakhri scene. Isme product ka halka zikr.
- Doodle names (sirf inhi mein se): {", ".join(doodles.NAMES)}.
"""


def _pick(v, allowed, default):
    v = str(v or "").strip().lower()
    return v if v in allowed else default


def _clean_chars(raw):
    out = {}
    for cid, c in (raw or {}).items():
        if not isinstance(c, dict):
            continue
        cid = "".join(ch for ch in str(cid).lower() if ch.isalnum())[:12] or f"c{len(out)}"
        out[cid] = dict(kind=_pick(c.get("kind"), KINDS, "man"), skin=_pick(c.get("skin"), C.SKIN, "wheat"),
                        top=_pick(c.get("top"), C.COLORS, "blue"), bottom=_pick(c.get("bottom"), C.COLORS, "navy"),
                        hair=_pick(c.get("hair"), C.HAIR, "black"), accent=_pick(c.get("accent"), C.COLORS, "teal"))
        if len(out) == 3:
            break
    if not out:
        out["didi"] = dict(kind="hijab", skin="light", top="black", bottom="navy", hair="black", accent="maroon")
    return out


def _hud(raw):
    out = []
    for h in (raw or [])[:3]:
        if isinstance(h, dict) and h.get("l"):
            out.append(dict(l=_s(h.get("l"), 12), v=_s(h.get("v", "-"), 12)))
    return out


def _clean_scene(raw, chars, default_mood, last, prod, cfg, product_key):
    ids = list(chars)
    hi = _s(raw.get("hi"), 220)
    en = _s(raw.get("en"), 220)
    if not hi or not en:
        return None
    if len(hi.split()) != len(en.split()):
        hi = en  # spoken Roman if the two don't align word for word (keeps captions in sync)
    kind = _pick(raw.get("kind"), ["char", "card", "cta"], "char")
    if last:
        kind = "cta"
    elif kind == "cta":
        kind = "char"
    who = raw.get("who") if raw.get("who") in chars else ids[0]
    others = [o for o in (raw.get("others") or []) if o in chars and o != who][:1]
    sc = dict(hi=hi, en=en, hi_tokens=hi.split(), en_tokens=en.split(), story=True, kind=kind,
              bg=_pick(raw.get("bg"), BGS, "room"), mood=_pick(raw.get("mood"), MOODS, default_mood),
              shot=_pick(raw.get("shot"), SHOTS, "wide"), who=who, others=others, emo=_pick(raw.get("emo"), EMOS, "neutral"),
              emo2=_pick(raw.get("emo2"), EMOS, "neutral"), pose=_pick(raw.get("pose"), POSES, "down"))
    prop = _pick(raw.get("prop"), PROPS, "none")
    sc["prop"] = None if prop == "none" else prop
    if raw.get("badge"):
        sc["badge"] = _s(raw["badge"], 22)
    if isinstance(raw.get("chips"), list):
        sc["chips"] = [_s(c, 22) for c in raw["chips"][:3] if c]
    if raw.get("icon") in doodles.NAMES:
        sc["icon"] = raw["icon"]
    if kind == "card":
        cd = raw.get("card") or {}
        lines = [_s(x, 26) for x in (cd.get("lines") or [])[:3] if x]
        if lines:
            sc["card"] = dict(title=_s(cd.get("title"), 16) or "Rules", lines=lines)
        else:
            sc["kind"] = "char"
    if raw.get("hud"):
        sc["hud"] = _hud(raw["hud"])
    if sc["kind"] == "cta":
        sc.update(bg="abstract", mood="night", price=prod["price"], product_title=prod["title"])
    return sc


def make_story(topic, cfg, product_key, mode="single"):
    """Returns a list of plans: 1 for a single story, 3 for a series (published on consecutive days)."""
    pr = cfg["products"][product_key]
    n_parts = 3 if mode == "series" else 1
    if mode == "series":
        shape = ("3 PARTS ki series likho (parts list mein 3 objects). Har part 12-16 scenes (50-75 second). Part 1 mein kahani shuru, "
                 "Part 2 mein problem badhti hai / koi mod, Part 3 mein solution aur sukoon. Har part ke shuru mein max 1 scene ka chhota 'pichhli baar' recap "
                 "(Part 1 ko chhodkar). Part 1 aur 2 ke aakhri (cta) scene ka narration cliffhanger ho: 'aage kya hua? kal part 2/3' jaisa, aur sath mein "
                 "book ka halka zikr. Part 3 ka cta: kahani ka sukoon + book ka soft pitch.")
    else:
        shape = ("EK akeli kahani likho (parts mein 1 object). 16-24 scenes (70-120 second, kahani jitni zarurat ho utni lambi, bharti nahi). Structure: hook (pehle 3 second mein problem/sawal), "
                 "problem badhti hai, mod, ek chhota practical insight (jo book ke topic se milta ho), sukoon, aur aakhri cta scene.")
    prompt = (
        f'Topic: {topic["topic"]}\nPillar: {topic["pillar"]}\n'
        f'Book (sirf in facts ka use karo, aur kuch invent nahi): "{pr["title"]}" ({pr["price"]}) - {pr["tagline"]}. Benefits: {", ".join(pr["benefits"])}\n\n'
        "Ek relatable, ANIMATED STORY wali short video script likho jo is topic aur is book se naturally judi ho. Ye kaalpanik (fictional) kahani hai "
        "kisi aam Indian ghar/ladki/maa ke baare mein; 'sachchi kahani' ya fake testimonial/income claim bilkul nahi. Kahani pe focus rakho, "
        "lecture nahi; book ka mention sirf aakhri scene mein, halka (sales-y nahi): 'aisa workbook/guide mere store pe hai, link " + cfg.get("_link_line", "description mein") + " hai'.\n"
        f"{shape}\n" + SPEC)
    obj = ask(prompt, temperature=0.95, max_tokens=32768)
    chars = _clean_chars(obj.get("characters"))
    mood = _pick(obj.get("mood"), MOODS, "day")
    series = _s(obj.get("series"), 24) or topic["topic"][:24]
    hud = _hud(obj.get("hud"))
    parts_raw = obj.get("parts") or []
    if isinstance(obj.get("scenes"), list) and not parts_raw:
        parts_raw = [dict(scenes=obj["scenes"])]
    plans = []
    for pi, p in enumerate(parts_raw[:n_parts]):
        raw_sc = p.get("scenes") or []
        scenes = []
        for i, r in enumerate(raw_sc[:26]):
            s = _clean_scene(r, chars, mood, False, pr, cfg, product_key)
            if s:
                scenes.append(s)
        if len(scenes) < 7:
            raise RuntimeError(f"story too short ({len(scenes)} scenes)")
        # last scene must be the cta
        last = scenes[-1]
        if last["kind"] != "cta":
            last = _clean_scene(dict(raw_sc[-1], kind="cta"), chars, mood, True, pr, cfg, product_key) or last
            scenes[-1] = last
        else:
            last.update(bg="abstract", mood="night", price=pr["price"], product_title=pr["title"])
        for s in scenes[:-1]:
            if s["kind"] == "cta":
                s["kind"] = "char"
        title = _s(obj.get("title"), 90) or _s(topic["topic"], 90)
        if n_parts > 1:
            title = f"{title} (Part {pi + 1})"[:100]
        plans.append(dict(title=title, tags=_tags(obj.get("tags")), series=series, part=(pi + 1) if n_parts > 1 else None,
                          total_parts=n_parts, mood=mood, characters=chars, hud=hud, scenes=scenes, intro=""))
    if not plans:
        raise RuntimeError("no story parts")
    return plans
