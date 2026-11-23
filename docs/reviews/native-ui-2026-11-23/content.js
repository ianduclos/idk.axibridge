/* ------------------------------------------------------------- helpers */
const S = n => "shots/" + n + ".jpg";
const mk = (x, y, n) => ({ x: x / 14, y: y / 8.75, n });   // pixel position in a 1400 x 875 picture
const M = n => `<span class="mk">${n}</span>`;
const bx = (c, l, t, w, h, inner = "") => `<div class="${c}" style="left:${l}%;top:${t}%;width:${w}%;height:${h}%">${inner}</div>`;
const INK = `<svg viewBox="0 0 100 73" fill="none" stroke="#2A2927" stroke-width="0.7"><path d="M22 20c10-8 22-6 30 2s20 6 26-2M18 40c8 10 20 12 30 4s22-8 32 2M26 58c12-6 20 4 30 0s14-10 22-4"/><path d="M60 12l14 8v16l-14 8-14-8V20z"/></svg>`;
const INKBIG = `<svg viewBox="0 0 100 73" fill="none" stroke="#2A2927" stroke-width="0.6"><path d="M10 30c6-14 20-20 34-14s18 20 8 30-28 8-34-2M30 14c4 6 2 14-2 20M36 12c4 8 2 16-2 22M42 12c4 8 3 16-1 24M20 50c10 6 22 8 30 2s8-16 18-18M52 20l22 4-16 10M12 60c14-4 24 2 36 0"/></svg>`;
const rows = (list) => list.map(([n, c]) => `<div class="lr ${c || ""}">${n}</div>`).join("");
const dials = (n, two) => `<div class="${two ? "dl2" : ""}">` + Array.from({ length: n }, (_, i) => `<div class="dl">${["Amplitude", "Wavelength", "Detail", "Step", "Relax", "Seed", "Angle", "Gap"][i % 8]}<u style="--v:${(i * 37 + 20) % 80}%"></u></div>`).join("") + `</div>`;
const LAYERS = [["Hatch"], ["Curve", "on"], ["Polygon"], ["Depth"], ["Dots"]];
const title = (extra = "", sw = "") => `<div class="aw-title">${sw}<b>drawing</b>${extra ? `<span>${extra}</span>` : ""}</div>`;
const status = t => `<div class="aw-status">${t}</div>`;
const rail = (l, c = "") => bx("aw-rail " + c, l, 5, 3, 91, `<b class="on"></b><b></b><b></b><b></b><b></b><b></b>`);
const paper = (sel = true, big = false) => `<div class="aw-paper">${big ? INKBIG : INK}${sel ? `<i class="sel"></i>` : ""}</div>`;
const tl = `<div style="display:flex;gap:6px;align-items:center"><span>Rest ◁ ▷</span><div class="trk" style="flex:1"><s style="left:0"></s><s style="left:48%"></s><s style="left:98%"></s><em style="left:30%"></em></div><span>frame 3/8</span></div><div>A · B · C · Add key · Ease</div>`;
const insRows = `<div class="ir">Layer<span>visible</span></div><div class="ir">Placement<span>12, 40</span></div><div class="ir">Generator<span>Lissajous</span></div><div class="ir">Displace<span>5</span></div><div class="ir"><b>Smoothen</b><span>0.5</span></div>`;
const benchCol = (keepMain) => `<h6>Territory</h6><div class="pb"><i class="${keepMain ? "main" : ""}">Keep as layer</i><i>Close</i></div><div class="pb"><i>Seed −</i><i>Seed +</i><i>Surprise</i><i>Back</i></div>` + dials(7);
const win = (cap, html) => `<div><div class="wcap">${cap}</div><div class="aw">${html}</div></div>`;
const wrow = (label, text, wins) => `<div class="wrow"><span class="ol">${label}</span><p>${text}</p><div class="wins">${wins.join("")}</div></div>`;

/* -------------------------------------------------- window arrangements */
// A: today's arrangement, tidied. B: his split pick (layers left, inspector right). C: canvas first, parameters on the canvas.
const ARR = {
  A: {
    compose: title() + rail(0) + bx("aw-canvas", 3, 5, 75, 91, paper()) +
      bx("aw-panel", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) +
      bx("aw-panel", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows + dials(2)) + status("Fit · 300 × 218 mm"),
    bench: title("· Territory bench") + bx("aw-stage", 0, 5, 77, 91, paper(false, true) + `<div class="tries"><b class="on"></b><b></b><b></b></div>`) +
      bx("aw-col", 77, 5, 23, 91, benchCol(false)) + status("seed 4032 · 12.4 m ink · 81 ms"),
    anim: title() + rail(0) + bx("aw-canvas", 3, 5, 75, 79, paper()) + bx("aw-tl", 3, 84, 75, 12, tl) +
      bx("aw-panel", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows([["Polygon ▸ A"], ["Polygon ▸ B", "on"], ["Polygon ▸ C"], ["Curve"], ["Hatch"]])) +
      bx("aw-panel", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows) + status("t 0.250 · frame 3/8"),
  },
  B: {
    compose: title() + rail(0) + bx("aw-panel l", 3, 5, 15, 91, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) +
      bx("aw-canvas", 18, 5, 59, 91, paper()) +
      bx("aw-panel", 77, 5, 23, 91, `<div class="aw-tab"><i>Source</i><i class="on">Effects</i><i>Arrange</i></div><div class="ir"><b>Curve</b><span>3 steps</span></div><div class="ir">Displace<span>5</span></div><div class="ir"><b>Smoothen</b><span>0.5</span></div>` + dials(4) + `<div class="ir">Jitter<span>1</span></div><div class="ir">Add effect<span>+</span></div>`) + status("Fit · 300 × 218 mm"),
    bench: title("· Territory bench") + rail(0, "dim") + bx("aw-panel l", 3, 5, 15, 91, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows([["Territory (try)", "on open"], ...LAYERS.map(([n]) => [n])])) +
      bx("aw-stage", 18, 5, 59, 91, paper(false, true) + `<div class="tries"><b class="on"></b><b></b><b></b></div>`) +
      bx("aw-col", 77, 5, 23, 91, benchCol(true)) + status("seed 4032 · 12.4 m ink · 81 ms"),
    anim: title() + rail(0) + bx("aw-panel l", 3, 5, 15, 91, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows([["Polygon ▸ A"], ["Polygon ▸ B", "on"], ["Polygon ▸ C"], ["Curve"], ["Hatch"]])) +
      bx("aw-canvas", 18, 5, 59, 79, paper()) + bx("aw-tl", 18, 84, 59, 12, tl) +
      bx("aw-panel", 77, 5, 23, 91, `<div class="aw-tab"><i>Source</i><i>Effects</i><i class="on">Arrange</i></div><div class="ir"><b>Polygon ▸ B</b><span>key</span></div>` + dials(3)) + status("t 0.250 · frame 3/8"),
  },
  C: {
    compose: title() + rail(0) + bx("aw-canvas", 3, 5, 81, 91, paper() + bx("aw-pal abs", 62, 22, 22, 40, `<div class="ir"><b>Smoothen</b><span>0.5</span></div>` + dials(4))) +
      bx("aw-panel", 84, 5, 16, 91, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows([["Hatch"], ["Curve", "on"], ["Source", "sub"], ["Displace", "sub"], ["Smoothen", "sub open"], ["Jitter", "sub"], ["Polygon"], ["Depth"]])) + status("Fit · 300 × 218 mm"),
    bench: title("· Territory bench") + bx("aw-stage", 0, 5, 100, 91, paper(false, true) + bx("aw-pal abs", 70, 10, 20, 70, `<div class="ir"><b>Territory</b><span>seed 4032</span></div><div class="pb"><i class="main">Keep</i><i>Surprise</i></div>` + dials(6)) + bx("tries v abs", 93, 12, 5, 70, `<b class="on"></b><b></b><b></b><b></b>`)) + status("seed 4032 · 12.4 m ink · 81 ms"),
    anim: title() + rail(0) + bx("aw-canvas", 3, 5, 81, 67, paper()) +
      bx("aw-tl", 3, 72, 81, 24, `<div style="display:flex;gap:6px"><span>Rest ◁ ▷</span><span>frame 3/8</span></div>` + ["Placement", "Radius", "Rotation"].map((n, i) => `<div class="lane"><span>${n}</span><div class="trk"><s style="left:${i * 9}%"></s><s style="left:${44 + i * 6}%"></s><s style="left:97%"></s><em style="left:30%"></em></div></div>`).join("")) +
      bx("aw-panel", 84, 5, 16, 91, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows([["Polygon ▸ A"], ["Polygon ▸ B", "on"], ["Polygon ▸ C"], ["Curve"], ["Hatch"]])) + status("t 0.250 · frame 3/8"),
  },
};
const arrRow = (k, name, text) => wrow(`${k} · ${name} (name to pick)`, text, [win("Composing, one layer selected", ARR[k].compose), win("A bench open", ARR[k].bench), win("Animating", ARR[k].anim)]);

