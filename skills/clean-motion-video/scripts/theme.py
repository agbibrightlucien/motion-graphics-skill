"""Per-video theme for footage edits: read the colours of the speaker's outfit and the background, then pick an
Apple-style theme (light | dark | tint) and an Apple system accent, so no two videos share one look.
Used by footage.py (`ingest`, `theme`, `scaffold`); stdlib only.

Rules (the user asked for themes that follow "what is in the video, the dress I'm wearing, the colours in the video"):
- accent  = the Apple system colour nearest the outfit's main hue when the outfit is colourful; else the background's
            main hue when that is colourful; else a calm rotation (blue, indigo, teal, orange, green, purple) by seed.
- theme   = tint  when the outfit is strongly colourful (soft pastel of the accent, white cards: the colour carries over)
            dark  when the scene is dim or the outfit is neutral-dark on a dark background
            light otherwise (Apple's #F5F5F7 with white cards)
  A plan can force either: "theme": {"mode": "light|dark|tint", "accent": "blue"}.
"""
import colorsys, os, subprocess

APPLE = {   # name: (hue deg, light-mode hex, dark-mode hex)
    "red": (3, "#FF3B30", "#FF453A"), "orange": (33, "#FF9500", "#FF9F0A"), "yellow": (48, "#FFCC00", "#FFD60A"),
    "green": (135, "#34C759", "#30D158"), "mint": (177, "#00C7BE", "#63E6E2"), "teal": (189, "#30B0C7", "#40C8E0"),
    "cyan": (199, "#32ADE6", "#64D2FF"), "blue": (211, "#007AFF", "#0A84FF"), "indigo": (241, "#5856D6", "#5E5CE6"),
    "purple": (280, "#AF52DE", "#BF5AF2"), "pink": (349, "#FF2D55", "#FF375F"), "brown": (33, "#A2845E", "#AC8E68"),
}
ROTATE = ["blue", "teal", "orange", "green", "cyan", "pink"]   # never violet (design-taste-frontend)
# text-safe accent on light grounds (yellow/mint/cyan are too pale for words on white)
INK_ON_LIGHT = {"yellow": "#B88A00", "mint": "#00A39B", "cyan": "#0A84C4", "teal": "#1E8FA3", "green": "#1F9D4C", "orange": "#E07A00"}


def _hex(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def _mix(a, b, t):
    """a -> b by t (0..1), hex in/out."""
    x, y = _hex(a), _hex(b)
    return "#" + "".join(f"{round(p + (q - p) * t):02X}" for p, q in zip(x, y))


def _rgba(h, a):
    r, g, b = _hex(h); return f"rgba({r},{g},{b},{a})"


def _frames(video, n=10, w=180, h=320):
    try:
        dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                   capture_output=True, text=True).stdout or 0)
    except Exception:
        dur = 0
    out = []
    for k in range(n):
        t = max(0.2, dur * (k + 0.5) / n) if dur else 0.5
        r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", "-vf", f"scale={w}:{h}",
                            "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
        if len(r.stdout) == w * h * 3:
            out.append(r.stdout)
    return out, w, h


def _stats(pixels):
    """-> (colourful share, main hue deg or None, mean luma 0..1, mean saturation)"""
    if not pixels:
        return 0, None, 0.5, 0
    bins, col, lum, sat = [0.0] * 36, 0, 0.0, 0.0
    for r, g, b in pixels:
        hh, ss, vv = colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)
        lum += (0.2126 * r + 0.7152 * g + 0.0722 * b) / 255
        sat += ss
        if ss > 0.38 and vv > 0.22:
            col += 1
            bins[int(hh * 36) % 36] += ss * vv
    n = len(pixels)
    hue = None
    if col:
        k = max(range(36), key=lambda i: bins[i] + 0.5 * (bins[i - 1] + bins[(i + 1) % 36]))
        hue = k * 10 + 5
    return col / n, hue, lum / n, sat / n


def nearest(hue, lum=0.5, sat=0.5, allow_brown=True):
    if hue is None:
        return None
    if allow_brown and 15 <= hue <= 45 and (lum < 0.35 or sat < 0.42):
        return "brown"
    if hue >= 335 or hue < 12:                  # crimson/scarlet reads as red; only a light, bright one is pink
        return "pink" if (lum > 0.5 and 335 <= hue < 352) else "red"
    if 225 <= hue < 335:                        # violet hues: the taste skill bans violet accents -> blue or pink
        return "blue" if hue < 262 else "pink"
    d = lambda a, b: min(abs(a - b), 360 - abs(a - b))
    return min((k for k in APPLE if k not in ("brown", "indigo", "purple")), key=lambda k: d(APPLE[k][0], hue))


