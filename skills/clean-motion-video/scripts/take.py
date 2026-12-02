"""Style "take" for footage mode: the user's personal talking-head style (references/footage.md, "Style take").

Fused from the user's own hits (one honest take straight to camera, stance in the first line, question at the end)
and a measured reference creator (wide/tight framing that alternates on every cut, ~13% push-ins of ~0.32 s on the
word that matters, small word-by-word captions, proof with a hand-drawn red circle, list boards, big facts behind
the head). Used by footage.py; nothing here runs on its own.

Beat layouts (plan.json scene "layout"):
  face   the speaker full frame. "frame": wide | tight alternates beat to beat (the first beat is tight: the hook);
         "push": {"word", "t"} a quick push-in on the word that matters (scene-local t), or null.
  fact   full frame + one big fact ("big": "GH₵12,000") BEHIND the head (needs cut_<beat>.webm from `cutout`).
  proof  the real thing (assets/images/<beat>.jpg) on a card over the dimmed speaker, a red circle drawn on
         ("circle": [x, y, w, h] in % of the card; "circle_t": when it draws).
  list   a grid board; "items": ["SCHOOL FEES", "HOSTEL", ...] stack in one by one ("item_t": their times).
  react  a hard punch-in on the speaker's own face with one big word ("word": "CHAI!"). Replaces meme cutaways.
The whole head always stays in frame: every zoom is capped by the whole-edit head envelope (plan "face").
"""
import re

W, H = 1080, 1920
TIGHT, PUSH, REACT = 1.22, 1.13, 1.30
STANCE = {"never", "not", "wrong", "scam", "scams", "ridiculous", "crazy", "important", "free", "now", "but", "actually",
          "everybody", "nobody", "why", "worst", "best", "only", "first", "serious", "seriously", "problem",
          "money", "fake", "real", "truth", "stop", "must", "biggest", "cheap", "expensive", "dangerous", "illegal"}
REACTIONS = {"chai", "chale", "ei", "eii", "eiii", "ah", "aah", "wow", "jesus", "herh", "hmm", "kai", "jehovah", "wahala",
             "ohh", "oh", "yoo", "yo", "god", "seriously"}
PROOF = re.compile(r"\b(look at|this receipt|receipt|screenshot|here is|here's|see this|on the website|the site|"
                   r"this message|the post|the notice|the letter|the email|the price list)\b", re.I)
NUMBER = re.compile(r"(?:GH\s?₵|₵|\$|GHS\s?)?\d[\d,.]*\s?(?:%|percent|cedis|k|million|billion)?", re.I)


def head_limit(face, margin=60):
    """The largest zoom (about the head's centre) that keeps the top of the head in frame."""
    top, hw = face.get("top", 420), face.get("head_w", 420)
    oy = top + hw * 0.55
    lim = (oy - margin) / max(1, oy - top)
    lim = min(lim, (W - 20) / max(200, hw * 1.05))          # and the head never wider than the frame
    return max(1.0, round(lim, 3))


def origin(face):
    return face.get("cx", 540), round(face.get("top", 420) + face.get("head_w", 420) * 0.55)


def _score(w):
    t = w["text"].strip(".,!?;:\"'").lower()
    if NUMBER.fullmatch(w["text"].strip(".,!?;:")) and re.search(r"\d", t):
        return 5
    if t in STANCE:
        return 3
    if w["text"][:1].isupper() and len(t) > 3:
        return 2
    return 1 if len(t) > 6 else 0


def pick_push(words, dur):
    """The word in a beat that gets the quick push-in (None if nothing stands out or the beat is short)."""
    if dur < 1.5:
        return None
    best = None
    for k, w in enumerate(words):
        if w["t"] < 0.25 or w["t"] > dur - 0.45:
            continue
        sc = _score(w)
        if sc == 2 and (k == 0 or re.search(r"[.!?]$", words[k - 1]["text"])):
            sc = 0                              # a capital that only starts a sentence is not a name
        need = 1 if dur >= 3.2 else 2          # long beats always get a push (on the longest word if nothing stands out)
        if sc >= need and (best is None or sc > best[0]):
            best = (sc, w)
    return {"word": best[1]["text"].strip(".,!?;:"), "t": round(best[1]["t"], 3)} if best else None


