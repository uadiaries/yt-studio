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
 "cover_hook": "3-7 words ROMAN Hinglish, scroll rokne wala adhoora sawal/chauka dene wali baat (jaise 'Salary aate hi kahan jaati hai?'), jhoot ya fake claim nahi",
 "tags": ["3-5 tags"],
 "mood": "{'|'.join(MOODS)}",
 "characters": {{"zoya": {{"kind": "{'|'.join(KINDS)}", "skin": "light|wheat|tan|brown|dark", "top": "colour", "bottom": "colour", "hair": "black|brown|dark|grey|auburn|blonde", "accent": "colour"}}}},
 "hud": [{{"l": "SALARY", "v": "₹25,000"}}],
 "parts": [{{"scenes": [SCENE, ...]}}]
}}
- BAATCHEET FORMAT: kahani ek natural conversation hai 2-3 kirdaaron ke beech (jaise padosan, saheli, maa, bhai, bahu-saas). Ek kirdaar ki problem/uljhan hai, doosra (ya teesra) uska practical solution/samajh deta hai (jo book ke topic se judta ho), baaki reaction dete hain. Kirdaaron mein se ek hi akela na bole: 'who' har scene mein badalta rahe, aur baat-cheet ping-pong ki tarah chale. Naam ek baar line mein aa jaye ('Zoya, suno...'). Dusre kirdaar 'others' mein dikhte hain (emo2 se reaction).
- UZMA RULE: har kahani mein ek kirdaar HAMESHA id 'uzma' hoga: samajhdaar, kind-dil didi/saheli/padosan jo problem ka practical solution deti hai (uska look main khud fix karunga). Baaki kirdaaron ke naam har kahani mein naye aur ALAG-ALAG hon (jaise Zoya, Raza, Amma, Rehan, Sana, Dadi, Aarav), 'uzma' naam kisi aur ko mat dena. Problem asli zindagi ki ho (kiraya, salary, ghar ka kharcha, bachchon ki fees, rishte, office), aur kirdaar ki umar/kind kahani se mele (bachchi ho to kind 'girl', buzurg ho to 'elder').
- characters: 2-3 kirdaar (kam se kam 2, 'uzma' inmein se ek), ids chhote lowercase naam. Main kirdaar ka naam kahani mein use ho. Colours: red maroon pink orange yellow green olive teal blue navy purple lavender brown beige grey black white cream checks sky.
  "hijab" kind = hijab wali ladki/aurat (abaya), "woman" = baal khule/bun wali, "kid"/"girl" = bachche, "elder" = buzurg.
- hud: 0-3 chhote counters jo kahani ke saath badalte hain (jaise Salary, Bacha, Din). Sirf tab do jab kahani mein numbers ho, warna [].
SCENE:
{{"hi": "...", "en": "...", "kind": "char|card|cta", "bg": "{'|'.join(BGS)}", "mood": "optional", "shot": "{'|'.join(SHOTS)}",
  "who": "boltaa hua kirdaar id", "others": ["id", "id"], "emo": "{'|'.join(EMOS)}", "emo2": "dusre kirdaar ka emo", "pose": "{'|'.join(POSES)}",
  "prop": "{'|'.join(PROPS)}", "badge": "max 3 words (optional)", "chips": ["max 3 words", "..."], "icon": "doodle name (optional, thought bubble)",
  "card": {{"title": "max 2 words", "lines": ["max 4 words", "..."]}}, "hud": [optional naye counters]}}