def analyse(video, face):
    """Outfit = the chest area below the head; background = the band above the head and the strips beside it."""
    frames, w, h = _frames(video)
    sx, sy = w / 1080, h / 1920
    cx, top, hw = face.get("cx", 540) * sx, face.get("top", 420) * sy, face.get("head_w", 420) * sx
    chest_y = min(h - 10, top + hw * 1.55 * (sy / sx))
    outfit, bg = [], []
    for fr in frames:
        for y in range(0, h, 2):
            for x in range(0, w, 2):
                i = (y * w + x) * 3
                p = (fr[i], fr[i + 1], fr[i + 2])
                if y >= chest_y and abs(x - cx) <= hw * 0.95:
                    outfit.append(p)
                elif y < top - 6 * sy or (y < chest_y and abs(x - cx) > hw * 0.85):
                    bg.append(p)
    return {"outfit": _stats(outfit), "bg": _stats(bg), "frames": len(frames)}


def build(mode, accent):
    """CSS variables for one theme + accent. Surfaces are one step off the ground with a hairline and no resting
    shadow (design-taste-frontend cards); --fk-glass is the one translucent material (apple-design materials)."""
    _, lt, dk = APPLE[accent]
    if mode == "dark":
        a = dk
        return {"--fk-bg": "#000000", "--fk-bg2": "#000000", "--fk-card": "#1C1C1E", "--fk-tile": "#2C2C2E",
                "--fk-line": "rgba(255,255,255,0.10)", "--fk-rim": "inset 0 1px 0 rgba(255,255,255,0.06)",
                "--fk-ink": "#F5F5F7", "--fk-muted": "#98989D", "--fk-accent": a, "--fk-accent-ink": a,
                "--fk-accent2": APPLE["blue" if accent != "blue" else "orange"][2], "--fk-good": "#30D158",
                "--fk-glow": _rgba(a, 0.18), "--fk-leak1": a, "--fk-leak2": "#FFFFFF", "--fk-dot": "rgba(255,255,255,0.07)",
                "--fk-shadow": "none", "--fk-glass": "rgba(28,28,30,0.62)", "--fk-glass-edge": "rgba(255,255,255,0.14)",
                "--fk-on-accent": "#FFFFFF"}
    a = lt
    ink_a = INK_ON_LIGHT.get(accent, a)
    common = {"--fk-card": "#FFFFFF", "--fk-ink": "#1D1D1F", "--fk-accent": a, "--fk-accent-ink": ink_a, "--fk-good": "#1F9D4C",
              "--fk-rim": "0 0 0 0 transparent", "--fk-shadow": "none", "--fk-glass": "rgba(255,255,255,0.66)",
              "--fk-glass-edge": "rgba(255,255,255,0.9)", "--fk-on-accent": "#FFFFFF", "--fk-leak2": "#FFFFFF"}
    if mode == "tint":
        return dict(common, **{"--fk-bg": _mix("#FFFFFF", a, 0.12), "--fk-bg2": _mix("#FFFFFF", a, 0.12), "--fk-tile": _mix("#FFFFFF", a, 0.10),
                               "--fk-line": _rgba(_mix(a, "#1D1D1F", 0.4), 0.12), "--fk-muted": _mix("#6E6E73", a, 0.22),
                               "--fk-accent2": _mix(a, "#1D1D1F", 0.35), "--fk-glow": _rgba(a, 0.13), "--fk-leak1": _mix("#FFFFFF", a, 0.5),
                               "--fk-dot": _rgba(a, 0.12)})
    return dict(common, **{"--fk-bg": "#F5F5F7", "--fk-bg2": "#F5F5F7", "--fk-tile": "#EDEDF0", "--fk-line": "rgba(0,0,0,0.08)",
                           "--fk-muted": "#6E6E73", "--fk-accent2": APPLE["blue" if accent != "blue" else "teal"][1],
                           "--fk-glow": _rgba(a, 0.12), "--fk-leak1": _mix("#FFFFFF", a, 0.45), "--fk-dot": "rgba(0,0,0,0.06)"})