def big_fact(text):
    m = [x for x in NUMBER.finditer(text) if re.search(r"\d{2,}|\d+%", x.group(0))]
    if not m:
        return None
    s = m[0].group(0).strip().rstrip(".,")
    if re.search(r"cedis", s, re.I) or (re.search(r"\bcedis?\b", text[m[0].end():m[0].end() + 8], re.I)):
        s = "GH₵" + re.sub(r"\s*cedis", "", s, flags=re.I)
    return s.replace("percent", "%").replace(" %", "%")


def plan_beats(scenes, tscenes, plan, face):
    """Assign take layouts, framing and push-ins. Spacing: at most one fact/react per ~12 s, proof when named."""
    last_special, t0 = -99.0, 0.0
    n_face = 0
    for n, (s, e) in enumerate(zip(scenes, tscenes)):
        st, du, text = e["start"], e["duration"], s["vo"]
        ws = e.get("words", [])
        low = [w["text"].strip(".,!?;:\"'").lower() for w in ws]
        lay = "face"
        if n > 0 and st - last_special >= 12:
            react = next((w for w, l in zip(ws, low) if l in REACTIONS), None)
            if react and len(ws) <= 5:
                lay = "react"; s["word"] = react["text"].strip(".,;:").upper() + ("!" if not react["text"].endswith("?") else "")
            elif PROOF.search(text):
                lay = "proof"; s["image"] = f"assets/images/{s['id']}.jpg"; s["circle"] = [20, 35, 60, 18]
                s["circle_t"] = round(min(du - 0.4, 0.6), 2)
            elif big_fact(text) and du >= 1.4:
                lay = "fact"; s["big"] = big_fact(text)
        if lay != "face":
            last_special = st
        s["layout"] = lay
        if lay == "face":                       # wide and tight take turns; the first face beat (the hook) is tight
            s["frame"] = "tight" if n_face % 2 == 0 else "wide"
            n_face += 1
            s["push"] = pick_push(ws, du)
        elif lay == "fact":
            s["frame"], s["push"] = "wide", None
        s.pop("variant", None)
    if scenes:
        scenes[-1]["end"] = True
    plan.setdefault("captions", True)          # per-video switch: true | false
    plan.setdefault("question", None)          # the ending question pill on the last beat, e.g. "What would you pay?"
    return scenes


def plan_face_beats(scenes, tscenes, plan, face):
    """Style B: keep A's split beats as they are; give the face beats take's framing (wide/tight taking turns,
    the hook tight) and push-ins, and turn a short reaction line ("chai", "ei"...) into a react beat (~1 per 12 s).
    No captions (plan "captions": {"off": true}); no fact/proof/list beats (A's panels show those things)."""
    last_react, n_face = -99.0, 0
    for n, (s, e) in enumerate(zip(scenes, tscenes)):
        if s.get("layout") != "face":
            continue
        ws = e.get("words", [])
        react = next((w for w in ws if w["text"].strip(".,!?;:\"'").lower() in REACTIONS), None)
        if react and len(ws) <= 5 and n > 0 and e["start"] - last_react >= 12:
            s["layout"] = "react"
            s["word"] = react["text"].strip(".,;:").upper() + ("" if react["text"].endswith(("?", "!")) else "!")
            last_react = e["start"]
            continue
        s["frame"] = "tight" if n_face % 2 == 0 else "wide"
        n_face += 1
        s["push"] = pick_push(ws, e["duration"])
    plan.setdefault("captions", {"off": True})
    return scenes


# ---------------------------------------------------------------- compositions
def _video(bid, st, du, src="assets/footage/edit.mp4", vid=None, extra=""):
    return (f'<video id="{vid or bid + "-v"}" class="clip" src="{src}" data-start="0" data-duration="{du}" data-media-start="{st}" '
            f'muted playsinline data-track-index="0" style="position:absolute;left:0;top:0;width:{W}px;height:{H}px;object-fit:cover{extra}"></video>')