/* ------------------------------------------------------------- sketches */
const SKETCH = {};
// A small Bezier path to edit and to draw, with the two ways of editing side by side.
SKETCH.pen = function (box, api) {
  const cv = el("canvas", { tabindex: "0", "aria-label": "Pen sketch: a path to edit" }); box.append(cv);
  const VW = 640, VH = 300, TOL = 10;
  let mode = "plain", bend = true, band = true, snap = 15, latch = false;
  let pts, closed, drag = null, hover = null, draft = false, ptr = null, said = "", sc = 1, ox = 0;
  const P = (x, y) => ({ x, y }), cp = p => (p ? P(p.x, p.y) : null);
  const lerp = (a, b, t) => P(a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t);
  const dist = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
  function reset() {
    pts = [{ x: 90, y: 225, hi: null, ho: null }, { x: 225, y: 95, hi: null, ho: null },
      { x: 400, y: 95, hi: P(335, 40), ho: P(465, 150) }, { x: 550, y: 225, hi: P(535, 130), ho: null }];
    closed = false; draft = false; drag = null; said = "";
  }
  const nseg = () => (closed ? pts.length : pts.length - 1);
  function seg(i) { const a = pts[i], b = pts[(i + 1) % pts.length]; return [a, a.ho || a, b.hi || b, b]; }
  function at(c, t) { const a = lerp(c[0], c[1], t), b = lerp(c[1], c[2], t), d = lerp(c[2], c[3], t); return lerp(lerp(a, b, t), lerp(b, d, t), t); }
  function hit(p) {
    for (let i = 0; i < pts.length; i++) for (const k of ["hi", "ho"]) if (pts[i][k] && dist(p, pts[i][k]) < TOL) return { type: "handle", i, k };
    for (let i = 0; i < pts.length; i++) if (dist(p, pts[i]) < TOL) return { type: "anchor", i };
    let best = null;
    for (let i = 0; i < nseg(); i++) { const c = seg(i); for (let s = 1; s < 40; s++) { const t = s / 40, d = dist(p, at(c, t)); if (d < TOL && (!best || d < best.d)) best = { type: "seg", i, t, d }; } }
    return best;
  }
  function move(a, dx, dy) { a.x += dx; a.y += dy; for (const k of ["hi", "ho"]) if (a[k]) { a[k].x += dx; a[k].y += dy; } }
  function split(i, t) {
    const a = pts[i], b = pts[(i + 1) % pts.length], c = seg(i), straight = !a.ho && !b.hi;
    const q = lerp(c[0], c[1], t), r = lerp(c[1], c[2], t), s = lerp(c[2], c[3], t), d = lerp(q, r, t), e = lerp(r, s, t), f = lerp(d, e, t);
    const n = { x: f.x, y: f.y, hi: straight ? null : d, ho: straight ? null : e };
    if (!straight) { a.ho = q; b.hi = s; }
    pts.splice(i + 1, 0, n); return i + 1;
  }
  function snapped(p, e) {
    if (!e.shiftKey || !pts.length) return p;
    const o = pts[pts.length - 1], r = dist(o, p), step = snap * Math.PI / 180, a = Math.round(Math.atan2(p.y - o.y, p.x - o.x) / step) * step;
    return P(o.x + r * Math.cos(a), o.y + r * Math.sin(a));
  }
  function draw() {
    const r = cv.getBoundingClientRect(), wpx = Math.max(200, Math.round(r.width)), hpx = Math.min(400, Math.round(wpx * VH / VW));
    const { g, w, h } = sizeCanvas(cv, hpx);
    sc = Math.min(w / VW, h / VH); ox = (w - VW * sc) / 2;
    g.fillStyle = css("--bg"); g.fillRect(0, 0, w, h);
    g.save(); g.translate(ox, 0); g.scale(sc, sc);
    g.fillStyle = css("--a-paper"); g.fillRect(0, 0, VW, VH);
    const acc = css("--a-accent");
    g.strokeStyle = "rgba(42,41,39,0.25)"; g.lineWidth = 1; g.beginPath(); g.moveTo(40, 262); g.bezierCurveTo(200, 240, 420, 290, 600, 255); g.stroke();
    if (pts.length) {
      g.strokeStyle = acc; g.lineWidth = 2; g.beginPath(); g.moveTo(pts[0].x, pts[0].y);
      for (let i = 0; i < nseg(); i++) { const c = seg(i); g.bezierCurveTo(c[1].x, c[1].y, c[2].x, c[2].y, c[3].x, c[3].y); }
      g.stroke();
      if (draft && band && ptr && !drag) { const o = pts[pts.length - 1]; g.setLineDash([4, 4]); g.lineWidth = 1; g.beginPath(); g.moveTo(o.x, o.y); g.lineTo(ptr.x, ptr.y); g.stroke(); g.setLineDash([]); }
      if (draft && pts.length >= 3) { g.lineWidth = 1; g.beginPath(); g.arc(pts[0].x, pts[0].y, 14, 0, 7); g.stroke(); }
      g.lineWidth = 1;
      pts.forEach((a, i) => {
        for (const k of ["hi", "ho"]) if (a[k]) { g.beginPath(); g.moveTo(a.x, a.y); g.lineTo(a[k].x, a[k].y); g.stroke(); g.fillStyle = css("--a-paper"); g.beginPath(); g.arc(a[k].x, a[k].y, 4, 0, 7); g.fill(); g.stroke(); }
        const hot = hover && hover.type === "anchor" && hover.i === i;
        g.fillStyle = hot ? acc : css("--a-paper"); g.fillRect(a.x - 4, a.y - 4, 8, 8); g.strokeRect(a.x - 4, a.y - 4, 8, 8);
      });
      if (hover && hover.type === "seg" && !drag) { const q = at(seg(hover.i), hover.t); g.fillStyle = acc; g.beginPath(); g.arc(q.x, q.y, 3.5, 0, 7); g.fill(); }
    }
    g.fillStyle = "rgba(42,41,39,0.75)"; g.font = "12px " + css("--sans");
    g.fillText(said || (draft ? "Drawing: click places a point, drag pulls its arms, the ring or Finish ends it." : mode === "plain" ? "Plain drags: grab a point, an arm or the line itself." : "Key held: no key adds or removes points; hold Cmd (or switch Hold Cmd on) to drag."), 10, VH - 10);
    g.restore();
  }
  const pos = e => { const r = cv.getBoundingClientRect(); return P((e.clientX - r.left - ox) / sc, (e.clientY - r.top) / sc); };
  const key = e => e.metaKey || e.ctrlKey || latch;
  cv.addEventListener("contextmenu", e => e.preventDefault());
  cv.addEventListener("pointerdown", e => {
    e.preventDefault(); cv.focus({ preventScroll: true }); try { cv.setPointerCapture(e.pointerId); } catch (x) {}
    let p = pos(e); said = "";
    if (draft) {
      if (pts.length >= 3 && dist(p, pts[0]) < 14) { closed = true; draft = false; said = "Closed on the ring."; return draw(); }
      p = snapped(p, e); pts.push({ x: p.x, y: p.y, hi: null, ho: null }); drag = { type: "new", i: pts.length - 1 }; return draw();
    }
    const h = hit(p);
    if (!h) { said = "Nothing under the pointer."; return draw(); }
    if (mode === "key" && !key(e)) {
      if (h.type === "seg") { const i = split(h.i, h.t); drag = { type: "anchor", i, last: p }; said = "No key held: a press on the line adds a point."; }
      else if (h.type === "anchor") { const inner = closed || (h.i > 0 && h.i < pts.length - 1); if (inner && pts.length > 2) { pts.splice(h.i, 1); said = "No key held: a press on an inner point removes it."; } else said = "No key held: an end point would continue the line (not in this sketch)."; }
      else said = "No key held: arms need Cmd.";
      return draw();
    }
    drag = { ...h, last: p }; draw();
  });
  cv.addEventListener("pointermove", e => {
    const p = pos(e);
    if (!drag) { ptr = draft ? snapped(p, e) : p; hover = draft ? null : hit(p); cv.style.cursor = hover ? "pointer" : draft ? "crosshair" : "default"; return draw(); }
    if (drag.type === "new") { const a = pts[drag.i]; if (dist(a, p) > 4) { a.ho = cp(p); a.hi = P(2 * a.x - p.x, 2 * a.y - p.y); } return draw(); }
    const dx = p.x - drag.last.x, dy = p.y - drag.last.y; drag.last = p;
    if (drag.type === "anchor") { move(pts[drag.i], dx, dy); said = "Moving a point."; }
    else if (drag.type === "handle") {
      const a = pts[drag.i], other = drag.k === "hi" ? "ho" : "hi"; a[drag.k] = cp(p);
      if (a[other]) { const len = dist(a, a[other]), d = dist(a, p) || 1; a[other] = P(a.x - (p.x - a.x) / d * len, a.y - (p.y - a.y) / d * len); }
      said = "Pulling an arm.";
    } else if (drag.type === "seg") {
      const a = pts[drag.i], b = pts[(drag.i + 1) % pts.length];
      if (!a.ho && !b.hi && !bend) { move(a, dx, dy); move(b, dx, dy); said = "A straight segment: it moves with both its points, it does not bend."; }
      else {
        if (!a.ho) a.ho = P(a.x, a.y); if (!b.hi) b.hi = P(b.x, b.y);
        const t = drag.t, k = 1 / (3 * (1 - t) * (1 - t) * t * (1 - t) + 3 * (1 - t) * t * t * t);
        a.ho.x += dx * (1 - t) * k; a.ho.y += dy * (1 - t) * k; b.hi.x += dx * t * k; b.hi.y += dy * t * k; said = "Bending the line under the pointer.";
      }
    }
    draw();
  });
  const end = () => { if (drag) { drag = null; draw(); } };
  cv.addEventListener("pointerup", end); cv.addEventListener("pointercancel", end);
  cv.addEventListener("keydown", e => {
    if (!draft) return;
    if (e.key === "Enter") { draft = false; if (e.shiftKey && pts.length >= 3) closed = true; said = closed ? "Closed and stored." : "Stored open."; e.preventDefault(); draw(); }
    else if (e.key === "Escape") { reset(); draw(); }
  });
  const hold = btn("Hold Cmd: off", () => { latch = !latch; hold.textContent = "Hold Cmd: " + (latch ? "on" : "off"); hold.classList.toggle("on", latch); });
  box.append(ctlRow([
    picker("editing", [["plain", "plain drags (web pen)"], ["key", "key held (native today)"]], mode, v => { mode = v; said = ""; draw(); }), hold,
    picker("straight line", [["bend", "bends"], ["move", "only moves"]], "bend", v => { bend = v === "bend"; }),
    picker("shift snap", [["15", "15°"], ["45", "45°"]], "15", v => { snap = +v; }),
    picker("rubber band", [["on", "on"], ["off", "off"]], "on", v => { band = v === "on"; draw(); }),
  ]));
  box.append(ctlRow([
    btn("New path", () => { pts = []; closed = false; draft = true; said = ""; draw(); cv.focus({ preventScroll: true }); }),
    btn("Finish", () => { draft = false; said = "Stored open."; draw(); }),
    btn("Reset", () => { reset(); draw(); }),
    btn("Keep this", () => api.keep(`editing ${mode === "plain" ? "plain drags" : "key held"} · straight line ${bend ? "bends" : "only moves"} · shift snap ${snap}° · rubber band ${band ? "on" : "off"}`)),
  ]));
  box.append(el("div", { class: "try" }, "<b>Try:</b> drag the straight first segment by its middle, then the curve, then a point and an arm. Switch editing to key held and do the same again. New path: click a few points (drag one to pull arms, hold Shift for the snap), then close on the ring. Keep this stores the switches as you left them."));
  reset(); draw(); window.addEventListener("resize", draw);
};

