"""Orchestrator: pick topic -> script (Gemini) -> voice (edge-tts) -> render -> thumbnail -> upload (or dry-run)."""
import argparse
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)

import common  # noqa: E402
import render  # noqa: E402
import sfx  # noqa: E402
import timeline  # noqa: E402

CFG = json.load(open(os.path.join(ROOT, "config.json"), encoding="utf-8"))
STATE_PATH = os.path.join(ROOT, "state.json")


def load_state():
    try:
        return json.load(open(STATE_PATH, encoding="utf-8"))
    except Exception:  # noqa: BLE001
        return dict(palette_i=0, used=dict(long=[], short=[]), log=[])


def save_state(st):
    json.dump(st, open(STATE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def pick_topic(st, fmt):
    topics = json.load(open(os.path.join(ROOT, "topics.json"), encoding="utf-8"))
    used = st["used"].setdefault(fmt, [])
    left = [t for t in topics if t["topic"] not in used]
    if not left:
        used.clear()
        left = topics
    # rotate pillars: choose the pillar least recently used across both formats
    recent = [e.get("pillar") for e in st.get("log", [])][-4:]
    left.sort(key=lambda t: (recent[::-1].index(t["pillar"]) if t["pillar"] in recent else 99), reverse=True)
    return left[0]


def product_for(pillar, st):
    """A pillar maps to one product key, or a list of keys that take turns."""
    p = CFG["pillar_product"][pillar]
    if isinstance(p, list):
        return p[len(st.get("log", [])) % len(p)]
    return p


def story_mode(st):
    """Every third new story is a 3-part series, the rest are single stories."""
    return "series" if st.get("story_n", 0) % 3 == 2 else "single"


PITCH = {"kid": 1.32, "girl": 1.22, "elder": 0.9}


def voice_map(plan):
    """Each character gets its own voice (male/female, different within a gender); kids are pitched up, elders down.
    Returns {cid: (gemini_voice, edge_voice, style, pitch)}. Uzma always gets the first female voice."""
    V, ST = CFG["story_voices"], CFG["story_styles"]
    out, used = {}, {"male": 0, "female": 0}
    ids = sorted(plan["characters"], key=lambda c: c != "uzma")
    for cid in ids:
        kind = plan["characters"][cid].get("kind", "man")
        g = "male" if kind in ("man", "elder", "kid") else "female"
        gem = V[g][used[g] % len(V[g])]
        used[g] += 1
        style = ST["kid"] if kind in ("kid", "girl") else ST["elder"] if kind == "elder" else ST[g]
        out[cid] = (gem, V["edge_" + g], style, PITCH.get(kind, 1.0))
    return out


def fetch_cover(url, path):
    try:
        import requests
        r = requests.get(url, timeout=60)
        r.raise_for_status()
        open(path, "wb").write(r.content)
        return path
    except Exception as e:  # noqa: BLE001
        print("  cover download failed:", e)
        return None


def pick_story(st):
    """Next part of a running series, or a brand-new story. Returns (plan, topic, product_key, fresh_parts)."""
    q = st.get("series_queue") or []
    if q:
        plan = q.pop(0)
        print(f"[story] continuing series '{plan['series']}' part {plan['part']}")
        return plan, plan["topic"], plan["product_key"], None
    import storyllm
    topic = pick_topic(st, "short")
    product_key = product_for(topic["pillar"], st)
    mode = story_mode(st)
    print(f"[story:{mode}] topic: {topic['topic']} ({topic['pillar']}) book={product_key}")
    plans = storyllm.make_story(topic, dict(CFG, _link_line=CFG.get("link_line", "description mein")), product_key, mode)
    for p in plans:
        p.update(topic=topic, product_key=product_key)
    return plans[0], topic, product_key, plans[1:]


def fmt_ts(sec):
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


def build_description(plan, fmt, product):
    parts = []
    if plan.get("intro"):
        parts.append(plan["intro"])
    parts.append(f"📘 {product['title']} ({product['price']}): {product['tagline']}\n👉 {product['link']}")
    parts.append(f"🛍️ Mera poora store: {CFG['store_url']}")
    if fmt == "long" and plan.get("chapters"):
        ch = [f"{fmt_ts(plan['scenes'][c['scene']]['t0'])} {c['title']}" for c in plan["chapters"] if c["scene"] < len(plan["scenes"])]
        if len(ch) >= 3:
            parts.append("⏱️ Chapters:\n" + "\n".join(ch))
    if plan.get("format") == "story":
        parts.append(plan.get("intro", ""))
    parts.append(f"Subscribe karo 💛 {CFG.get('channel_blurb', 'Mind, Money aur Self-care')} ki simple Hinglish tips ke liye.")
    parts.append("Disclaimer: Ye video sirf educational jaankari ke liye hai, financial ya medical salah nahi. "
                 "Is video mein AI-assisted voice aur visuals ka use hua hai.")
    tags = plan.get("tags") or []
    hs = " ".join("#" + t.replace(" ", "") for t in (tags[:3] or ["selfcare"]))
    if fmt == "short":
        hs = "#Shorts " + hs
    parts.append(hs)
    return "\n\n".join(parts)


def run(fmt, mock=False, outdir=None):
    st = load_state()
    outdir = outdir or os.path.join(ROOT, "out")
    os.makedirs(outdir, exist_ok=True)
    audio_dir = os.path.join(outdir, "audio")
    os.makedirs(audio_dir, exist_ok=True)
    palette = common.PALETTE_ORDER[st.get("palette_i", 0) % len(common.PALETTE_ORDER)]

    rest = None
    if mock:
        sys.path.insert(0, os.path.join(ROOT, "tools"))
        import mock_story
        plan = mock_story.make_plan()
        durs, evs = mock_story.fake_audio(plan, audio_dir)
        voice, events = timeline.build(plan, durs, evs)
        plan.update(title="Mock story", tags=["story"], intro="")
        if fmt == "long":
            plan.update(wide=True, thumb_text="PEHLI SALARY KAHAN GAYI?", thumb_top="TEEN DIN MEIN", chapters=[dict(title="Problem", scene=0), dict(title="Solution", scene=3)])
        topic = dict(pillar="money", topic="mock")
        product_key = product_for("money", st)
    else:
        import llm
        import tts
        if fmt == "short":
            plan, topic, product_key, rest = pick_story(st)
            plan.update(format="story", palette=palette, pillar=topic["pillar"], link_line="Link " + CFG.get("link_line", "description mein"))
            plan["intro"] = "Ye ek kaalpanik (fictional) kahani hai." + (f" Part {plan['part']}/{plan['total_parts']}." if plan.get("part") else "")
            cover = fetch_cover(CFG["products"][product_key].get("image", ""), os.path.join(outdir, "cover.png")) if CFG["products"][product_key].get("image") else None
            plan["cover"] = cover
        else:
            import storyllm
            topic = pick_topic(st, fmt)
            print(f"[{fmt}] topic: {topic['topic']} ({topic['pillar']}) palette={palette}")
            product_key = product_for(topic["pillar"], st)
            plan = storyllm.make_story_long(topic, dict(CFG), product_key, CFG.get("long_chapters", 6))
            plan.update(format="story", wide=True, palette=palette, pillar=topic["pillar"], link_line="Link " + CFG.get("link_line", "description mein"))
            plan["intro"] = "Ye ek kaalpanik (fictional) kahani hai, baatcheet ke zariye ek practical idea samjhane ke liye."
            img = CFG["products"][product_key].get("image", "")
            plan["cover"] = fetch_cover(img, os.path.join(outdir, "cover.png")) if img else None
        print(f"  script ready: {len(plan['scenes'])} scenes, title: {plan['title']}")
        vm = voice_map(plan)
        tts.GEMINI_SPEED = float(CFG.get("gemini_speed", 1.0))

        def narrate(engine):
            durs, evs = [], []
            for i, sc in enumerate(plan["scenes"]):
                p = os.path.join(audio_dir, f"s{i:03d}.mp3")
                gem, edge, style, pitch = vm.get(sc.get("who"), (CFG["gemini_voice"], CFG["voice"], CFG["voice_style"], 1.0))
                if engine == "gemini":
                    evs.append(tts.synth_gemini(sc["hi"], gem, CFG["gemini_tts_models"], style, p))
                    time.sleep(6)
                else:
                    evs.append(tts.synth(sc["hi"], edge, CFG.get("voice_rate", "+0%"), p))
                    time.sleep(0.3)
                tts.shift(p, pitch)
                sc["audio"] = p
                durs.append(tts.duration(p))
            return durs, evs
        try:
            durs, evs = narrate(CFG.get("tts_engine", "edge")) if CFG.get("tts_engine") == "gemini" else narrate("edge")
        except Exception as e:  # noqa: BLE001
            print("Gemini voice failed, using edge-tts voices for the WHOLE video (same voices throughout):", e)
            durs, evs = narrate("edge")
        voice, events = timeline.build(plan, durs, evs)
    product = CFG["products"][product_key]
    print(f"  total length: {plan['total']:.0f}s")

    wav = os.path.join(outdir, "mix.wav")
    sfx.mix_audio(voice, events, plan["total"], wav)
    video = os.path.join(outdir, f"{fmt}.mp4")
    if plan.get("format") == "story":
        import story
        if plan.get("wide"):
            import storywide
            story.render_video(plan, CFG, wav, video, renderer=storywide.WideRenderer)
        else:
            story.render_video(plan, CFG, wav, video)
    else:
        render.render_video(plan, CFG, wav, video)

    thumb = None
    if fmt == "long":
        import thumb as th
        thumb = th.make_story(plan, plan.get("thumb_text") or "DEKHO YE", palette, topic["pillar"], os.path.join(outdir, "thumb.png"),
                              top=plan.get("thumb_top", ""), seed=len(st.get("log", [])))

    title = plan["title"]
    if fmt == "short" and "#shorts" not in title.lower() and len(title) < 90:
        title += " #Shorts"
    desc = build_description(plan, fmt, product)
    comment = (f"📘 {product['title']} ({product['price']}) yahan se lo: {product['link']}\n"
               "Aapka sabse bada sawal kya hai? Comment mein likho, main zaroor jawab dungi 💛") if CFG.get("post_first_comment") else None
    meta = dict(title=title, description=desc, tags=plan.get("tags", []), format=fmt, topic=topic, palette=palette,
                seconds=round(plan["total"]), comment=comment)
    json.dump(meta, open(os.path.join(outdir, "meta.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    json.dump(plan, open(os.path.join(outdir, "plan.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=str)

    uploaded = None
    enable = os.environ.get("ENABLE_UPLOAD", "false").lower() == "true"
    if mock:
        print("mock: no upload")
    elif not enable:
        print("DRY RUN: upload skipped (ENABLE_UPLOAD != true)")
    elif fmt == "long" and plan["total"] < CFG.get("long_min_seconds", 380) - 20:
        print(f"Video too short for a long ({plan['total']:.0f}s), upload skipped")
    else:
        import upload
        uploaded = upload.upload(video, title, desc, plan.get("tags", []), CFG, thumb, comment)
    if not mock:
        st["palette_i"] = st.get("palette_i", 0) + 1
        if fmt == "short":
            if rest:  # a fresh series: keep parts 2 and 3 for the next days
                st["series_queue"] = [json.loads(json.dumps(p, default=str)) for p in rest]
            if plan.get("part") in (None, 1):
                st["story_n"] = st.get("story_n", 0) + 1
        if enable or True:
            st["used"].setdefault(fmt, []).append(topic["topic"])
        st.setdefault("log", []).append(dict(date=time.strftime("%Y-%m-%d %H:%M"), format=fmt, topic=topic["topic"],
                                             pillar=topic["pillar"], title=title, video_id=uploaded))
        st["log"] = st["log"][-60:]
        save_state(st)
    return meta


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--format", choices=["short", "long"], required=True)
    ap.add_argument("--mock", action="store_true")
    ap.add_argument("--out")
    a = ap.parse_args()
    run(a.format, a.mock, a.out)