def _shell(bid, du, style, body, js):
    return f'''<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; background: #000; }}
{style}
  </style>
  <div id="root" data-composition-id="{bid}" data-width="{W}" data-height="{H}">
{body}
  </div>
  <script>
    (function () {{
      const root = document.querySelector('[data-composition-id="{bid}"]');
      const $ = (s) => root.querySelector(s);
      const tl = gsap.timeline({{ paused: true }});
{js}
      tl.fromTo(root, {{ opacity: 1 }}, {{ opacity: 1, duration: {du} }}, 0);
      window.__timelines["{bid}"] = tl;
    }})();
  </script>
</template>
'''


def _zoom_js(bid, base, push, lim, du, question=None):
    js = [f'      tl.set($("#{bid}-zoom"), {{ scale: {base} }}, 0);']
    if push:
        to = round(min(lim, base * PUSH), 3)
        if to > base + 0.02:
            js.append(f'      tl.to($("#{bid}-zoom"), {{ scale: {to}, duration: 0.32, ease: "power3.out" }}, {max(0, push["t"] - 0.08):.3f});'
                      f'   // push-in on "{push["word"]}"')
    if question:
        js.append(f'      tl.fromTo($("#{bid}-q"), {{ opacity: 0, y: 30, scale: 0.9 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.35, ease: "back.out(2)" }}, {max(0, du - 2.2):.2f});')
    return "\n".join(js)


def face_html(bid, st, du, s, face, question=None):
    lim = head_limit(face)
    base = round(min(TIGHT, lim), 3) if s.get("frame") == "tight" else 1.0
    ox, oy = origin(face)
    style = f"    #{bid}-zoom {{ position: absolute; inset: 0; transform-origin: {ox}px {oy}px; }}"
    body = f'    <div id="{bid}-zoom">{_video(bid, st, du)}</div>'
    if question:
        body += f'\n    <div id="{bid}-q" class="tk-question">{question}</div>'
    return _shell(bid, du, style, body, _zoom_js(bid, base, s.get("push"), lim, du, question))


def fact_html(bid, st, du, s, face, cut_src=None):
    ox, oy = origin(face)
    big = s.get("big") or "FACT"
    size = int(max(90, min(250, 960 / max(3, len(big)) / 0.74)))      # Montserrat 900 caps run ~0.74 em a letter
    top = face.get("top", 420)
    # behind the head: the text's lower part sits behind the top of the head (the cutout is drawn over it)
    y = round(max(110, top - size * 0.7 if cut_src else top - size - 40))   # only its lower third tucks behind the head
    style = (f"    #{bid}-zoom {{ position: absolute; inset: 0; transform-origin: {ox}px {oy}px; }}\n"
             f"    #{bid}-big {{ top: {y}px; font-size: {size}px; }}")
    cut = f'\n      {_video(bid, 0, du, cut_src, bid + "-cut")}' if cut_src else ""      # the beat's cutout slice starts at 0
    body = (f'    <div id="{bid}-zoom">\n      {_video(bid, st, du)}\n      <div id="{bid}-big" class="tk-big">{big}</div>{cut}\n    </div>')
    js = (f'      tl.set($("#{bid}-zoom"), {{ scale: 1 }}, 0);\n'
          f'      tl.fromTo($("#{bid}-big"), {{ opacity: 0, scale: 1.25, y: 40 }}, {{ opacity: 1, scale: 1, y: 0, duration: 0.35, ease: "expo.out" }}, 0.05);\n'
          f'      tl.to($("#{bid}-zoom"), {{ scale: 1.06, duration: {max(0.5, du - 0.1):.2f}, ease: "none" }}, 0.05);')
    return _shell(bid, du, style, body, js)