/* -------------------------------------------------------------- content */
const dA = (n, v, p) => `<div class="d-above"><span>${n}</span><span class="fld">${v}</span><span class="fs" style="--v:${p}%"></span></div>`;
const dS = (n, v, p, lk) => `<div class="d-side ${lk === undefined ? "" : "lk"}">${lk === undefined ? "" : `<i class="lock ${lk ? "on" : ""}"></i>`}<span>${n}</span><span class="fs" style="--v:${p}%"></span><span class="fld">${v}</span></div>`;
const dV = (n, v) => `<div class="d-val"><span>${n}</span><span class="fld">${v}</span></div>`;
const opt = (label, text, inner) => `<div class="opt"><span class="ol">${label}</span>${inner}<p>${text}</p></div>`;
const MOCK = {
  arrangements: () => arrRow("A", "As built, tidied", "Rail on the left, Layers over the Inspector on the right, as the build stands. A bench takes the whole body. The timeline is a strip under the canvas. The least to relearn; the Inspector keeps half the panel's height for every stack.") +
    arrRow("B", "Split", "Layers on the left beside the rail (hideable), the Inspector full height on the right with separate Source, Effects and Arrange views. A bench replaces the canvas and the Inspector; the layer list stays, with the try as a row in it. Costs sheet width.") +
    arrRow("C", "Canvas first", "One narrow panel: the layer list with each layer's stack as rows under it. Parameters open in a palette beside the selection. A bench is the paper with a floating palette and the tries down the edge. When animating, a dock with keyframe lanes beside parameter names."),
  inspector: () => `<div class="wins">` + [
    win("A · one row open (today)", ARR.A.compose),
    win("B · grouped, two columns", title() + rail(0) + bx("aw-canvas", 3, 5, 75, 91, paper()) + bx("aw-panel", 78, 5, 22, 30, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS.slice(0, 4))) + bx("aw-panel", 78, 35, 22, 61, `<div class="aw-tab"><i class="on">Inspector</i></div><div class="ir"><b>Displace</b><span>on</span></div>` + dials(4, true) + `<div class="ir"><b>Smoothen</b><span>on</span></div>` + dials(2, true) + `<div class="ir"><b>Jitter</b><span>on</span></div>` + dials(4, true)) + status("Fit")),
    win("C · wide panel for the open step", title() + rail(0) + bx("aw-canvas", 3, 5, 75, 91, paper()) + bx("aw-panel", 48, 5, 30, 91, `<div class="aw-tab"><i class="on">Smoothen</i><i>close</i></div>` + dials(8, true) + dials(2)) + bx("aw-panel", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) + bx("aw-panel", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows) + status("Fit")),
    win("D · palette at the selection", title() + rail(0) + bx("aw-canvas", 3, 5, 75, 91, paper() + bx("aw-pal abs", 60, 20, 26, 44, `<div class="ir"><b>Smoothen</b><span>0.5</span></div>` + dials(4))) + bx("aw-panel", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) + bx("aw-panel", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows) + status("Fit")),
  ].join("") + `</div>`,
  labels: () => `<div class="opts3">` +
    opt("A · LABEL ABOVE (TODAY)", "Two lines a dial. Sixteen dials need about 870 points of height.", `<div class="rm">${dA("Complexity", "0.89", 89)}${dA("Drift", "0.58", 50)}${dA("Band", "0.78", 19)}</div>`) +
    opt("B · LABEL BESIDE", "One line a dial: the same sixteen fit in about half the height. Long labels need an ellipsis or a wider column.", `<div class="rm">${dS("Complexity", "0.89", 89)}${dS("Drift", "0.58", 50)}${dS("Band", "0.78", 19)}${dS("Chaos", "0.62", 62)}${dS("Accents", "0.88", 88)}</div>`) +
    opt("C · VALUE ONLY, DRAG THE NUMBER", "Densest. No track to see where a value sits in its range; you drag the number sideways.", `<div class="rm">${dV("Complexity", "0.89")}${dV("Drift", "0.58")}${dV("Band", "0.78")}${dV("Chaos", "0.62")}${dV("Accents", "0.88")}${dV("Bridges", "0.51")}</div>`) + `</div>`,
  grouping: () => `<div class="opts3">` +
    opt("A · ONE FLAT LIST (TODAY)", "Seed, then fifteen dials in the engine's order, with nothing between them.", `<div class="rm">${dS("Complexity", "0.89", 89)}${dS("Drift", "0.58", 50)}${dS("Band", "0.78", 19)}${dS("History", "0.49", 49)}${dS("Density", "1.1", 73)}${dS("Continue", "0.25", 12)}${dS("Cover", "0.35", 35)}</div>`) +
    opt("B · THE WEB BENCH'S GROUPS", "Drawing (seven dials) and Density (the dial, its fill style, and the seven dials under it). A group folds.", `<div class="rm"><div class="grp"><span>Drawing</span><span>7</span></div>${dS("Complexity", "0.89", 89)}${dS("Drift", "0.58", 50)}${dS("Band", "0.78", 19)}<div class="grp"><span>Density</span><span>8</span></div>${dS("Density", "1.1", 73)}<div class="rr l"><span class="sub">Fill</span><span class="pill">hatch</span><span class="pill quiet">echo</span></div>${dS("Continue", "0.25", 12)}</div>`) +
    opt("C · A FEW ON TOP, THE REST UNDER MORE", "The dials you reach for first stay in view; the others open on demand. Which ones are first is yours to say.", `<div class="rm">${dS("Complexity", "0.89", 89)}${dS("Drift", "0.58", 50)}${dS("Density", "1.1", 73)}${dS("Chaos", "0.62", 62)}<div class="grp"><span>More ▸</span><span>11</span></div></div>`) + `</div>`,
  buttons: () => `<div class="opts3">` +
    opt("A · SIX EQUAL PILLS (TODAY)", "Keep, Close, Seed −, Seed +, Surprise and Back share one outline and one weight.", `<div class="rm"><h5>Territory</h5><span class="sub">Keep makes a new layer</span><div class="btns"><span class="pill">Keep as layer</span><span class="pill">Close</span></div><div class="btns"><span class="pill">Seed −</span><span class="pill">Seed +</span><span class="pill">Surprise</span><span class="pill">Back</span></div><div class="rr l"><span>Seed:</span><span class="fld">4032</span></div></div>`) +
    opt("B · KEEP IS THE MAIN ACTION", "One filled button. Close becomes the corner ×. The seed is one row: step, type, roll. Back sits with the tries it steps through.", `<div class="rm"><div class="btns" style="justify-content:space-between"><h5>Territory</h5><span class="icn">×</span></div><div class="btns"><span class="icn">−</span><span class="fld">4032</span><span class="icn">+</span><span class="pill">Surprise</span></div><div class="btns" style="margin-top:6px"><span class="pill main">Keep as layer</span><span class="pill quiet">Back</span></div></div>`) +
    opt("C · KEEP PINNED AT THE COLUMN'S FOOT", "Dials on top, the main action always at the bottom edge of the column, never scrolled away.", `<div class="rm"><div class="btns" style="justify-content:space-between"><h5>Territory</h5><span class="icn">×</span></div><div class="btns"><span class="icn">−</span><span class="fld">4032</span><span class="icn">+</span><span class="pill">Surprise</span></div>${dS("Drift", "0.58", 50)}<span class="sub">… the dials …</span><div class="grp"></div><div class="btns"><span class="pill main">Keep as layer</span><span class="pill quiet">Back</span></div></div>`) + `</div>`,
  locks: () => `<div class="opts3">` +
    opt("A · A LOCKS SECTION (TODAY)", "A folded section under the dials with a box per dial. Locking means scrolling to it.", `<div class="rm">${dS("Drift", "0.58", 50)}${dS("Band", "0.78", 19)}<div class="grp"><span>▸ Locks</span><span>3 locked</span></div></div>`) +
    opt("B · A LOCK ON EACH DIAL", "As the web bench: the lock sits on the row it holds, so Surprise's reach is readable at a glance. Needs a custom row in the framework.", `<div class="rm">${dS("Drift", "0.58", 50, true)}${dS("Band", "0.78", 19, false)}${dS("Chaos", "0.62", 62, false)}${dS("Accents", "0.88", 88, true)}</div>`) + `</div>`,
  strip: () => `<div class="wins">` + [
    win("A · under the paper (today)", ARR.A.bench),
    win("B · a column beside the paper", title("· Territory bench") + bx("aw-stage", 0, 5, 68, 91, `<div class="aw-paper" style="height:88%">${INKBIG}</div>`) + bx("aw-stage", 68, 5, 9, 91, `<div class="tries v"><b class="on" style="width:28px"></b><b style="width:28px"></b><b style="width:28px"></b><b style="width:28px"></b></div>`) + bx("aw-col", 77, 5, 23, 91, benchCol(true)) + status("seed 4032")),
    win("C · at the top of the controls", title("· Territory bench") + bx("aw-stage", 0, 5, 77, 91, `<div class="aw-paper" style="height:88%">${INKBIG}</div>`) + bx("aw-col", 77, 5, 23, 91, `<h6>Territory</h6><div class="pb"><div class="tries"><b class="on"></b><b></b><b></b></div></div><div class="pb"><i class="main">Keep as layer</i><i>Surprise</i></div>` + dials(6)) + status("seed 4032")),
    win("D · hidden until asked", title("· Territory bench") + bx("aw-stage", 0, 5, 77, 91, `<div class="aw-paper" style="height:88%">${INKBIG}</div>`) + bx("aw-col", 77, 5, 23, 91, `<h6>Territory</h6><div class="pb"><i class="main">Keep as layer</i><i>Surprise</i><i>Tries (3)</i></div>` + dials(7)) + status("seed 4032")),
  ].join("") + `</div>`,
  ghost: () => `<div class="wins">` + [
    win("A · the try alone (today)", ARR.A.bench),
    win("B · a switch: the document, faint, under the try", title("· Territory bench") + bx("aw-stage", 0, 5, 77, 91, `<div class="aw-paper"><div class="ghost">${INK}</div>${INKBIG}</div><div class="tries"><b class="on"></b><b></b></div>`) + bx("aw-col", 77, 5, 23, 91, `<h6>Territory</h6><div class="pb"><i class="main">Keep as layer</i><i>Close</i></div><div class="pb"><i>Show document ✓</i></div>` + dials(6)) + status("seed 4032")),
  ].join("") + `</div>`,
  keys: () => `<div class="keys">` + [["V", "Select"], ["P", "Pen"], ["N", "Freehand"], ["U", "Shapes"], ["K", "Knife"], ["G", "Fill"], ["E", "Subtract, in the Shape tool"], ["C", "Close the path being drawn"], ["⌘B", "Open in Bench"], ["⌘L", "Module Library"]].map(([k, t]) => `<div><kbd>${k}</kbd>${t}</div>`).join("") + `</div>`,
  plot: () => wrow("A · The dialog (today)", "A modal box over the window. The canvas behind it does not show the pen, and the editing panels stay on screen behind the box.", [
      win("Before start", ARR.A.compose + `<div class="veil"></div>` + bx("aw-modal", 34, 26, 32, 48, `<b>Plot</b><span>Machine: connected · idle</span><span>Estimate: 14 min · 2 pen lifts</span><span>1. Black · 9 min</span><span>2. Red · 5 min</span><div class="pb" style="padding:2px 0"><i>Start</i><i>Pause</i><i>Resume</i><i>Stop</i></div>`)),
      win("While it runs", ARR.A.compose + `<div class="veil"></div>` + bx("aw-modal", 34, 26, 32, 48, `<b>Plot</b><span>Pass 1 of 2: plotting 38 %</span><span>5 min left · paths 12/40</span><span>Pen at 53.3, 40.0 mm</span><div class="pb" style="padding:2px 0"><i>Start</i><i>Pause</i><i>Resume</i><i>Stop</i></div>`)),
      win("Pen swap", ARR.A.compose + `<div class="veil"></div>` + bx("aw-modal", 34, 26, 32, 48, `<b>Plot</b><span>Pass 1 finished.</span><span>Swap the pen: load Red for pass 2 of 2, then click Start.</span><div class="pb" style="padding:2px 0"><i>Start pass 2</i><i>Stop</i></div>`)),
    ]) +
    wrow("B · A Plot workspace (name to pick)", "Plot takes over the body as a bench does. The drawing is large, what is already drawn is inked, the pen is a dot. The column holds only your list: time left, the next pen, Pause and Stop. Editing controls are gone until it ends.", [
      win("Before start", title("· Plot") + bx("aw-stage", 0, 5, 75, 91, `<div class="aw-paper" style="height:84%">${INK}</div>`) + bx("aw-col", 75, 5, 25, 91, `<h6>Plot</h6><div class="ir">The drawing on the canvas</div><div class="ir">AxiDraw<span>connected</span></div><div class="big">14 min</div><div class="ir">1 · Black<span>9 min</span></div><div class="ir">2 · Red<span>5 min</span></div><div class="pb"><i class="main">Start pass 1</i></div>`) + status("idle")),
      win("While it runs", title("· Plot") + bx("aw-stage", 0, 5, 75, 91, `<div class="aw-paper" style="height:84%"><div class="ghost">${INK}</div><svg viewBox="0 0 100 73" fill="none" stroke="#2A2927" stroke-width="0.9"><path d="M22 20c10-8 22-6 30 2s20 6 26-2M18 40c8 10 20 12 30 4"/></svg><i class="dot" style="left:48%;top:60%"></i></div>`) + bx("aw-col", 75, 5, 25, 91, `<h6>Pass 1 of 2 · Black</h6><div class="big">5:12 left</div><div class="ir">Next pen<span>Red, in 5 min</span></div><div class="ir">Paths<span>12 / 40</span></div><div class="pb"><i>Pause</i><i class="stop">Stop</i></div>`) + status("plotting 38 %")),
      win("Pen swap", title("· Plot") + bx("aw-stage", 0, 5, 75, 91, `<div class="aw-paper" style="height:84%">${INK}</div>`) + bx("aw-col", 75, 5, 25, 91, `<h6>Swap the pen</h6><div class="ir">Load<span style="color:#DC7F9B">Red</span></div><div class="ir">Pass 2 of 2<span>5 min</span></div><div class="pb"><i class="main">Start pass 2</i><i class="stop">Stop</i></div>`) + status("waiting for the pen")),
    ]) +
    wrow("C · A plot bar over the document (name to pick)", "The window stays as it is. A bar under the title carries progress, time left, the next pen, Pause and Stop; the canvas shows the pen. Panels dim while the machine moves, and you can still look around the layers.", [
      win("Before start", ARR.A.compose.replace(`<div class="aw-status">`, bx("aw-bar", 3, 5, 75, 6, `<span>Plot · 14 min · 2 pens</span><span style="flex:1"></span><div class="pb" style="padding:0"><i class="main">Start pass 1</i></div>`) + `<div class="aw-status">`)),
      win("While it runs", title() + rail(0, "dim") + bx("aw-canvas", 3, 5, 75, 91, `<div class="aw-paper"><div class="ghost">${INK}</div><svg viewBox="0 0 100 73" fill="none" stroke="#2A2927" stroke-width="0.9"><path d="M22 20c10-8 22-6 30 2s20 6 26-2M18 40c8 10 20 12 30 4"/></svg><i class="dot" style="left:48%;top:60%"></i></div>`) + bx("aw-bar", 3, 5, 75, 6, `<span>Black</span><div class="pg"></div><span>5:12 left · next Red</span><div class="pb" style="padding:0"><i>Pause</i><i class="stop">Stop</i></div>`) + bx("aw-panel dim", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) + bx("aw-panel dim", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows) + status("plotting 38 %")),
      win("Pen swap", title() + rail(0, "dim") + bx("aw-canvas", 3, 5, 75, 91, paper(false)) + bx("aw-bar", 3, 5, 75, 6, `<span>Swap the pen: load Red</span><span style="flex:1"></span><div class="pb" style="padding:0"><i class="main">Start pass 2</i><i class="stop">Stop</i></div>`) + bx("aw-panel dim", 78, 5, 22, 41, `<div class="aw-tab"><i class="on">Layers</i></div>` + rows(LAYERS)) + bx("aw-panel dim", 78, 46, 22, 50, `<div class="aw-tab"><i class="on">Inspector</i></div>` + insRows) + status("waiting for the pen")),
    ]),
};