def pick(video, face, seed="", force=None):
    """-> {"mode", "accent", "vars", "why"} for this video."""
    force = force or {}
    a = analyse(video, face) if os.path.exists(video) else {"outfit": (0, None, 0.5, 0), "bg": (0, None, 0.5, 0), "frames": 0}
    o_col, o_hue, o_lum, o_sat = a["outfit"]
    b_col, b_hue, b_lum, b_sat = a["bg"]
    why = []
    accent = force.get("accent")
    if not accent:
        if o_col >= 0.28:
            accent = nearest(o_hue, o_lum, o_sat); why.append(f"outfit is {accent} ({o_col:.0%} colourful)")
        elif b_col >= 0.18:
            accent = nearest(b_hue, b_lum, b_sat, allow_brown=False); why.append(f"outfit is neutral; background is {accent}")
        else:
            accent = ROTATE[sum(map(ord, seed)) % len(ROTATE)]; why.append(f"neutral outfit and background; rotation pick {accent}")
    mode = force.get("mode")
    if not mode:
        scene = (o_lum + b_lum) / 2
        if o_col >= 0.45 and o_sat >= 0.35:
            mode = "tint"; why.append("strong outfit colour -> tinted theme")
        elif scene < 0.30 or (o_lum < 0.25 and b_lum < 0.40):
            mode = "dark"; why.append(f"dim scene (luma {scene:.2f}) -> dark theme")
        else:
            mode = "light"; why.append(f"bright scene (luma {scene:.2f}) -> light theme")
    if force.get("mode") or force.get("accent"):
        why.insert(0, "forced: " + " + ".join(str(v) for v in (force.get("mode"), force.get("accent")) if v))
    return {"mode": mode, "accent": accent, "vars": build(mode, accent), "why": "; ".join(why),
            "measured": {"outfit": [round(x, 3) if isinstance(x, float) else x for x in a["outfit"]],
                         "bg": [round(x, 3) if isinstance(x, float) else x for x in a["bg"]]}}


def css(vars_):
    return '[data-palette="auto"] {\n  ' + "\n  ".join(f"{k}: {v};" for k, v in vars_.items()) + "\n}\n"


# ---------------------------------------------------------------- icons
# Original filled glyphs drawn in the SF Symbols manner (24-unit grid, rounded corners, one visual weight).
# They are NOT Apple's SF Symbols (those are licensed for Apple platforms only); use sym(name) in panels.
ICONS = {
    "eye": '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z"/><circle cx="12" cy="12" r="3"/>',
    "heart": '<path d="M19.5 12.6 12 20l-7.5-7.4A4.6 4.6 0 0 1 12 6.6a4.6 4.6 0 0 1 7.5 6z"/>',
    "clock": '<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
    "play": '<path d="M7 4.8v14.4L19 12z"/>',
    "check": '<circle cx="12" cy="12" r="9"/><path d="m8.2 12.3 2.6 2.6 5-5.3"/>',
    "calendar": '<rect x="3.5" y="5" width="17" height="15" rx="3"/><path d="M3.5 10h17M8 3v4M16 3v4"/>',
    "chart": '<path d="M3.5 17.5 9 12l4 4 7.5-8"/><path d="M15 8h5.5v5.5"/>',
    "flame": '<path d="M12 21c3.6 0 6.5-2.7 6.5-6.4 0-3.2-2-5.3-3.6-7-.6 1.3-1.3 2.2-2.4 2.8.2-2.8-.8-5.5-3-7.4-.7 2.9-2.3 4.6-3.8 6.2C4.6 10.3 5.5 12 5.5 14.6 5.5 18.3 8.4 21 12 21z"/>',
    "person": '<circle cx="12" cy="8.5" r="3.8"/><path d="M4.5 20c.9-3.6 3.9-5.6 7.5-5.6s6.6 2 7.5 5.6"/>',
    "plus": '<path d="M12 5v14M5 12h14"/>',
    "arrow.up": '<path d="M12 19V5M6 11l6-6 6 6"/>',
    "bell": '<path d="M6 16V11a6 6 0 0 1 12 0v5l1.5 2h-15z"/><path d="M10 21h4"/>',
}
FILLED = {"play"}                                   # glyphs that read as solid shapes (a play triangle)


def sym(name, size=None, color="currentColor"):
    """An icon as inline SVG in the one line set; it takes the text colour (stroke 2 on a 24 grid, round caps)."""
    sz = f' width="{size}" height="{size}"' if size else ""
    if name in FILLED:
        return f'<svg viewBox="0 0 24 24"{sz} fill="{color}" stroke="{color}" stroke-width="2" stroke-linejoin="round" aria-hidden="true">{ICONS[name]}</svg>'
    return (f'<svg viewBox="0 0 24 24"{sz} fill="none" stroke="{color}" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" '
            f'aria-hidden="true">{ICONS[name]}</svg>')