def proof_html(bid, st, du, s, face, words=()):
    x, y, w, h = s.get("circle") or [20, 35, 60, 18]
    ct = s.get("circle_t", 0.6)
    img = s.get("image") or f"assets/images/{bid}.jpg"
    # a hand-drawn loop: starts top-middle, overshoots on the way round (like a marker stroke)
    # drawn in real pixels so the loop keeps its round ends and an even stroke
    cw, ch = 820 - 36, 1080 - 36                 # the card's image area (tk-card minus padding)
    bw, bh = cw * w / 100, ch * h / 100
    pts = [(52, 4), (30, 0), (4, 12), (4, 50), (4, 88), (40, 98), (70, 94), (96, 90), (99, 52), (90, 26), (82, 6), (62, 2), (40, 8)]
    P = [f"{px * bw / 100:.1f} {py * bh / 100:.1f}" for px, py in pts]
    path = f"M {P[0]} C {P[1]}, {P[2]}, {P[3]} C {P[4]}, {P[5]}, {P[6]} C {P[7]}, {P[8]}, {P[9]} C {P[10]}, {P[11]}, {P[12]}"
    style = f"    #{bid}-ring {{ left: {18 + cw * x / 100:.0f}px; top: {18 + ch * y / 100:.0f}px; width: {bw:.0f}px; height: {bh:.0f}px; }}"
    body = (f'    {_video(bid, st, du)}\n'
            f'    <div class="tk-dim"></div>\n'
            f'    <div id="{bid}-card" class="tk-card">\n'
            f'      <img src="{img}" alt="" />\n'
            f'      <svg id="{bid}-ring" class="tk-ring" viewBox="0 0 {bw:.0f} {bh:.0f}"><path d="{path}" pathLength="1" /></svg>\n'
            f'    </div>')
    js = (f'      // spoken words (scene-local s): {", ".join(w["text"] + "@" + str(w["t"]) for w in words)}\n'
          f'      tl.fromTo($("#{bid}-card"), {{ opacity: 0, y: 120, rotation: 4 }}, {{ opacity: 1, y: 0, rotation: -3, duration: 0.4, ease: "expo.out" }}, 0);\n'
          f'      tl.fromTo($("#{bid}-ring path"), {{ strokeDashoffset: 1 }}, {{ strokeDashoffset: 0, duration: 0.45, ease: "power2.inOut" }}, {ct});')
    return _shell(bid, du, style, body, js)


def list_html(bid, st, du, s, words=()):
    items = s.get("items") or ["ITEM ONE", "ITEM TWO", "ITEM THREE"]
    ts = s.get("item_t") or [round(0.15 + k * max(0.35, (du - 0.6) / max(1, len(items))), 2) for k in range(len(items))]
    pills = "\n".join(f'      <div id="{bid}-i{k}" class="tk-btn">{re.sub(r"[<>&]", "", it)}</div>' for k, it in enumerate(items))
    body = f'    <div class="tk-grid"></div>\n    <div class="tk-list">\n{pills}\n    </div>'
    js = [f'      // spoken words (scene-local s): {", ".join(w["text"] + "@" + str(w["t"]) for w in words)}']
    for k, t in enumerate(ts[:len(items)]):
        js.append(f'      tl.fromTo($("#{bid}-i{k}"), {{ opacity: 0, y: 40, scale: 0.85 }}, {{ opacity: 1, y: 0, scale: 1, duration: 0.28, ease: "back.out(2.2)" }}, {t});')
    return _shell(bid, du, "", body, "\n".join(js))


def react_html(bid, st, du, s, face):
    lim = head_limit(face)
    ox, oy = origin(face)
    to = round(min(REACT, lim), 3)
    word = re.sub(r"[<>&]", "", s.get("word") or "WHAT?!")
    style = f"    #{bid}-zoom {{ position: absolute; inset: 0; transform-origin: {ox}px {oy}px; }}"
    body = f'    <div id="{bid}-zoom">{_video(bid, st, du)}</div>\n    <div id="{bid}-word" class="tk-react">{word}</div>'
    js = (f'      tl.fromTo($("#{bid}-zoom"), {{ scale: 1 }}, {{ scale: {to}, duration: 0.12, ease: "power4.out" }}, 0);\n'
          f'      tl.fromTo($("#{bid}-zoom"), {{ x: -10 }}, {{ x: 0, duration: 0.3, ease: "elastic.out(1, 0.3)" }}, 0.12);\n'
          f'      tl.fromTo($("#{bid}-word"), {{ opacity: 0, scale: 1.6 }}, {{ opacity: 1, scale: 1, duration: 0.22, ease: "expo.out" }}, 0.06);')
    return _shell(bid, du, style, body, js)