const Q = (text, cite) => `<blockquote>${text}<cite>${cite}</cite></blockquote>`;
const TABS = {
  W: { label: "Window shape", intro:
    `<div class="card"><span class="caps">Your words</span>${Q("super raw, doesnt really work", "2026-11-19, on first trying the native app")}${Q("but im digging this project", "2026-11-19")}${Q("theres a huge difference in feel between the web version an a native app", "2026-11-19")}${Q("i want a full app", "2026-11-22")}${Q("during the next wave i wonder if its a good idea to run some of the ui design decisions", "2026-11-22, proposing this review")}</div>
     <div class="card"><span class="caps">Recorded, not a quote</span><ul><li>2026-11-02, sidebar round: you picked the split workspace (layers left, properties right), provisionally, and separate inspector views (Source, Effects, Arrange).</li><li>2026-11-20: you asked for a pause to rethink the layout before more panels, because the web app's problem of many parameters in a small area was coming back in the native inspector.</li><li>2026-11-20, layout page: the bottom bar and the workspace switcher were left unmarked. The switcher returns in W3 because something changed: there are now real takeovers (bench, Sheets) reachable only through menus.</li></ul></div>
     <div class="card"><span class="caps">Already decided, no pick needed</span><ul><li>A stack reads as a list, not a chain.</li><li>The timeline is on screen only while animating.</li><li>Trays live in the plot workspace, the side panel or their own window, never in a bottom zone.</li><li>Every panel built in the last two days is a first placement. Nothing was rearranged; that is what this tab is for.</li></ul></div>` },
  J: { label: "Inspector and bench", intro:
    `<div class="card"><span class="caps">Your words</span>${Q("the ui looks a bit off though (bench)", "2026-11-22, on the bench")}${Q("kinda doesnt make sense that every little change gets saved down below as a thumbnail.", "2026-11-22")}${Q("also mssing the masurement devices in the plot", "2026-11-22")}${Q("how do i open the bench when its no longer opening, just creating layers?", "2026-11-22")}</div>
     <div class="card"><span class="caps">Recorded, not a quote</span><ul><li>2026-11-20: the pause you asked for was about this tab's subject, many parameters (stacked effects) in a small area.</li><li>2026-11-20, layout page: you liked the stack as one-line rows with one step open at a time, and parameters on the canvas (a palette for the selected step, handles on the drawing for spatial ones).</li><li>2026-11-02: you said yes to a wider effect editor, with reaching the effect without menu diving as the real problem.</li></ul></div>
     <div class="card"><span class="caps">Already decided, no pick needed</span><ul><li>A dial edit updates the current try; only a jump (Surprise, a seed step, another study) adds a thumbnail.</li><li>The measuring devices are in the Gesture Studies bench.</li><li>Choosing a generator that has a bench always opens the bench.</li><li>Sliders in a bench all use one layout now, and the status bar reads Fit there.</li></ul></div>` },
  Q: { label: "Tools and pen feel", intro:
    `<div class="card"><span class="caps">Your words</span>${Q("the spline lines on pen tool shouldnt be white.", "2026-11-22, on the pen")}${Q("make it easier to close pen paths (maybe this is why the effect didnt work), and new layer should make it easier to create a layer where one can draw or make shapes or whatever.", "2026-11-22")}</div>
     <div class="card"><span class="caps">Already decided, no pick needed</span><ul><li>Pen handles and lines are drawn in the accent colour.</li><li>A close ring around the first point; C or Shift+Enter closes from anywhere; Closed and Filled boxes per path; a Close paths button where a fill finds nothing to fill.</li><li>Pen, Freehand and Shape entries sit at the top of New Layer and hand you the tool.</li></ul></div>
     <div class="card"><span class="caps">Where these questions come from</span><p>The native pen is built on the Craft library's pen, which follows Photoshop. Your web pen behaves differently in a dozen places. The ones that change how the hand feels are on this tab; the sketch under Q1 lets you try the two biggest.</p></div>` },
  Z: { label: "Dialogs and plotting", intro:
    `<div class="card"><span class="caps">Your words</span>${Q("i want a full app", "2026-11-22")}</div>
     <div class="card"><span class="caps">Recorded, not a quote</span><ul><li>2026-11-20, layout page: while plotting, always visible are the drawing with the pen position, the time left, the next pen change and a stop button. The tray only when the project uses trays. Editing controls can go away.</li></ul></div>
     <div class="card"><span class="caps">Already decided, no pick needed</span><ul><li>Plot plots what the canvas shows: the frame, the live sheet or the tray sheet on screen.</li><li>Several pens run as a queue of passes with a pen swap between them.</li><li>Nothing here was run on the real machine. Everything in the pictures is the simulator.</li></ul></div>
     <div class="card"><span class="caps">What the Plot dialog does today</span><ul><li>Every pass is sent with its own pen, so it uses that pen's heights, also for a one-pen drawing (Z9).</li><li>It does not connect the machine; it tells you to do that in the web app (Z10).</li><li>Opened with no engine on port 2942, it starts one, and that engine connects to the machine by itself (Z11).</li><li>Stop does not send the carriage home (Z12).</li></ul></div>` },
};