- "hi": us kirdaar (who) ki APNI bolne wali line (dialogue, pehle-person, 'main/mujhe/tum'), narrator nahi. DEVANAGARI mein, 8-16 shabd, 1-2 chhote vakya, bolne jaisi Hindi. English words bhi Devanagari mein (सैलरी, बजट). Numbers shabdon mein. Vakya ke end mein । ? !
- "en": wahi line Roman Hinglish mein (captions). SAME order, ek Devanagari word = ek Roman word. Numbers shabdon mein (jaise "pachchis hazaar").
- Har scene mein BG/shot/emo badlo (wide, mid, close ka mix; hamesha ek hi shot nahi). Pose ko baat se milao (phone, think, stress, hands_up...).
- chips sirf checklist/rule moments ke liye (2-3 chips), badge sirf punch words ke liye ("Salary gayab?"), icon sirf sochne/yaad karne ke liye.
- kind "card": notebook page jisme title + 2-3 lines (rules/steps) typed hote hain; kirdaar nahi dikhta (kam use karo, max 1-2 baar).
- kind "cta": SIRF aakhri scene. Isme product ka halka zikr.
- Doodle names (sirf inhi mein se): {", ".join(doodles.NAMES)}.
"""


def _roman(txt, n):
    """On-screen text must be Roman letters; Devanagari is only ever spoken, never shown."""
    t = _s(txt, n)
    return "" if any("\u0900" <= ch <= "\u097f" for ch in t) else t


UZMA = dict(kind="hijab", skin="wheat", top="black", bottom="navy", hair="black", accent="maroon")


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
    if "uzma" not in out:
        raise RuntimeError("the story must have the character 'uzma' (the one who solves the problem)")
    out["uzma"] = dict(UZMA)                      # always the same look: she is the channel's face
    if len(out) < 2:
        raise RuntimeError("need at least 2 characters")
    return out


def _hud(raw):
    out = []
    for h in (raw or [])[:3]:
        if isinstance(h, dict) and h.get("l") and _roman(h.get("l"), 12):
            out.append(dict(l=_roman(h.get("l"), 12), v=_roman(h.get("v", "-"), 12) or "-"))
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
    others = [o for o in (raw.get("others") or []) if o in chars and o != who][:2]
    sc = dict(hi=hi, en=en, hi_tokens=hi.split(), en_tokens=en.split(), story=True, kind=kind,
              bg=_pick(raw.get("bg"), BGS, "room"), mood=_pick(raw.get("mood"), MOODS, default_mood),
              shot=_pick(raw.get("shot"), SHOTS, "wide"), who=who, others=others, emo=_pick(raw.get("emo"), EMOS, "neutral"),
              emo2=_pick(raw.get("emo2"), EMOS, "neutral"), pose=_pick(raw.get("pose"), POSES, "down"))
    prop = _pick(raw.get("prop"), PROPS, "none")
    sc["prop"] = None if prop == "none" else prop
    if raw.get("badge") and _roman(raw["badge"], 22):
        sc["badge"] = _roman(raw["badge"], 22)
    if isinstance(raw.get("chips"), list):
        sc["chips"] = [c for c in (_roman(c, 22) for c in raw["chips"][:3] if c) if c]
    if raw.get("icon") in doodles.NAMES:
        sc["icon"] = raw["icon"]
    if kind == "card":
        cd = raw.get("card") or {}
        lines = [x for x in (_roman(x, 26) for x in (cd.get("lines") or [])[:3] if x) if x]
        if lines:
            sc["card"] = dict(title=_roman(cd.get("title"), 16) or "Rules", lines=lines)
        else:
            sc["kind"] = "char"
    if raw.get("hud"):
        sc["hud"] = _hud(raw["hud"])
    if sc["kind"] == "cta":
        sc.update(bg="abstract", mood="night", price=prod["price"], product_title=prod["title"])
    return sc


def make_story(topic, cfg, product_key, mode="single", tries=3):
    last = None
    for i in range(tries):
        try:
            return _make_story(topic, cfg, product_key, mode)
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f"[story] attempt {i + 1}/{tries} failed: {exc!r}")
    raise RuntimeError(f"story script failed after {tries} tries: {last!r}")


def _make_story(topic, cfg, product_key, mode="single"):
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
        "Ek relatable, ANIMATED BAATCHEET wali short video script likho jo is topic aur is book se naturally judi ho. Ye kaalpanik (fictional) kahani hai "
        "kisi aam Indian ghar/ladki/maa/padosan ke baare mein, jisme 2-3 kirdaar aapas mein baat karte hain; 'sachchi kahani' ya fake testimonial/income claim bilkul nahi. Kahani pe focus rakho, "
        "lecture nahi; book ka mention sirf aakhri scene mein, solution dene wala kirdaar halka (sales-y nahi) bolega: 'aisa workbook/guide Uzma Azreen Studio ke store pe hai, link " + cfg.get("_link_line", "description mein") + " hai'.\n"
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
        plans.append(dict(title=title, cover_hook=_roman(obj.get("cover_hook"), 60) or title, tags=_tags(obj.get("tags")), series=series, part=(pi + 1) if n_parts > 1 else None,
                          total_parts=n_parts, mood=mood, characters=chars, hud=hud, scenes=scenes, intro=""))
    if not plans:
        raise RuntimeError("no story parts")
    return plans


# ------------------------------------------------------------------ long (6-8 min) conversation story
SCENE_DOC = "SCENE:" + SPEC.split("SCENE:", 1)[1]
_CHAR_DOC = SPEC.split("SCENE:", 1)[0].split("- BAATCHEET FORMAT")[1] if "- BAATCHEET FORMAT" in SPEC else ""


def make_story_long(topic, cfg, product_key, n_chapters=6, tries=3):
    last = None
    for i in range(tries):
        try:
            return _make_story_long(topic, cfg, product_key, n_chapters)
        except Exception as exc:  # noqa: BLE001
            last = exc
            print(f"[story] long attempt {i + 1}/{tries} failed: {exc!r}")
    raise RuntimeError(f"long story failed after {tries} tries: {last!r}")


def _make_story_long(topic, cfg, product_key, n_chapters=6):
    """One long video (16:9): a multi-chapter conversation between 2-3 characters. Returns a plan dict."""
    import time
    pr = cfg["products"][product_key]
    book = (f'Book (sirf in facts ka use karo, kuch invent nahi): "{pr["title"]}" ({pr["price"]}) - {pr["tagline"]}. '
            f'Benefits: {", ".join(pr["benefits"])}')
    outline = ask(
        f'Topic: {topic["topic"]}\nPillar: {topic["pillar"]}\n{book}\n\n'
        f"Ek LAMBI (6-8 minute) animated BAATCHEET-wali YouTube video ka plan banao: 2-3 kirdaar (jaise padosan, saheli, maa, bhai) aapas mein baat karte hain; "
        f"ek ki problem hai, baaki practical solution dete hain jo topic aur book se judta hai. Kaalpanik (fictional) kahani, koi fake testimonial/income claim nahi.\n"
        'JSON: {"title":"...","thumb_text":"...","thumb_top":"...","series":"2-3 words","mood":"day|eve|night|dawn","tags":["10-14 tags"],'
        '"characters":{...as below...},"hud":[...],"chapters":[{"title":"max 5 words Hinglish","idea":"1 vakya: is chapter mein kaunsi KAAM KI jaankari/step samjhayi jaati hai"}]}\n'
        "Rules: title Hinglish max 70 chars, CURIOSITY GAP (sawal ya adhoori baat, jaise 'Salary aate hi gayab kyun?'), jhoot nahi. "
        "thumb_text 2-4 words CAPS hook (adhoora sawal / chauka dene wali baat), title repeat mat karo; thumb_top 2-3 words CAPS setup line. "
        f"EXACTLY {n_chapters} chapters: problem dikhti hai -> kaaran -> solution 1 -> solution 2 -> galti/twist -> sukoon. "
        "characters mein id 'uzma' ZAROOR hoga: wahi samajhdaar, kind-dil didi/saheli/padosan jo problem ka practical solution deti hai (uska look main fix karunga, bas {\"kind\":\"hijab\"} likh do). Baaki kirdaaron ke naam har kahani mein naye aur alag-alag hon (Zoya, Raza, Amma, Rehan, Sana, Dadi...), bachchi ho to kind 'girl', buzurg ho to 'elder'. Problem asli zindagi ki ho (kiraya, salary, ghar ka kharcha, fees, rishte, office). "
        "characters aise: {\"zoya\": {\"kind\": \"" + "|".join(KINDS) + "\", \"skin\": \"light|wheat|tan|brown|dark\", \"top\": \"colour\", \"bottom\": \"colour\", "
        "\"hair\": \"black|brown|dark|grey|auburn|blonde\", \"accent\": \"colour\"}} (2-3 kirdaar, alag kind/colours, ids chhote lowercase). "
        "Colours: red maroon pink orange yellow green olive teal blue navy purple lavender brown beige grey black white cream checks sky. "
        "hud: 0-3 counters [{\"l\":\"SALARY\",\"v\":\"₹25,000\"}] sirf agar kahani mein numbers hon, warna [].", temperature=0.9, max_tokens=8192)
    chars = _clean_chars(outline.get("characters"))
    ids = list(chars)
    mood = _pick(outline.get("mood"), MOODS, "day")
    hud = _hud(outline.get("hud"))
    chs = [c for c in (outline.get("chapters") or []) if isinstance(c, dict) and _s(c.get("title"), 40)][:n_chapters]
    if len(chs) < 4:
        raise RuntimeError("outline too short")
    title = _s(outline.get("title"), 95) or _s(topic["topic"], 95)
    series = _s(outline.get("series"), 24) or topic["topic"][:24]
    scenes, marks = [], []
    prev = []
    for i in range(0, len(chs), 2):
        grp = chs[i:i + 2]
        last_grp = i + 2 >= len(chs)
        time.sleep(4)
        rule = ("Aakhri chapter ka AAKHRI scene kind 'cta' ho: solution dene wala kirdaar Uzma Azreen Studio ke is book ka halka (sales-y nahi) zikr kare, "
                f"'link {cfg.get('link_line', 'description mein')} hai', aur subscribe/comment ko bole. Ek halka disclaimer bhi bole: "
                f"{(cfg.get('disclaimers') or {}).get(topic['pillar']) or (cfg.get('disclaimers') or {}).get('default', 'Ye sirf educational jaankari hai.')}\n") if last_grp else \
            "Is group mein koi 'cta' scene NAHI.\n"
        obj = ask(
            f'Video: "{title}"\nTopic: {topic["topic"]}\n{book}\nKirdaar (ids): {json.dumps(chars, ensure_ascii=False)}\n'
            f'Saare chapters: {[c["title"] for c in chs]}\nAb sirf ye chapters likho: {[dict(title=c["title"], idea=c.get("idea", "")) for c in grp]}\n'
            f'Pichli baatcheet ki aakhri lines (repeat mat karo): {prev[-4:]}\n\n'
            f'Har chapter ke 8-10 scenes likho (har line 12-22 shabd, bolne mein 6-10 second). Ye baatcheet hai: har scene mein ek kirdaar (who) apni line bolta hai, '
            f'baat ping-pong ki tarah chalti hai, teeno kirdaar (agar 3 hain) kabhi kabhi bolte hain. Chapter ka pehla scene naturally shuru ho (greeting/"chapter" shabd nahi). '
            f'INFORMATION ZAROORI: ye video EDUCATIONAL hai. Uzma har problem ko ASAAN Hinglish mein, step-by-step samjhaye: kya hota hai, kyun hota hai, kaise theek karein, '
            f'exact steps/rules/formula (jaise 50-30-20, envelope method, 3 kadam), numbers ke saath chhota example. Har solution wale chapter mein kam se kam 4-5 scenes mein '
            f'asli kaam ki jaankari ho (sirf baatein/emotion nahi). Dusre kirdaar sawal puchhein ("matlab kya?", "example do na") taaki Uzma gehraai se samjhaye. '
            f'Bhasha bilkul saral, jaise ghar ki didi samjha rahi ho; mushkil shabd ho to turant asaan karke batao. Har scene mein bg/shot/emo/pose badlo; kind "card" '
            f'poore chapter mein max 2 (steps/rules ki notebook, 3-4 points), "chips" checklist moment mein. "icon" KABHI mat do.\n{rule}'
            'Output JSON: {"chapters":[{"title":"...","scenes":[SCENE,...]}]}\n' + SCENE_DOC,
            temperature=0.95, max_tokens=32768)
        for cj, c in zip(grp, obj.get("chapters") or []):
            raw_sc = c.get("scenes") or []
            cs = []
            for r in raw_sc[:14]:
                s = _clean_scene(r, chars, mood, False, pr, cfg, product_key)
                if s:
                    cs.append(s)
            if len(cs) < 5:
                raise RuntimeError(f"chapter '{cj['title']}' too short ({len(cs)})")
            marks.append(dict(title=_s(cj["title"], 40), scene=len(scenes)))
            scenes += cs
            prev = [x["en"] for x in cs[-4:]]
    for s in scenes:
        if s["kind"] == "cta":
            s["kind"] = "char"
    last = scenes[-1]
    last["kind"] = "cta"
    last.update(bg="abstract", mood="night", price=pr["price"], product_title=pr["title"])
    if len(scenes) < 30:
        raise RuntimeError(f"long story too short ({len(scenes)} scenes)")
    return dict(title=title, tags=_tags(outline.get("tags")), series=series, part=None, total_parts=1, mood=mood, characters=chars, hud=hud,
                scenes=scenes, chapters=marks, intro="", thumb_text=_roman(outline.get("thumb_text"), 40).upper() or "DEKHO YE",
                thumb_top=_roman(outline.get("thumb_top"), 28).upper(), cover_hook=_roman(outline.get("thumb_text"), 40) or title)