def beat_html(s, e, face, cut_src=None, question=None):
    lay, bid, st, du = s.get("layout", "face"), s["id"], e["start"], e["duration"]
    if lay == "fact":
        return fact_html(bid, st, du, s, face, cut_src)
    if lay == "proof":
        return proof_html(bid, st, du, s, face, e.get("words", []))
    if lay == "list":
        return list_html(bid, st, du, s, e.get("words", []))
    if lay == "react":
        return react_html(bid, st, du, s, face)
    return face_html(bid, st, du, s, face, question)


# ---------------------------------------------------------------- captions
def caption_top(face, plan):
    if plan.get("caption_top"):
        return int(plan["caption_top"])
    chin = face.get("top", 420) + face.get("head_w", 420) * 1.2
    return int(max(1420, min(1500, chin + 40)))     # under the chin, inside every app bottom safe zone


def overlay_html(timing, plan, face):
    """Karaoke captions: 3-4 words per chunk, each word lights up as it is spoken (upcoming words dimmed).
    Off when plan "captions" is false. React beats carry their own big word, so no caption there."""
    on = plan.get("captions", True)
    if isinstance(on, dict):
        on = not on.get("off", False)
    lay = {s["id"]: s.get("layout", "face") for s in plan.get("scenes", [])}
    top_face = caption_top(face, plan)
    chunks = []
    for e in timing["scenes"]:
        if lay.get(e["id"]) == "react":
            continue
        cur = []
        for w in e.get("words", []):
            cur.append(w)
            if len(cur) >= 4 or re.search(r"[.,!?;:]$", w["text"]):
                chunks.append((e, cur)); cur = []
        if cur:
            chunks.append((e, cur))
    spans, tw = [], []
    for n, (e, ws) in enumerate(chunks):
        t0 = e["start"] + ws[0]["t"]
        nxt = chunks[n + 1][0]["start"] + chunks[n + 1][1][0]["t"] if n + 1 < len(chunks) else t0 + 2
        off = min(nxt, e["start"] + ws[-1]["end"] + 0.5, e["start"] + e["duration"])
        top = top_face if lay.get(e["id"]) in ("face", "fact") else 1480
        dark = " tk-kar-dark" if lay.get(e["id"]) == "list" else ""
        inner = " ".join(f'<i id="k{n}w{k}">{re.sub(r"[<>&]", "", w["text"]).strip(",;:")}</i>' for k, w in enumerate(ws))
        spans.append(f'    <div id="k{n}" class="tk-kar{dark}" style="top:{top}px">{inner}</div>')
        tw.append(f'      tl.fromTo($("#k{n}"), {{ opacity: 0 }}, {{ opacity: 1, duration: 0.01 }}, {max(0, t0 - 0.03):.3f});')
        for k, w in enumerate(ws):
            tw.append(f'      tl.fromTo($("#k{n}w{k}"), {{ opacity: 0.38 }}, {{ opacity: 1, duration: 0.06 }}, {e["start"] + w["t"]:.3f});')
        tw.append(f'      tl.fromTo($("#k{n}"), {{ opacity: 1 }}, {{ opacity: 0, duration: 0.01, immediateRender: false }}, {max(t0, off - 0.02):.3f});')
    body = "\n".join(spans) if on else "    <!-- captions off for this video (plan \"captions\": false) -->"
    js = "\n".join(tw) if on else ""
    return f'''<template>
  <style>
    #root {{ position: absolute; inset: 0; overflow: hidden; pointer-events: none; }}
  </style>
  <!-- generated by footage.py scaffold (style take): karaoke captions. Re-run scaffold to refresh; don't hand-edit. -->
  <div id="root" data-composition-id="overlay" data-width="{W}" data-height="{H}">
{body}
  </div>
  <script>
    (function () {{
      const root = document.querySelector('[data-composition-id="overlay"]');
      const $ = (s) => root.querySelector(s);
      const tl = gsap.timeline({{ paused: true }});
{js}
      tl.fromTo(root, {{ opacity: 1 }}, {{ opacity: 1, duration: {timing["total"]} }}, 0);
      window.__timelines["overlay"] = tl;
    }})();
  </script>
</template>
'''