const ITEMS = [
  /* ============================================================ W */
  { section: "Three whole windows", tab: "W", text: "The same three moments in each: composing with a layer selected, a bench open, animating. Drawn at one scale in the app's own greys. These are arrangements, not finished screens." },
  { h: "W1", tab: "W", t: "Which window", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "arrangements",
    pitch: "Where layers, the inspector, the rail, the timeline and the tries live, and what a takeover replaces.",
    notes: [["A", "Costs nothing new. The inspector stays short, which is the problem you paused for."], ["B", "Your pick of 2026-11-02, now with native room. The bench column lands where the inspector was, so the right side is always where parameters are."], ["C", "The most paper. Everything depends on the palette feeling right, and it hides parameters until something is selected."]] },
  { section: "Where each piece lives", tab: "W", text: "These hold whichever window you pick above." },
  { h: "W2", tab: "W", t: "What a takeover replaces", opts: ["A", "B", "C"], lean: "B", pitch: "Today a bench or Sheets replaces the whole body: canvas, rail, Layers and Inspector all go.",
    notes: [["A · the whole body (today)", "The bench is a separate place. Nothing of the document is in view."], ["B · the canvas and the inspector", "The layer list stays, so you see what the try will join and can leave by clicking a layer."], ["C · the canvas only", "Layers and Inspector stay; the bench's dials would have to share the inspector's space."]] },
  { h: "W3", tab: "W", t: "Moving between workspaces", opts: ["A", "B", "C"], lean: "B", pitch: "A bench opens from New Layer or Cmd+B; Sheets from File > Sheets. Nothing on screen says these places exist or which one you are in.",
    notes: [["A · menus and keys only (today)", "No room spent. You have to know they are there."], ["B · a switcher in the title bar", "Compose · Bench · Sheets · Plot as four words at the window's top; the lit one is where you are."], ["C · tabs above the canvas", "The same four as a tab row at the canvas's top edge, taking a row of height."]] },
  { h: "W4", tab: "W", t: "The timeline, when animating", opts: ["A", "B", "C"], lean: "A", img: { src: S("54-anim-chain"), alt: "The timeline bar under the canvas with keys A, B and C", marks: [mk(30, 822, 1)] }, wide: true,
    pitch: "Built as a two-row strip under the canvas, there only while something animates.",
    notes: [["A · a strip under the canvas (today)", `${M(1)} 62 points off the canvas's foot; nothing else moves.`], ["B · a dock with keyframe lanes", "Taller, with a lane per animated parameter beside its name: the idea you were open to on 2026-11-20. Worth it once there are several keys per layer."], ["C · a panel tab beside Layers", "No canvas height lost; the track becomes short and the keys sit far from the drawing."]] },
  { h: "W5", tab: "W", t: "Where the tray lives", opts: ["A", "B", "C"], multi: true, lean: "A", pitch: "Today the tray of frozen sheets is the lower half of the Sheets workspace's column. Several can stand.",
    notes: [["A · inside Sheets only (today)", "The tray is a plotting matter and stays out of the composing window."], ["B · a tab beside Layers", "Tray sheets in reach while composing; one more tab in the panel."], ["C · its own window", "Stays open beside the main window, for a second screen."]] },
  { section: "What I found in the current window", tab: "W", text: "Numbers point at the picture. Click a picture to see it at full size. Say TRUE if it bothers you too, NO if it does not." },
  { h: "W6", tab: "W", t: "The zoom field reads 536 % when the paper just fits", wide: true,
    img: { src: S("04-effect-open"), alt: "The main window: tool rail, canvas, Layers with an effect stack, Inspector with Smoothen open", marks: [mk(84, 862, 1), mk(1196, 425, 2), mk(796, 15, 3), mk(1126, 170, 4), mk(1100, 690, 5)] }, opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(1)} The field counts device pixels per millimetre, so fit on this screen is 536 %. The choice behind it: should 100 % mean the paper at its real size on your screen?` },
  { h: "W7", tab: "W", t: "The Layers footer shows Photoshop buttons that do nothing here", opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(2)} in the picture above: link, style, mask and adjustment sit beside the three that work (group, new layer, delete). Removing them needs a change in the framework, so this is groundwork, not a quick fix.` },
  { h: "W8", tab: "W", t: "The title bar never says where you are", opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(3)} It shows the document's name and the unsaved mark. With a bench or Sheets open it reads the same, as in the bench pictures on the next tab.` },
  { h: "W9", tab: "W", t: "An effect stack is on screen twice", opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(4)} The Layers panel opens a layer into Effects with a row per step. ${M(5)} The Inspector lists the same steps again as its rows. Two lists, two places to switch a step off.` },
  { h: "W10", tab: "W", t: "Number fields are cut off at the panel's right edge", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("73-plot-swap-pen"), alt: "The Inspector behind the Plot dialog: the Width and Height fields are clipped", marks: [mk(1306, 660, 1)] },
    pitch: `${M(1)} Width and Height show only a sliver of their fields here, and in the benches the value boxes run under the scrollbar.` },
  { h: "W11", tab: "W", t: "The paper stands portrait in the document and lies landscape in a bench", opts: ["TRUE", "PARTLY", "NO"],
    pitch: "In these pictures the same 300 × 218 mm bed is drawn upright in the main window and on its side in every bench. If the document's view was simply rotated for the check, say NO." },
  { h: "W12", tab: "W", t: "What else is wrong with the window as it stands?", answer: false, pitch: "Anything the pictures do not show: how it feels to resize, what you reach for and cannot find." },

  /* ============================================================ J */
  { section: "The inspector: many parameters, small area", tab: "J" },
  { h: "J1", tab: "J", t: "Where a step's parameters open", opts: ["A", "B", "C", "D"], lean: "D", wide: true, mock: "inspector",
    pitch: "The stack stays a list of one-line rows in all four. The question is where the open step's controls go.",
    notes: [["A · in the list, one row open (today)", "Simple. A step with twelve controls pushes the rest of the stack out of sight."], ["B · every step open, compact", "Two controls a line, all steps visible. Dense; reads like the web sidebar again."], ["C · a wide panel beside the inspector", "The open step slides out over the canvas's edge with room for two columns. Covers drawing while open."], ["D · a palette at the selection", "The step's controls float beside the selected layer; the list stays short. What you liked on 2026-11-20."]] },
  { h: "J2", tab: "J", t: "A dial: label above or beside", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "labels",
    pitch: "For the inspector and the benches alike. Today every slider takes two lines.",
    notes: [["What it changes", "B halves the height of any list of dials. It is the cheapest answer to many parameters in a small area, and it can stand with any pick in J1."]] },
  { section: "The bench: what I found", tab: "J", text: "Yours to confirm or reject. Click a picture to see it at full size." },
  { h: "J3", tab: "J", t: "Territory is sixteen controls in one flat list", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("35-bench-territory-surprise"), alt: "The Territory bench: the drawing, two tries under it, and the column of dials", marks: [mk(1080, 420, 1), mk(1080, 116, 2), mk(250, 716, 3), mk(1372, 165, 4)] },
    pitch: `${M(1)} Seed and fifteen dials run down the column with nothing to group them; four are below the fold at this window size.` },
  { h: "J4", tab: "J", t: "Six identical buttons, no main action", opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(2)} in the picture above: Keep as layer, Close, Seed −, Seed +, Surprise and Back are the same pill. The one that matters, Keep, looks like the others.` },
  { h: "J5", tab: "J", t: "The strip of tries floats at the bottom left", opts: ["TRUE", "PARTLY", "NO"],
    pitch: `${M(3)} Two thumbnails under a dim label, away from Back and Surprise, which are what fill it. The paper gives up height for it.` },
  { h: "J6", tab: "J", t: "Labels with colons read like a settings form", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("40-bench-gesture-measure"), alt: "The Gesture Studies bench with the Pen's flight measuring device on", marks: [mk(1086, 264, 1), mk(1086, 437, 2)] },
    pitch: `${M(1)} "Study:", "First machine:", "Chart:", "Seed:" are right-aligned with colons, while sliders put their label above. Two label styles in one column. ${M(2)} The measuring devices are a folded Measure section under the study's controls.` },
  { section: "The bench: choices", tab: "J" },
  { h: "J7", tab: "J", t: "How the dials are grouped", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "grouping",
    pitch: "The web Territory bench has two groups: Drawing, and Density with its fill style and the dials that only matter once Density is up.",
    notes: [["For the other benches", "The generic bench gets its dials from a generator's schema, which has no groups. B there means adding group names to the modules, one by one."]] },
  { h: "J8", tab: "J", t: "The buttons at the top of a bench", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "buttons", pitch: "Keep is why the bench exists. The first cut had it at the bottom under fifteen lock boxes, which is why it moved to the top." },
  { h: "J9", tab: "J", t: "Locks", opts: ["A", "B"], lean: "B", wide: true, mock: "locks", pitch: "A locked dial is left alone by Surprise." },
  { h: "J10", tab: "J", t: "Where the tries sit", opts: ["A", "B", "C", "D"], lean: "B", wide: true, mock: "strip",
    pitch: "The window is wider than the paper, so the stage has spare width and no spare height.",
    notes: [["A", "As built."], ["B", "Uses the spare width; the paper grows taller. Tries sit between the drawing and the buttons that make them."], ["C", "Next to Surprise and Back. Takes a row from the dials."], ["D", "A button with a count. The paper gets everything; the history is one click away."]] },
  { h: "J11", tab: "J", t: "Should a bench show the document behind the try", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "ghost",
    pitch: "Recorded from the 2026-11-02 round, not a quote: you sometimes want to see generations on top of the work. A bench today shows the try alone.",
    notes: [["A · never (today)", "The bench stays a clean sheet."], ["B · a switch", "Show document draws the kept layers faintly under the try, where Keep would put it."], ["C · always", "No switch; the document is always there, faint."]] },
  { h: "J12", tab: "J", t: "Keep on a layer you reopened", opts: ["A", "B"], lean: "B", pitch: "Cmd+B on a kept layer reopens it in its bench. Keep then makes a second layer; the first stays as it was.",
    notes: [["A · always a new layer (today)", "As the web bench. Nothing is ever overwritten; old tries pile up as layers."], ["B · Update is the main button, Keep as new beside it", "Reopening means changing that layer. One undo step either way. The Synthesis bench already offers Replace group this way."]] },
  { h: "J13", tab: "J", t: "The other benches, for reference", wide: true, opts: ["FINE", "SAME FIXES", "OWN PASS"], multi: false,
    img: [{ src: S("62-bench-generic-flowfield"), alt: "The generic bench on Flow field" }, { src: S("66-bench-magnetic-dragged"), alt: "The Magnetic field bench with two bar magnets" }, { src: S("69-bench-synthesis-kept"), alt: "The Synthesis bench with one score layer" }],
    pitch: "The generic bench (Flow field), Magnetic field and Synthesis share the shell above. Do the picks on this tab carry over to them, or do the two instruments need their own look?",
    notes: [["FINE", "They are good enough as they are."], ["SAME FIXES", "Apply this tab's picks to all of them."], ["OWN PASS", "Magnetic and Synthesis are instruments and deserve their own round. Say what bothers you."]] },
  { h: "J14", tab: "J", t: "What still looks off in the bench?", answer: false, pitch: "You said it looks a bit off. If the findings above missed what you meant, say it here in your own words." },

  /* ============================================================ Q */
  { section: "The pen: try it", tab: "Q" },
  { h: "Q1", tab: "Q", t: "Editing a path: plain drags or a key held", sketch: "pen", wide: true, opts: ["PLAIN DRAGS", "KEY HELD", "BOTH, A SETTING"], lean: "PLAIN DRAGS",
    pitch: "Your web pen moves points, arms and lines with a plain drag. The native pen, following Photoshop, needs Cmd held to drag; with no key a press on the line adds a point and a press on a point removes it. The sketch is a rough browser stand-in: judge the gesture, not the look.",
    notes: [["Plain drags", "Nothing to hold. Adding a point needs its own gesture (a double click, or a key)."], ["Key held", "Adding and removing points is one press. Every edit of an existing path means a held key."], ["What it takes", "Plain drags means writing the editing gestures over the Craft pen instead of using its table, about the size of the close-ring work."]] },
  { h: "Q2", tab: "Q", t: "Bending a straight segment", opts: ["A", "B"], lean: "B", wide: true, img: { src: S("22-pen-bent"), alt: "A pen path in the native app after its curved segment was bent: a tight hook at the third point", marks: [mk(350, 716, 1)] }, pitch: "The picture is the real pen after the check bent a curved segment: ${M(1)} the bend made a tight hook at one point. ".replace("${M(1)}", M(1)) + "Set straight line to only moves in the sketch above and drag the first segment; then set it to bends.",
    notes: [["A · it only moves (today)", "A straight segment travels with both its points. To curve it you pull arms out of a point with Option."], ["B · any segment bends", "As your web pen: drag the middle of a straight line and it grows arms."]] },
  { section: "The pen: quick choices", tab: "Q" },
  { h: "Q3", tab: "Q", t: "Shift snaps the angle to", opts: ["45°", "15°"], lean: "15°", pitch: "The native pen snaps to 45° steps, your web pen to 15°. The native knife already snaps to 15°. Try both in the sketch: New path, then hold Shift." },
  { h: "Q4", tab: "Q", t: "A rubber band from the last point to the pointer", opts: ["YES", "NO"], lean: "YES", pitch: "The web pen shows where the next segment would go; the native pen shows nothing until you click. Switch it in the sketch." },
  { h: "Q5", tab: "Q", t: "Points outside the bed", opts: ["A", "B"], lean: "B", pitch: "The plotter cannot reach past the bed.",
    notes: [["A · not clamped while placing (today)", "A point can be put off the paper; the engine only stops it a whole bed-size away."], ["B · clamped to the bed", "As the web pen and as the native Shape tool already do. A point stops at the edge."]] },
  { h: "Q6", tab: "Q", t: "Corner or smooth point", opts: ["A", "B", "C"], lean: "C", pitch: "Turning a smooth point into a corner and back.",
    notes: [["A · Option-click, Option-drag (today)", "Photoshop's Convert Point."], ["B · double click", "As the web pen."], ["C · both", "Double click flips it; Option still works for hands that know it."]] },
  { h: "Q7", tab: "Q", t: "After a path is finished", opts: ["A", "B"], lean: "A", pitch: "What the tool does when you press Enter or close a path.",
    notes: [["A · back to Select, unless Repeat is on (today)", "One path, then you are editing the document again."], ["B · stay in the Pen", "The next click starts another path; Escape or V leaves."]] },
  { section: "The rail", tab: "Q" },
  { h: "Q8", tab: "Q", t: "Repeat and Subtract look like two more tools", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("19-pen-draft"), alt: "The main window with the Pen active and a draft path", marks: [mk(52, 51, 1), mk(52, 82, 2), mk(52, 113, 3), mk(52, 144, 4), mk(52, 176, 5), mk(52, 208, 6), mk(52, 236, 7), mk(52, 263, 8), mk(300, 57, 9)] },
    pitch: `${M(1)} Select ${M(2)} Pen ${M(3)} Freehand ${M(4)} Shapes, with a flyout behind a small corner dot ${M(5)} Knife ${M(6)} Fill. Then ${M(7)} a pin that stands for Repeat and ${M(8)} a dash that stands for Subtract: two switches drawn as if they were tools seven and eight. ${M(9)} The tool's options float in a strip over the canvas.` },
  { h: "Q9", tab: "Q", t: "Where Repeat and Subtract go", opts: ["A", "B", "C"], lean: "B", pitch: "Repeat keeps a drawing tool active after each shape or path. Subtract makes the Shape tool cut instead of add.",
    notes: [["A · in the rail under the tools (today)", "Always visible, and easy to mistake for tools."], ["B · in the options strip of the tool they change", "Repeat shows with Pen, Freehand, Shapes and Knife; Subtract only with Shapes. Words, not icons."], ["C · at the rail's foot, set apart", "Still icons, below a divider, with a drawn state when on."]] },
  { h: "Q10", tab: "Q", t: "Choosing the shape", opts: ["A", "B", "C"], multi: true, lean: "B", pitch: "Rectangle, ellipse or line. Several can stand.",
    notes: [["A · a flyout on the rail button (today)", "Press and hold, Photoshop's way. The corner dot is the only hint."], ["B · in the options strip", "The kinds as a row of words when the Shape tool is active."], ["C · the R, O and L keys again", "As the web app: with the Shape tool active, a letter picks the kind."]] },
  { h: "Q11", tab: "Q", t: "The options strip covers the top of the paper", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("58-fill-hover"), alt: "The Fill tool: its options strip lies across the paper's top edge", marks: [mk(540, 88, 1)] },
    pitch: `${M(1)} With Fill active the strip is 890 points wide and lies over the paper's top edge. It floats because a bar that pushed the canvas down made the canvas jump at every tool change. A bar that is always there, for every tool, would not jump.` },
  { h: "Q12", tab: "Q", t: "The knife", opts: ["A", "B"], lean: "A", pitch: "In the web app the knife is one of the Pen's modes; here it is a tool with its own button and key.",
    notes: [["A · its own tool (today)", "One key (K) from anywhere. It does not show the points of the layer it cuts."], ["B · a Pen mode", "Beside Bézier and Curvature in the Pen's options; the layer's points stay visible while cutting."]] },
  { h: "Q13", tab: "Q", t: "Tool keys", opts: ["KEEP", "CHANGE"], lean: "KEEP", mock: "keys", wide: true, pitch: "The web app has no tool keys; these are new. Most are Photoshop's letters. If one is wrong for your hand, press CHANGE and name it in the notes." },

  /* ============================================================ Z */
  { section: "Dialog, panel tab or workspace", tab: "Z", text: "Each of these was built as a first placement. A dialog blocks the window and has no undo while open; a panel tab sits beside Layers; a workspace takes over the body as a bench does." },
  { h: "Z1", tab: "Z", t: "Pens", opts: ["DIALOG", "PANEL TAB", "WORKSPACE"], lean: "DIALOG", wide: true,
    img: { src: S("42-pens-editor"), alt: "The Pens dialog: four pens and the selected pen's fields", marks: [mk(462, 237, 1)] },
    pitch: `The machine's pen library, shared by every document. ${M(1)} It opens on a file path and two lines about how saving works, which is information for me more than for you.`,
    notes: [["Why a dialog", "You edit pens rarely, and they are not part of the document. Assigning a pen to a layer already happens in the Inspector."]] },
  { h: "Z2", tab: "Z", t: "Versions", opts: ["DIALOG", "PANEL TAB", "WORKSPACE"], lean: "PANEL TAB", wide: true,
    img: { src: S("61-versions-dialog"), alt: "The Versions dialog with one named version" },
    pitch: "Named versions you keep, and a dated list the app thins by itself.",
    notes: [["Why a tab", "A list you glance at and restore from, like a history. As a tab beside Layers, Cmd+Z works while it is open, which a dialog forbids."]] },
  { h: "Z3", tab: "Z", t: "Module Library", opts: ["DIALOG", "PANEL TAB", "ONE CATALOGUE"], lean: "ONE CATALOGUE", wide: true,
    img: [{ src: S("48-library-dialog"), alt: "The Module Library dialog: a list of generators and the detail of Polygon / star" }, { src: S("11-module-browser"), alt: "The New Layer browser: a plain list of generators" }],
    pitch: "Two pictures: the Library (stars, ratings, tags, presets) and New Layer (a plain list). Both list the same generators.",
    notes: [["DIALOG", "As built, two separate browsers."], ["PANEL TAB", "The library as a tab beside Layers; New Layer stays a separate list."], ["ONE CATALOGUE", "New Layer becomes the library: one browser with pictures, stars and presets, opened by the same button and key. Recorded from 2026-11-02, not a quote: you said yes to one catalogue behind a visual browser and a fast keyboard route."]] },
  { h: "Z4", tab: "Z", t: "Gallery", opts: ["DIALOG", "PANEL TAB", "STRIP"], lean: "PANEL TAB", wide: true,
    img: [{ src: S("49-gallery-grid"), alt: "The Gallery dialog with two saved pieces" }, { src: S("50-gallery-preview"), alt: "A gallery piece previewed on the canvas in blue, with a small preview panel" }],
    pitch: "Saved line pieces from any project. The second picture is its preview on the canvas, with the dialog shrunk to a corner panel.",
    notes: [["Why a tab", "Previewing on the canvas is the point, and a dialog has to get out of its own way to allow it. A tab never covers the paper."], ["STRIP", "A row of pieces along the canvas's foot. You ruled the bottom zone out for trays; say if a gallery is different."]] },
  { h: "Z5", tab: "Z", t: "Sheets", opts: ["WORKSPACE", "PANEL TAB", "OWN WINDOW"], lean: "WORKSPACE", wide: true,
    img: { src: S("80-sheets-tray"), alt: "The Sheets workspace showing a frozen tray sheet of four frames", marks: [mk(1060, 660, 1), mk(215, 52, 2)] },
    pitch: `Flip-book pages and the tray of frozen sheets, built as a takeover. ${M(2)} The line at the top says what is showing, which is also what Plot would plot. ${M(1)} The column holds some twenty buttons of equal weight.`,
    notes: [["Follow-up", "If it stays a workspace, its column gets the same treatment as the bench's: a main action, groups, fewer pills. Say in the notes if that is wanted."]] },
  { section: "While a plot runs", tab: "Z" },
  { h: "Z6", tab: "Z", t: "The Plot dialog is a column of text of one weight", opts: ["TRUE", "PARTLY", "NO"], wide: true,
    img: { src: S("72-plot-pass-1"), alt: "The Plot dialog during pass 1: eleven lines of text and five buttons", marks: [mk(498, 497, 1), mk(498, 545, 2), mk(498, 332, 3)] },
    pitch: `${M(1)} The line that matters while it runs ("plotting 19 % · 2 s left") is the ninth of eleven, in the same type as ${M(3)} the engine's address. ${M(2)} Start, Pause, Resume, Stop and Estimate again are five equal pills; Stop is not set apart.` },
  { h: "Z7", tab: "Z", t: "What the window shows while it plots", opts: ["A", "B", "C"], lean: "B", wide: true, mock: "plot",
    pitch: "Your list: the drawing with the pen position, the time left, the next pen, a stop button. Three moments each: before start, running, the pen swap.",
    notes: [["A", "Built and checked on the simulator. None of your list is on the canvas."], ["B", "Your list and nothing else. Matches your note that editing controls can go away."], ["C", "Least new to build on top of today's window; the bar must fit everything in one line."]] },
  { h: "Z8", tab: "Z", t: "The pen swap", wide: true, opts: ["FINE", "NEEDS MORE"], img: { src: S("73-plot-swap-pen"), alt: "The Plot dialog between passes, asking for the next pen" },
    pitch: "Between passes the dialog asks for the next pen by name and colour code, and Start becomes Start pass 2. Is a line of text enough at the moment you are standing at the machine with a pen in your hand?",
    notes: [["NEEDS MORE", "For example the pen's colour as a large swatch, a sound, or the window coming to the front. Say which in the notes."]] },
  { section: "Four facts about plotting from this app", tab: "Z", text: "Each is how it works today. None was tried on the real machine." },
  { h: "Z9", tab: "Z", t: "A one-pen drawing uses that pen's heights", opts: ["KEEP", "AS THE WEB APP"], lean: "KEEP",
    pitch: "Here every pass is sent with its pen, so the pen's own down and up heights apply, also when there is only one pen. The web app sends a one-pen drawing without a pen, so no pen heights apply. The same drawing can therefore plot at different heights from the two apps." },
  { h: "Z10", tab: "Z", t: "Connecting the machine", opts: ["A", "B"], lean: "B", pitch: "The dialog does not connect the AxiDraw and has no choice of backend. It says to connect in the web app's Machine panel.",
    notes: [["A · leave it to the web app (today)", "One place owns the machine. The native app cannot plot without the web app open once."], ["B · connect from the plot surface", "A Connect button and the backend choice (this Mac, the Pi, the simulator) where you plot. Part of a full app."]] },
  { h: "Z11", tab: "Z", t: "Opening Plot starts an engine that connects by itself", opts: ["A", "B"], lean: "B", pitch: "With nothing answering on port 2942, opening the dialog starts the Python engine, and that engine connects to the machine on its own, as AxiBridge.app does.",
    notes: [["A · fine as it is", "Opening Plot means you want to plot."], ["B · say so and ask first", "The dialog shows that no engine is running and offers to start one; connecting is a second, visible step (Z10)."]] },
  { h: "Z12", tab: "Z", t: "Stop", opts: ["A", "B", "C"], lean: "B", pitch: "Stop halts the job and leaves the carriage where it is, to avoid extra motion. A stopped job starts over from pass 1.",
    notes: [["A · stay where it stopped (today)", "Nothing moves after Stop. You bring the carriage home yourself before the next plot."], ["B · Stop, and a separate Home button after", "Stop still moves nothing. Once stopped, a Return home button appears."], ["C · always go home", "One press, but the pen crosses the sheet after an emergency."]] },
  { h: "Z13", tab: "Z", t: "What else do you need to see or do while it plots?", answer: false, pitch: "Anything not on your list of 2026-11-20." },
];
