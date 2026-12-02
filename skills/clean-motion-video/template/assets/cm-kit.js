/* cm-kit.js: clean-motion-video helper library for HyperFrames scenes.
 *
 * Every helper ADDS tweens to a paused GSAP timeline you pass in, at an absolute
 * time t (seconds, local to the scene), and returns the time its motion ends so
 * beats can be chained:  let t = CM.blurWords(tl, el, 0.2);  t = CM.pop(tl, card, t + 0.1);
 *
 * Rules it follows (HyperFrames contract): fromTo only, no timers, no unseeded
 * randomness, layout measured once at build time, transforms instead of
 * width/height, never tweens display/visibility on a .clip (animate children).
 */
(function () {
  const CM = {};

  // ---------- utilities ----------
  CM.$ = (root, sel) => (typeof sel === "string" ? root.querySelector(sel) : sel);

  // Seeded PRNG (mulberry32) so "random" layouts render identically every time.
  CM.rng = function (seed) {
    let a = seed >>> 0;
    return function () {
      a |= 0; a = (a + 0x6d2b79f5) | 0;
      let t = Math.imul(a ^ (a >>> 15), 1 | a);
      t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
      return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
  };

  // Position of el relative to an ancestor, ignoring transforms (safe in a scaled preview).
  CM.pos = function (el, ancestor) {
    let x = 0, y = 0, n = el;
    while (n && n !== ancestor) { x += n.offsetLeft; y += n.offsetTop; n = n.offsetParent; }
    return { x, y, w: el.offsetWidth, h: el.offsetHeight, cx: x + el.offsetWidth / 2, cy: y + el.offsetHeight / 2 };
  };

  // Wrap each word of el in <span class="cm-w">; keeps <em>/<b> accent spans as one word group.
  CM.splitWords = function (el) {
    if (el.dataset.cmSplit) return Array.from(el.querySelectorAll(".cm-w"));
    const out = [];
    const walk = (node, parent) => {
      Array.from(node.childNodes).forEach((c) => {
        if (c.nodeType === 3) {
          c.textContent.split(/(\s+)/).forEach((part) => {
            if (!part) return;
            if (/^\s+$/.test(part)) { parent.appendChild(document.createTextNode(" ")); return; }
            const s = document.createElement("span"); s.className = "cm-w"; s.textContent = part;
            parent.appendChild(s); out.push(s);
          });
        } else if (c.nodeType === 1) {
          const clone = c.cloneNode(false); parent.appendChild(clone); walk(c, clone);
        }
      });
    };
    const frag = document.createElement(el.tagName); walk(el, frag);
    el.innerHTML = frag.innerHTML; el.dataset.cmSplit = "1";
    return Array.from(el.querySelectorAll(".cm-w"));
  };

  // Word-entrance style. "soft" (fade + light blur, no size change) is calmer for long or fast
  // narration, where the default scale-snap on every word reads as jitter. Set it with
  // data-word-style="soft" on the root (index.html #root); the default is the short-form "pop".
  CM.wordStyle = function () {
    const soft = !!document.querySelector('[data-word-style="soft"]');
    return soft ? { blur: 6, scale: 1, dur: 0.28, ease: "power2.out" } : { blur: 10, scale: 1.08, dur: 0.18, ease: "power3.out" };
  };

  // ---------- text ----------
  // Signature move: each word arrives blurred + slightly scaled and sharpens. No translate.
  CM.blurWords = function (tl, el, t, o = {}) {
    const words = CM.splitWords(el), ws = CM.wordStyle();
    const st = o.stagger ?? 0.08, d = o.dur ?? ws.dur, b = o.blur ?? ws.blur;
    words.forEach((w, i) => {
      tl.fromTo(w, { opacity: 0, filter: `blur(${b}px)`, scale: o.scale ?? ws.scale },
        { opacity: 1, filter: "blur(0px)", scale: 1, duration: d, ease: ws.ease }, t + i * st);
    });
    return t + (words.length - 1) * st + d;
  };

  // Voice-synced blur-in: word i appears at times[i] (scene-local seconds, copy them from
  // timing.json "words[].t"). Extra words without a time follow 0.08 s after the previous one.
  CM.speak = function (tl, el, times, o = {}) {
    const words = CM.splitWords(el), ws = CM.wordStyle();
    const d = o.dur ?? ws.dur, b = o.blur ?? ws.blur;
    let last = times[0] ?? 0;
    // mode "ink": the whole line is visible from frame 0 in light grey (a real thumbnail),
    // and each word turns to its own colour as it is spoken. Use it for the hook line.
    const ink = o.mode === "ink";
    words.forEach((w, i) => {
      const at = times[i] != null ? times[i] - (o.early ?? 0.05) : last + 0.08;
      last = at;
      if (ink) {
        const target = getComputedStyle(w).color;
        tl.fromTo(w, { color: o.from ?? "#C9C9CE" }, { color: target, duration: 0.16, ease: "power2.out" }, Math.max(0, at));
      } else {
        tl.fromTo(w, { opacity: 0, filter: `blur(${b}px)`, scale: o.scale ?? ws.scale },
          { opacity: 1, filter: "blur(0px)", scale: 1, duration: d, ease: ws.ease }, Math.max(0, at));
      }
    });
    return last + d;
  };

  // Words go from light grey to ink, no movement (quiet emphasis build).
  CM.greyToInk = function (tl, el, t, o = {}) {
    const words = CM.splitWords(el);
    const st = o.stagger ?? 0.09;
    words.forEach((w, i) => tl.fromTo(w, { color: o.from ?? "#C7C7CC" }, { color: o.to ?? "currentColor", duration: 0.2, ease: "power2.out" }, t + i * st));
    return t + words.length * st + 0.2;
  };

  // Typewriter into el (an input, a search bar...). cps = characters per second.
  // Deterministic: text is a pure function of tween progress.
  CM.type = function (tl, el, text, t, o = {}) {
    const cps = o.cps ?? 20, d = Math.max(0.2, text.length / cps);
    const caret = o.caret !== false;
    const proxy = { p: 0 };
    tl.fromTo(proxy, { p: 0 }, {
      p: 1, duration: d, ease: "none",
      onUpdate: () => {
        const n = Math.round(proxy.p * text.length);
        el.textContent = text.slice(0, n);
        if (caret) el.dataset.caret = proxy.p < 1 ? "on" : "off";
      },
    }, t);
    return t + d;
  };

  // Whole element blurs in / out (lines, cards, logos).
  CM.blurIn = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.22;
    tl.fromTo(el, { opacity: 0, filter: `blur(${o.blur ?? 12}px)`, scale: o.scale ?? 1.04, y: o.y ?? 0 },
      { opacity: 1, filter: "blur(0px)", scale: 1, y: 0, duration: d, ease: o.ease ?? "power3.out" }, t);
    return t + d;
  };
  CM.blurOut = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.16;
    tl.fromTo(el, { opacity: 1, filter: "blur(0px)", scale: 1 },
      { opacity: 0, filter: `blur(${o.blur ?? 10}px)`, scale: o.scale ?? 0.98, duration: d, ease: "power2.in", immediateRender: false }, t);
    return t + d;
  };

  // Pop: element scales in with a small overshoot (chips, icons, badges, bubbles).
  CM.pop = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.35;
    tl.fromTo(el, { opacity: 0, scale: o.from ?? 0.6, filter: "blur(6px)" },
      { opacity: 1, scale: 1, filter: "blur(0px)", duration: d, ease: o.ease ?? "back.out(1.6)" }, t);
    return t + d;
  };

  // Slot roll: show each child of `stack` in turn like a picker; lands on the last.
  CM.roll = function (tl, stack, t, o = {}) {
    const items = Array.from(stack.children);
    const step = o.step ?? 0.12;
    const h = items[0].offsetHeight;
    items.forEach((it, i) => tl.fromTo(it, { opacity: 0 }, { opacity: 1, duration: 0.01 }, t));
    tl.fromTo(stack, { y: 0, filter: "blur(0px)" }, {
      y: -h * (items.length - 1), duration: step * (items.length - 1), ease: o.ease ?? "power2.inOut",
    }, t);
    tl.fromTo(stack, { filter: "blur(3px)" }, { filter: "blur(0px)", duration: 0.15, ease: "power2.out", immediateRender: false }, t + step * (items.length - 1));
    return t + step * (items.length - 1) + 0.15;
  };

  // Count a number up/down inside el. fmt(n) formats the display.
  CM.count = function (tl, el, t, from, to, o = {}) {
    const d = o.dur ?? 0.9, fmt = o.fmt ?? ((n) => Math.round(n).toLocaleString("en-US"));
    const proxy = { v: from };
    tl.fromTo(proxy, { v: from }, { v: to, duration: d, ease: o.ease ?? "power3.out", onUpdate: () => (el.textContent = fmt(proxy.v)) }, t);
    return t + d;
  };

  // Words fly in from a seeded scatter and settle into the sentence.
  CM.assemble = function (tl, el, t, o = {}) {
    const words = CM.splitWords(el), r = CM.rng(o.seed ?? 7);
    const spread = o.spread ?? 420, d = o.dur ?? 0.7;
    words.forEach((w, i) => {
      tl.fromTo(w, { x: (r() - 0.5) * spread * 2, y: (r() - 0.5) * spread, opacity: 0, filter: "blur(8px)", rotation: (r() - 0.5) * 20 },
        { x: 0, y: 0, opacity: 1, filter: "blur(0px)", rotation: 0, duration: d, ease: "expo.out" }, t + i * 0.03);
    });
    return t + words.length * 0.03 + d;
  };
  CM.scatter = function (tl, el, t, o = {}) {
    const words = CM.splitWords(el), r = CM.rng(o.seed ?? 11);
    const spread = o.spread ?? 420, d = o.dur ?? 0.5;
    words.forEach((w) => {
      tl.fromTo(w, { x: 0, y: 0, opacity: 1, filter: "blur(0px)" },
        { x: (r() - 0.5) * spread * 2, y: (r() - 0.5) * spread, opacity: 0, filter: "blur(8px)", duration: d, ease: "power3.in", immediateRender: false }, t);
    });
    return t + d;
  };

  // ---------- UI ----------
  // Morph a container by clip-path (no width/height tweens): from a small pill to its full box.
  // fromInset/toInset are [top,right,bottom,left] in px; radius in px.
  CM.morph = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.45;
    const f = o.from ?? [0, el.offsetWidth * 0.4, 0, el.offsetWidth * 0.4];
    const to = o.to ?? [0, 0, 0, 0];
    const ins = (a, r) => `inset(${a[0]}px ${a[1]}px ${a[2]}px ${a[3]}px round ${r}px)`;
    tl.fromTo(el, { clipPath: ins(f, o.fromRadius ?? 999), opacity: o.fade === false ? 1 : 0.0 },
      { clipPath: ins(to, o.toRadius ?? 28), opacity: 1, duration: d, ease: o.ease ?? "expo.out" }, t);
    return t + d;
  };

  // Fake cursor glides to target, presses, target dips. Returns the press time (put the tap sfx there).
  CM.tap = function (tl, cursor, target, root, t, o = {}) {
    const p = CM.pos(target, root);
    const from = o.from ?? { x: p.cx + 260, y: p.cy + 220 };
    const tx = p.cx + (o.dx ?? 0), ty = p.cy + (o.dy ?? 6);
    const travel = o.travel ?? 0.55;
    tl.fromTo(cursor, { x: from.x, y: from.y, opacity: 0, scale: 1 },
      { x: tx, y: ty, opacity: 1, duration: travel, ease: "power3.inOut" }, t);
    const press = t + travel + 0.05;
    tl.fromTo(cursor, { scale: 1 }, { scale: 0.82, duration: 0.08, ease: "power2.in", yoyo: true, repeat: 1, immediateRender: false }, press - 0.08);
    tl.fromTo(target, { scale: 1 }, { scale: 0.95, duration: 0.08, ease: "power2.in", yoyo: true, repeat: 1, immediateRender: false }, press - 0.08);
    if (o.leave !== false) tl.fromTo(cursor, { opacity: 1 }, { opacity: 0, duration: 0.2, immediateRender: false }, press + 0.35);
    return press;
  };

  // Camera push: scale/translate a stage wrapper so a point fills the frame (e.g. an input being typed).
  CM.camera = function (tl, stage, t, o = {}) {
    const d = o.dur ?? 0.8;
    tl.fromTo(stage, { scale: o.fromScale ?? 1, x: o.fromX ?? 0, y: o.fromY ?? 0 },
      { scale: o.scale ?? 1.6, x: o.x ?? 0, y: o.y ?? 0, duration: d, ease: o.ease ?? "power2.inOut", immediateRender: false }, t);
    return t + d;
  };

  // ---------- transitions ----------
  // Whip: out-element leaves fast one way, in-element arrives blurred from the other and sharpens.
  // Pair with data-motion-blur="on" on the root for a real smear.
  CM.whip = function (tl, outEl, inEl, t, o = {}) {
    const dist = o.dist ?? 900, dir = o.dir === "right" ? 1 : -1, d = o.dur ?? 0.28;
    if (outEl) tl.fromTo(outEl, { x: 0, opacity: 1 }, { x: dist * dir, opacity: 0, duration: d, ease: "power3.in", immediateRender: false }, t);
    if (inEl) tl.fromTo(inEl, { x: -dist * dir, opacity: 0, filter: "blur(10px)" }, { x: 0, opacity: 1, filter: "blur(0px)", duration: d + 0.12, ease: "expo.out" }, t + d * 0.7);
    return t + d * 0.7 + d + 0.12;
  };

  // "Barcode" glitch: vertical streak smear for ~4 frames (the account's signature cut accent).
  CM.barcode = function (tl, el, t, o = {}) {
    const id = "cm-vs-" + Math.floor(CM.rng(o.seed ?? (t * 1000) | 0)() * 1e9);
    const svgNS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(svgNS, "svg");
    svg.setAttribute("width", "0"); svg.setAttribute("height", "0"); svg.style.position = "absolute";
    svg.innerHTML = `<filter id="${id}" x="-20%" y="-60%" width="140%" height="220%"><feGaussianBlur stdDeviation="0 0"/></filter>`;
    el.parentNode.insertBefore(svg, el);
    const blur = svg.querySelector("feGaussianBlur");
    const d = o.dur ?? 0.16;
    tl.fromTo(el, { filter: `url(#${id})` }, { filter: `url(#${id})`, duration: 0.01 }, t);
    tl.fromTo(blur, { attr: { stdDeviation: "0 0" } }, { attr: { stdDeviation: `0 ${o.amount ?? 60}` }, duration: d / 2, ease: "power2.in" }, t);
    tl.fromTo(blur, { attr: { stdDeviation: `0 ${o.amount ?? 60}` } }, { attr: { stdDeviation: "0 0" }, duration: d / 2, ease: "power2.out", immediateRender: false }, t + d / 2);
    tl.fromTo(el, { scaleY: 1 }, { scaleY: 1.25, duration: d / 2, yoyo: true, repeat: 1, ease: "power2.inOut", immediateRender: false }, t);
    tl.fromTo(el, { filter: `url(#${id})` }, { filter: "none", duration: 0.01, immediateRender: false }, t + d);
    return t + d;
  };

  // Iris: next layer opens as a circle from a point (default centre).
  CM.iris = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.5, x = o.x ?? "50%", y = o.y ?? "50%";
    tl.fromTo(el, { clipPath: `circle(0% at ${x} ${y})` }, { clipPath: `circle(150% at ${x} ${y})`, duration: d, ease: o.ease ?? "power3.inOut" }, t);
    return t + d;
  };

  // Lens reveal: soft white vignette clears onto the next layer (the "See who's around you" move).
  CM.lens = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.6;
    tl.fromTo(el, { opacity: 0, scale: 1.25, filter: "blur(16px)" }, { opacity: 1, scale: 1, filter: "blur(0px)", duration: d, ease: "expo.out" }, t);
    return t + d;
  };

  // Colour flood: background colour/gradient change while the hero stays (problem -> solution).
  CM.flood = function (tl, bg, t, toBackground, o = {}) {
    const d = o.dur ?? 0.45;
    tl.fromTo(bg, { opacity: 0 }, { opacity: 1, duration: d, ease: "power2.inOut" }, t);
    if (toBackground) bg.style.background = toBackground;
    return t + d;
  };

  // ---------- footage mode (references/footage.md) ----------
  // Play a scene timeline k times faster as a whole (e.g. after a voice tempo change).
  CM.speedWrap = function (tl, k) {
    const outer = gsap.timeline({ paused: true });
    tl.paused(false); tl.timeScale(k);
    outer.add(tl, 0);
    return outer;
  };

  // Headline "decode": letters scramble and settle left to right (deterministic). Keeps <b> accents.
  CM.decode = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.45, set = o.chars ?? "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#%&";
    const nodes = [];
    const walk = (n) => n.nodeType === 3 ? nodes.push([n, n.nodeValue]) : n.childNodes.forEach(walk);
    walk(el);
    const total = nodes.reduce((a, [, s]) => a + s.length, 0) || 1;
    const proxy = { p: 0 };
    const paint = () => {
      const step = Math.floor(proxy.p * 24);
      let k = 0;
      nodes.forEach(([n, s]) => {
        let out = "";
        for (let i = 0; i < s.length; i++, k++) {
          const ch = s[i];
          if (ch === " " || proxy.p >= 1 || k / total < proxy.p * 1.15 - 0.15) out += ch;
          else { const r = CM.rng(k * 97 + step * 13)(); out += set[Math.floor(r * set.length)]; }
        }
        n.nodeValue = out;
      });
    };
    tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.06 }, t);
    tl.fromTo(proxy, { p: 0 }, { p: 1, duration: d, ease: "power1.out", onUpdate: paint }, t);
    return t + d;
  };

  // A number (or any element) starts blurred and sharpens when it is said.
  CM.sharpen = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.35;
    tl.fromTo(el, { filter: `blur(${o.blur ?? 14}px)`, opacity: o.from ?? 0.5 }, { filter: "blur(0px)", opacity: 1, duration: d, ease: "power2.out" }, t);
    return t + d;
  };

  // Checklist rows tick in one per spoken phrase: rows = [el...], times = [t...].
  CM.ticks = function (tl, rows, times, o = {}) {
    rows.forEach((r, i) => {
      const t = times[i] ?? (times[times.length - 1] + 0.4 * (i - times.length + 1));
      tl.fromTo(r, { opacity: 0, x: -30, filter: "blur(6px)" }, { opacity: 1, x: 0, filter: "blur(0px)", duration: 0.3, ease: "expo.out" }, t);
      const tick = r.querySelector(".fk-tick");
      if (tick) tl.fromTo(tick, { scale: 0.3 }, { scale: 1, duration: 0.3, ease: "back.out(2.2)" }, t + 0.06);
    });
    return (times[rows.length - 1] ?? 0) + 0.36;
  };

  // Mini bar chart grows (children of `box`), staggered.
  CM.bars = function (tl, box, t, o = {}) {
    const bars = Array.from(box.children), st = o.stagger ?? 0.06;
    bars.forEach((b, i) => tl.fromTo(b, { scaleY: 0.08 }, { scaleY: 1, duration: 0.35, ease: "expo.out" }, t + i * st));
    return t + bars.length * st + 0.35;
  };

  // Draw an SVG path/line (connector between nodes).
  CM.draw = function (tl, path, t, o = {}) {
    const len = path.getTotalLength ? path.getTotalLength() : 300, d = o.dur ?? 0.45;
    path.style.strokeDasharray = len;
    tl.fromTo(path, { strokeDashoffset: len }, { strokeDashoffset: 0, duration: d, ease: o.ease ?? "power2.inOut" }, t);
    return t + d;
  };

  // Slow push-in on a full-screen photo/clip (style B cutaways): scale 1 -> 1.12 over the beat, a little drift.
  CM.push = function (tl, el, t, dur, o = {}) {
    tl.fromTo(el, { scale: o.from ?? 1.0, x: 0, y: 0 }, { scale: o.to ?? 1.12, x: o.x ?? 0, y: o.y ?? -20, duration: Math.max(0.5, dur), ease: "none" }, t);
    return t + dur;
  };


  // ---------- Apple motion v2 (root data-design="apple") ----------
  // From the installed skills: apple-design (critically damped springs, damping 1.0, response 0.3-0.5 s; no overshoot
  // unless a gesture carried momentum; materials "materialise" by blur and scale together; enter and exit on one path)
  // and design-taste-frontend motion.md (entrance curve cubic-bezier(.22,1,.36,1); headline rises line by line out of
  // word masks, 700 ms, lines 80 ms apart; what follows fades up 12 px, 520 ms, 60 ms apart; nothing bounces).
  CM.bezier = function (x1, y1, x2, y2) {
    const cx = 3 * x1, bx = 3 * (x2 - x1) - cx, ax = 1 - cx - bx, cy = 3 * y1, by = 3 * (y2 - y1) - cy, ay = 1 - cy - by;
    const X = (t) => ((ax * t + bx) * t + cx) * t, Y = (t) => ((ay * t + by) * t + cy) * t, dX = (t) => (3 * ax * t + 2 * bx) * t + cx;
    return function (p) {
      if (p <= 0) return 0; if (p >= 1) return 1;
      let t = p;
      for (let i = 0; i < 8; i++) { const e = X(t) - p, d = dX(t); if (Math.abs(e) < 1e-6 || Math.abs(d) < 1e-6) break; t -= e / d; }
      return Y(Math.min(1, Math.max(0, t)));
    };
  };
  CM.EASE_ENTER = CM.bezier(0.22, 1, 0.36, 1);      // an entrance settling
  CM.EASE_UI = CM.bezier(0.2, 0.8, 0.2, 1);         // a UI step
  // A spring as a GSAP ease: Apple's two parameters. damping 1 = critically damped (no overshoot).
  // Returns { ease, dur }: dur is the spring's own settle time for that response, ease runs 0 -> 1 over it.
  CM.spring = function (response = 0.4, damping = 1) {
    const w = (2 * Math.PI) / response;
    const f = damping >= 1
      ? (t) => 1 - (1 + w * t) * Math.exp(-w * t)
      : (t) => { const wd = w * Math.sqrt(1 - damping * damping);
                 return 1 - Math.exp(-damping * w * t) * (Math.cos(wd * t) + (damping * w / wd) * Math.sin(wd * t)); };
    let dur = response;
    while (dur < 4 * response && Math.abs(1 - f(dur)) > 0.002) dur += 0.01;
    const end = f(dur);
    return { ease: (p) => (p >= 1 ? 1 : f(p * dur) / end), dur: Math.round(dur * 1000) / 1000 };
  };
  CM.SPRING = CM.spring(0.45, 1).ease;              // the house spring curve (critically damped)
  CM.isApple = function (el) {
    try {
      const n = Array.isArray(el) ? el[0] : (el && el.length && !el.nodeType ? el[0] : el);
      return !!((n && n.closest && n.closest('[data-design="apple"]')) || document.querySelector('[data-design="apple"]'));
    } catch (e) { return false; }
  };
  // Wrap every word of el in a mask (.aw > span), keeping inline markup (<b>) around its words. Measured once.
  CM.maskWords = function (el) {
    if (!el || el.dataset.masked) return Array.from(el ? el.querySelectorAll(".aw > span") : []);
    const walk = (node) => {
      Array.from(node.childNodes).forEach((c) => {
        if (c.nodeType === 3) {
          const frag = document.createDocumentFragment();
          c.textContent.split(/(\s+)/).forEach((part) => {
            if (!part) return;
            if (/^\s+$/.test(part)) { frag.appendChild(document.createTextNode(part)); return; }
            const m = document.createElement("span"); m.className = "aw";
            const w = document.createElement("span"); w.textContent = part; m.appendChild(w); frag.appendChild(m);
          });
          c.replaceWith(frag);
        } else if (c.nodeType === 1 && !c.classList.contains("aw")) walk(c);
      });
    };
    walk(el); el.dataset.masked = "1";
    return Array.from(el.querySelectorAll(".aw > span"));
  };
  // Headline: rises line by line out of its word masks (700 ms each, lines 80 ms apart).
  CM.riseWords = function (tl, el, t, o = {}) {
    const words = CM.maskWords(el);
    if (!words.length) return t;
    const lines = []; let top = null;
    words.forEach((w) => { const y = Math.round(w.parentNode.offsetTop); if (y !== top) { lines.push([]); top = y; } lines[lines.length - 1].push(w); });
    const d = o.dur ?? 0.7, gap = o.gap ?? 0.08;
    lines.forEach((ln, i) => tl.fromTo(ln, { yPercent: 108 }, { yPercent: 0, duration: d, ease: CM.EASE_ENTER }, t + i * gap));
    tl.fromTo(el, { opacity: 0 }, { opacity: 1, duration: 0.01 }, t);
    return t + d + (lines.length - 1) * gap;
  };
  // What follows a headline: fades up 12 px, 520 ms.
  CM.fadeUp = function (tl, el, t, o = {}) {
    const d = o.dur ?? 0.52;
    tl.fromTo(el, { opacity: 0, y: o.y ?? 12 }, { opacity: 1, y: 0, duration: d, ease: CM.EASE_ENTER }, t);
    return t + d;
  };
  // A surface arriving as a material: blur and scale together on a critically damped spring.
  CM.materialize = function (tl, el, t, o = {}) {
    const s = CM.spring(o.response ?? 0.45, 1);
    tl.fromTo(el, { opacity: 0, scale: o.from ?? 0.96, y: o.y ?? 10, filter: `blur(${o.blur ?? 10}px)` },
      { opacity: 1, scale: 1, y: 0, filter: "blur(0px)", duration: s.dur, ease: s.ease }, t);
    return t + s.dur;
  };
  const _pop = CM.pop, _blurIn = CM.blurIn, _ticks = CM.ticks, _count = CM.count;
  CM.pop = function (tl, el, t, o = {}) { return CM.isApple(el) ? CM.materialize(tl, el, t, {}) : _pop(tl, el, t, o); };
  CM.blurIn = function (tl, el, t, o = {}) { return CM.isApple(el) ? CM.fadeUp(tl, el, t, {}) : _blurIn(tl, el, t, o); };
  CM.ticks = function (tl, rows, times, o = {}) {
    if (!CM.isApple(rows)) return _ticks(tl, rows, times, o);
    rows.forEach((r, i) => {
      const t = times[i] ?? (times[times.length - 1] + 0.3 * (i - times.length + 1));
      CM.fadeUp(tl, r, t);
      const tick = r.querySelector(".fk-tick, .ap-check");          // the tick fades in as it grows from 70 %
      if (tick) tl.fromTo(tick, { scale: 0.7, opacity: 0 }, { scale: 1, opacity: 1, duration: 0.3, ease: CM.EASE_UI }, t + 0.1);
    });
    return (times[rows.length - 1] ?? 0) + 0.52;
  };
  CM.count = function (tl, el, t, from, to, o = {}) {
    if (!CM.isApple(el)) return _count(tl, el, t, from, to, o);
    return _count(tl, el, t, from, to, Object.assign({}, o, { dur: o.dur ?? 1.0, ease: CM.EASE_ENTER }));
  };

  window.CM = CM;
})();
