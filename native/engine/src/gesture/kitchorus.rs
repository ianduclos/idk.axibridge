//! The kit's call-and-response voices (research commit c712045): the `dev_chorus` arranger
//! (`kit/dev_chorus.py`: N voices on one surface or in rows, each answering the earlier ones by
//! re-deciding its prosody stresses), the `restate` renderer (`kit/prosody_renderers.py`: mass by
//! restatement, optionally bound) and the `dev_beads` renderer (`kit/dev_beads.py`: weight as round
//! beads, clusters, pools, strings or knots on the stresses; the line wire, nib or a ghost).

use serde_json::{Map, Value};

use crate::geom::poly::{self, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ctx, Ink, Mark, Part, Tag};
use super::kitpros::{self, answer_mark, clip, Answer, Heard};
use super::kitswell::{arcl, argmax, bead_diameter, bead_emphasis, buf, runs, runs_min};
use super::npmath::{self, interp, linspace};
use super::nprandom::Rng;
use super::regime;

const TAU: f64 = 2.0 * std::f64::consts::PI;

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn s<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap()
}

fn cos(x: f64) -> f64 {
    regime::libm_cos(x)
}

fn sin(x: f64) -> f64 {
    regime::libm_sin(x)
}

fn ink(points: Vec<Pt>, pen: f64, closed: bool, filled: bool) -> Ink {
    Ink { points, closed, filled, pen, part: 0, role: None, name: None }
}

// ---------------------------------------------------------------------------
// dev_chorus
// ---------------------------------------------------------------------------

/// `dev_chorus.FLEXOKI`: the 600 accents and black.
pub const FLEXOKI: [(&str, &str); 9] = [("black", "#100F0F"), ("red", "#AF3029"), ("orange", "#BC5215"),
    ("yellow", "#AD8301"), ("green", "#66800B"), ("cyan", "#24837B"), ("blue", "#205EA6"), ("purple", "#5E409D"),
    ("magenta", "#A02F6F")];

/// `parse_inks(spec)`.
pub fn parse_inks(spec: &str) -> Result<Vec<String>, String> {
    let names: Vec<String> = spec.split(',').map(str::trim).filter(|x| !x.is_empty()).map(str::to_string).collect();
    let bad: Vec<&String> = names.iter().filter(|x| !FLEXOKI.iter().any(|(k, _)| k == x)).collect();
    if !bad.is_empty() {
        let mut all: Vec<&str> = FLEXOKI.iter().map(|(k, _)| *k).collect();
        all.sort();
        return Err(format!("dev_chorus: unknown ink(s) {bad:?}; choose from {all:?}"));
    }
    Ok(if names.is_empty() { vec!["black".into()] } else { names })
}

pub fn flexoki(name: &str) -> &'static str {
    FLEXOKI.iter().find(|(k, _)| *k == name).map(|(_, v)| *v).unwrap_or("#100F0F")
}

/// The arranger `dev_chorus`.
pub fn dev_chorus(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    parse_inks(s(a, "inks"))?;
    let parts: &[Part] = match a.get("voices").and_then(Value::as_i64) {
        Some(v) => &parts[..(v as usize).min(parts.len())],
        None => parts,
    };
    let [x0, y0, w, h] = ctx.box_;
    let n = parts.len();
    let mut placed: Vec<Vec<Mark>> = Vec::new();
    for (i, p) in parts.iter().enumerate() {
        let bx = if s(a, "layout") == "single" { ctx.box_ } else { [x0, y0 + i as f64 * h / n as f64, w, h / n as f64] };
        placed.push(p.run(bx)?);
    }
    let answer_to = s(a, "answer_to");
    if answer_to != "none" {
        let ans = Answer { listen_by: s(a, "listen_by").into(), radius: f(a, "radius"), answer: f(a, "answer"),
                           delay: f(a, "delay"), window: f(a, "window") };
        for i in 1..n {
            let src: Vec<usize> = match answer_to {
                "previous" => vec![i - 1],
                "all" => (0..i).collect(),
                _ => vec![0],
            };
            let lead: Vec<Heard> = src.iter().flat_map(|&j| placed[j].iter().map(Heard::of)).collect();
            let mine = std::mem::take(&mut placed[i]);
            placed[i] = mine.into_iter().map(|m| if m.prosody.is_some() { answer_mark(m, &lead, &ans) } else { m }).collect();
        }
    }
    Ok(placed.into_iter().flatten().collect())
}

// ---------------------------------------------------------------------------
// restate
// ---------------------------------------------------------------------------

/// `emphasis_of(mark)`.
fn emphasis_of(m: &Mark) -> Vec<f64> {
    match m.ch.get("emphasis") {
        Some(e) => e.iter().map(|&v| clip(v, 0.0, 1.0)).collect(),
        None => m.chan("r").iter().map(|&r| clip(r / 2.0, 0.0, 1.0)).collect(),
    }
}

/// `_normals(p)`.
fn normals(p: &[Pt]) -> Vec<Pt> {
    super::kitswell::tangents(p).into_iter().map(|(x, y)| (-y, x)).collect()
}

/// `_wobble(s, amp, rng)`.
fn wobble_of(sl: &[f64], amp: f64, rng: &mut Rng) -> Vec<f64> {
    let mut w = vec![0.0; sl.len()];
    for _ in 0..2 {
        let lam = rng.uniform(12.0, 40.0);
        let a = rng.normal(0.0, amp);
        let ph = rng.uniform(0.0, TAU);
        for (wv, &sv) in w.iter_mut().zip(sl) {
            *wv += a * sin(TAU * sv / lam + ph);
        }
    }
    w
}

/// `a.mean(axis=0)` of an (N, 2) array: a left fold per column, / N.
fn mean0(p: &[Pt]) -> Pt {
    let (mut x, mut y) = (p[0].0, p[0].1);
    for q in &p[1..] {
        x += q.0;
        y += q.1;
    }
    (x / p.len() as f64, y / p.len() as f64)
}

struct Restate {
    drift: f64,
    slide: f64,
    turn: f64,
    wobble: f64,
    trim: f64,
}

/// `restated(seg, rng, ...)`: one restatement of a stretch.
fn restated(seg: &[Pt], rng: &mut Rng, r: &Restate) -> Vec<Pt> {
    let sl = arcl(seg);
    let l = sl[sl.len() - 1];
    let mut a0 = rng.uniform(0.0, r.trim);
    let mut a1 = l - rng.uniform(0.0, r.trim);
    if a1 - a0 < 0.3 * l {
        a0 = 0.0;
        a1 = l;
    }
    let ss = linspace(a0, a1, (pyfloat::int((a1 - a0) / 0.3)).max(3) as usize);
    let xs: Vec<f64> = seg.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = seg.iter().map(|q| q.1).collect();
    let p: Vec<Pt> = interp(&ss, &sl, &xs).into_iter().zip(interp(&ss, &sl, &ys)).collect();
    let ch = (seg[seg.len() - 1].0 - seg[0].0, seg[seg.len() - 1].1 - seg[0].1);
    let nch = accel::norm(&[ch.0, ch.1]);
    let t = if nch > 1e-6 {
        let d = nch + 1e-12;
        (ch.0 / d, ch.1 / d)
    } else {
        (1.0, 0.0)
    };
    let nv = (-t.1, t.0);
    let c = mean0(seg);
    let a = pyfloat::radians(rng.normal(0.0, r.turn));
    let rel: Vec<Pt> = p.iter().map(|q| (q.0 - c.0, q.1 - c.1)).collect();
    let rotd = super::kitmods::rot(&rel, a);
    let ns = rng.normal(0.0, r.slide);
    let nd = rng.normal(0.0, r.drift);
    let (ts, nvd) = ((t.0 * ns, t.1 * ns), (nv.0 * nd, nv.1 * nd));
    let p: Vec<Pt> = rotd.iter().map(|q| (q.0 + c.0 + ts.0 + nvd.0, q.1 + c.1 + ts.1 + nvd.1)).collect();
    let nrm = normals(&p);
    let w = wobble_of(&ss, r.wobble, rng);
    p.iter().zip(&nrm).zip(&w).map(|((q, n), &wv)| (q.0 + n.0 * wv, q.1 + n.1 * wv)).collect()
}

/// `max(g.geoms, key=area)` (the first largest) of a MultiPolygon; any other geometry as is.
fn largest(g: Geom) -> Geom {
    if g.type_id() != poly::MULTIPOLYGON {
        return g;
    }
    let parts = g.parts();
    let mut best = 0;
    for (i, p) in parts.iter().enumerate() {
        if p.area() > parts[best].area() {
            best = i;
        }
    }
    parts[best].to_owned_geom()
}

/// `bound_ring(lines, kind, gap, pen)`.
fn bound_ring(lines: &[Vec<Pt>], kind: &str, gap: f64, pen: f64) -> Result<Option<Vec<Pt>>, String> {
    let ls: Vec<Geom> = lines.iter().filter(|l| l.len() >= 2).map(|l| Geom::line_string(l)).collect::<Result<_, _>>()?;
    let ml = Geom::multi(poly::MULTILINESTRING, ls)?;
    let g = if kind == "hull" {
        ml.convex_hull()?.buffer(gap, &buf(12))?
    } else {
        ml.buffer(0.5 * pen + gap, &buf(8))?.buffer(1.5, &buf(8))?.buffer(-1.5, &buf(8))?
    };
    if g.is_empty() {
        return Ok(None);
    }
    let g = largest(g).simplify(0.05)?;
    if g.is_empty() {
        return Ok(None);
    }
    Ok(Some(g.exterior().coords()))
}

/// The renderer `restate`.
pub fn restate(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let (pen, thr, copies, gamma) = (f(r, "pen"), f(r, "thr"), r["copies"].as_i64().unwrap(), f(r, "gamma"));
    let rs = Restate { drift: f(r, "drift"), slide: f(r, "slide"), turn: f(r, "turn"), wobble: f(r, "wobble"), trim: f(r, "trim") };
    let (bound, bound_gap) = (s(r, "bound"), f(r, "bound_gap"));
    let mut out = Vec::new();
    for (mi, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        out.push(ink(m.points.clone(), pen, false, false));
        let e = emphasis_of(m);
        for (ri, (i0, i1, peak)) in runs_min(&e, thr, 2).into_iter().enumerate() {
            let seg = &m.points[i0..=i1];
            let n = 1 + pyfloat::round((copies - 1) as f64 * pyfloat::pow(peak, gamma));
            let mut rng = ctx.rng(&[Tag::Str("restate"), Tag::Int(mi as u64), Tag::Int(ri as u64)]);
            let mut lines = vec![seg.to_vec()];
            for _ in 0..(n - 1).max(0) {
                let c = restated(seg, &mut rng, &rs);
                out.push(ink(c.clone(), pen, false, false));
                lines.push(c);
            }
            if bound != "none" && n > 1 {
                if let Some(ring) = bound_ring(&lines, bound, bound_gap, pen)? {
                    if ring.len() >= 4 {
                        out.push(ink(ring, pen, true, false));
                    }
                }
            }
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// coil
// ---------------------------------------------------------------------------

/// `_ring_start(ring, near)`: a closed ring re-started at its vertex nearest `near` (first minimum).
fn ring_start(ring: &[Pt], near: Pt) -> Vec<Pt> {
    let body = &ring[..ring.len() - 1];
    let mut k = 0;
    let mut best = f64::INFINITY;
    for (i, q) in body.iter().enumerate() {
        let (dx, dy) = (q.0 - near.0, q.1 - near.1);
        let d = (dx * dx + dy * dy).sqrt();
        if d < best || (i == 0 && d.is_nan()) {
            best = d;
            k = i;
        }
    }
    let mut out: Vec<Pt> = body[k..].iter().chain(&body[..k]).copied().collect();
    out.push(out[0]);
    out
}

/// `coil_rings(seg, k, spacing, jitter, rng)`: the stretch's offset rings, 0.3 mm apart, wobbled, closed.
fn coil_rings(seg: &[Pt], k: i64, spacing: f64, jitter: f64, rng: &mut Rng) -> Result<Vec<Vec<Pt>>, String> {
    let ls = Geom::line_string(seg)?;
    let mut rings = Vec::new();
    for j in 1..=k {
        let g = largest(ls.buffer(j as f64 * spacing, &buf(16))?);
        let r = g.exterior().coords();
        if r.len() < 4 {
            continue;
        }
        let sl = arcl(&r);
        let last = sl[sl.len() - 1];
        let n = ((last / 0.3) as i64).max(8) as usize;
        let ss = linspace(0.0, last, n + 1);
        let xs: Vec<f64> = r.iter().map(|p| p.0).collect();
        let ys: Vec<f64> = r.iter().map(|p| p.1).collect();
        let mut r: Vec<Pt> = interp(&ss, &sl, &xs).into_iter().zip(interp(&ss, &sl, &ys)).collect();
        if jitter > 0.0 {
            let mut w = wobble_of(&ss, jitter * spacing, rng);
            let d = w[w.len() - 1] - w[0];
            let lin = linspace(0.0, 1.0, w.len());
            for (wv, l) in w.iter_mut().zip(&lin) {
                *wv -= l * d;
            }
            let nr = normals(&r);
            r = r.iter().zip(&nr).zip(&w).map(|((p, q), &wv)| (p.0 + q.0 * wv, p.1 + q.1 * wv)).collect();
        }
        let n = r.len();
        r[n - 1] = r[0];
        rings.push(r);
    }
    Ok(rings)
}

/// The renderer `coil`: the line, and rings (or one spiral) offset out from its emphasised stretches.
pub fn coil(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let (pen, thr, rings, gamma) = (f(r, "pen"), f(r, "thr"), r["rings"].as_i64().unwrap(), f(r, "gamma"));
    let (spacing, jitter, shape) = (f(r, "spacing"), f(r, "jitter"), s(r, "shape"));
    let mk = |points: Vec<Pt>, closed: bool, filled: bool, m: &Mark| Ink { points, closed, filled, pen, part: 0, role: m.meta.vrole, name: None };
    let mut out = Vec::new();
    for (mi, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        out.push(mk(m.points.clone(), false, false, m));
        let e = emphasis_of(m);
        for (ri, (i0, i1, peak)) in runs_min(&e, thr, 2).into_iter().enumerate() {
            let seg = &m.points[i0..=i1];
            let k = pyfloat::round(rings as f64 * pyfloat::pow(peak, gamma)).max(1);
            let mut rng = ctx.rng(&[Tag::Str("coil"), Tag::Int(mi as u64), Tag::Int(ri as u64)]);
            let rs = coil_rings(seg, k, spacing, jitter, &mut rng)?;
            if rs.is_empty() {
                continue;
            }
            if shape == "rings" {
                let nr = rs.len();
                for (j, ring) in rs.into_iter().enumerate() {
                    out.push(mk(ring, true, j == nr - 1, m));
                }
                continue;
            }
            let mut path: Vec<Pt> = Vec::new();
            let mut cur = seg[seg.len() - 1];
            for ring in &rs {
                let q = ring_start(ring, cur);
                cur = q[q.len() - 1];
                path.extend(q);
            }
            out.push(mk(path, false, false, m));
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// dev_beads
// ---------------------------------------------------------------------------

/// `blob(c, r, rng, wobble)`: a hand-made round ring (closed), 48 points.
fn blob(c: Pt, r: f64, rng: &mut Rng, wobble: f64) -> Vec<Pt> {
    let t = npmath::linspace_open(0.0, TAU, 48);
    let mut k = vec![1.0; t.len()];
    for h in [2.0, 3.0] {
        let a = rng.normal(0.0, wobble);
        let ph = rng.uniform(0.0, TAU);
        for (kv, &tv) in k.iter_mut().zip(&t) {
            *kv += a * cos(h * tv + ph);
        }
    }
    let mut ring: Vec<Pt> = t.iter().zip(&k).map(|(&tv, &kv)| (c.0 + r * kv * cos(tv), c.1 + r * kv * sin(tv))).collect();
    ring.push(ring[0]);
    ring
}

/// `knot_path(c, tangent, r, loops, rng, wobble)`.
fn knot_path(c: Pt, tg: Pt, r: f64, loops: usize, rng: &mut Rng, wobble: f64) -> Vec<Pt> {
    let n = accel::norm(&[tg.0, tg.1]) + 1e-12;
    let t = (tg.0 / n, tg.1 / n);
    let nv = (-t.1, t.0);
    let sd = if rng.random() < 0.5 { 1.0 } else { -1.0 };
    let th = linspace(0.0, TAU * loops as f64, 40 * loops);
    let per: Vec<f64> = (0..=loops).map(|_| rng.uniform(0.55, 1.0)).collect();
    let knots: Vec<f64> = (0..=loops).map(|i| i as f64).collect();
    let u: Vec<f64> = th.iter().map(|v| v / TAU).collect();
    let mut rr: Vec<f64> = interp(&u, &knots, &per).into_iter().map(|v| r * v).collect();
    let mut walk: Vec<Pt> = (0..=loops).map(|_| {
        let a = rng.normal(0.0, 0.45 * r);
        let b = rng.normal(0.0, 0.45 * r);
        (a, b)
    }).collect();
    let w0 = walk[0];
    for w in &mut walk {
        *w = (w.0 - w0.0, w.1 - w0.1);
    }
    let cx = interp(&u, &knots, &walk.iter().map(|w| w.0).collect::<Vec<_>>());
    let cy = interp(&u, &knots, &walk.iter().map(|w| w.1).collect::<Vec<_>>());
    let ph = rng.uniform(0.0, 6.3);
    for (rv, &tv) in rr.iter_mut().zip(&th) {
        *rv *= 1.0 + wobble * sin(3.0 * tv + ph);
    }
    (0..th.len()).map(|i| {
        let x = cx[i] + rr[i] * sin(th[i]);
        let y = cy[i] + sd * rr[i] * (1.0 - cos(th[i]));
        (c.0 + x * t.0 + y * nv.0, c.1 + x * t.1 + y * nv.1)
    }).collect()
}

/// The renderer `dev_beads`.
pub fn dev_beads(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let (shape, at, line) = (s(r, "shape"), s(r, "at"), s(r, "line"));
    let (pen, thr, size, gain, spacing, pitch, wobble) =
        (f(r, "pen"), f(r, "thr"), f(r, "size"), f(r, "length_gain"), f(r, "spacing"), f(r, "pitch"), f(r, "wobble"));
    let loops = r["loops"].as_i64().unwrap() as f64;
    let nib_cap = f(r, "nib_cap");
    let mut out: Vec<Ink> = Vec::new();
    let mut base: Vec<Mark> = Vec::new();
    for (mi, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let pts = &m.points;
        let np_ = pts.len();
        let sl = arcl(pts);
        let e = bead_emphasis(m);
        let mut rng = ctx.rng(&[Tag::Str("beads"), Tag::Int(mi as u64)]);
        let rs = runs(&e, thr);
        if shape == "knot" {
            let mut path: Vec<Pt> = Vec::new();
            let mut cur = 0usize;
            for &(i0, i1, peak) in &rs {
                let mut j = match at {
                    "peak" => argmax(&e[i0..=i1]) + i0,
                    "event" => i0,
                    _ => i1,
                };
                if at == "low" {
                    j = i0 + argmax(&pts[i0..=i1].iter().map(|p| p.1).collect::<Vec<_>>());
                }
                if j <= cur {
                    continue;
                }
                path.extend_from_slice(&pts[cur..=j]);
                let a = pts[(j + 1).min(np_ - 1)];
                let b = pts[j.saturating_sub(1)];
                let tg = (a.0 - b.0, a.1 - b.1);
                let d = bead_diameter(size, peak, sl[i1] - sl[i0], gain);
                let n = 1.max(pyfloat::round(loops * peak.sqrt())) as usize;
                path.extend(knot_path(pts[j], tg, 0.5 * d, n, &mut rng, wobble));
                cur = j;
            }
            path.extend_from_slice(&pts[cur..]);
            if line != "none" {
                out.push(ink(path, pen, false, false));
            }
            continue;
        }
        if line == "wire" {
            out.push(ink(pts.clone(), pen, false, false));
        } else if line == "nib" {
            let mut q = (*m).clone();
            q.ch.insert("r".into(), m.chan("r").iter().map(|&v| regime::minimum(v, nib_cap)).collect());
            base.push(q);
        }
        for &(i0, i1, peak) in &rs {
            let l = sl[i1] - sl[i0];
            let d = bead_diameter(size, peak, l, gain);
            let mut shapes: Vec<Geom> = Vec::new();
            let ring = |v: Vec<Pt>| -> Result<Geom, String> { Geom::polygon(&v)?.buffer(0.0, &poly::Buffer::METHOD) };
            match shape {
                "string" => {
                    let nb = 1.max(pyfloat::int(pyfloat::floordiv(l, spacing * d)) + 1) as usize;
                    let xs = if nb == 1 { vec![sl[i0] + 0.5 * l] } else { linspace(sl[i0], sl[i1], nb) };
                    for x in xs {
                        let u = (x - sl[i0]) / pyfloat::max(l, 1e-9);
                        let env = if nb > 1 { 0.35 + 0.65 * pyfloat::sin(std::f64::consts::PI * u) } else { 1.0 };
                        let c = at_s(pts, &sl, x);
                        shapes.push(ring(blob(c, 0.5 * d * env, &mut rng, wobble))?);
                    }
                }
                "gather" | "cluster" => {
                    let j = match at {
                        "event" => i0,
                        "end" => i1,
                        "peak" => i0 + argmax(&e[i0..=i1]),
                        _ => i0 + argmax(&pts[i0..=i1].iter().map(|p| p.1).collect::<Vec<_>>()),
                    };
                    let c = pts[j];
                    if shape == "gather" {
                        shapes.push(ring(blob(c, 0.5 * d, &mut rng, wobble))?);
                    } else {
                        let k = pyfloat::round(3.0 + 3.0 * peak * pyfloat::min(1.0, l / 30.0)).clamp(3, 6) as usize;
                        let mut u: Vec<f64> = (0..k).map(|_| rng.uniform(0.45, 0.8)).collect();
                        u.sort_by(f64::total_cmp);
                        u.reverse();
                        let rad: Vec<f64> = u.iter().map(|v| 0.5 * d * v).collect();
                        let mut cs = vec![c];
                        for q in 1..k {
                            let a = rng.uniform(0.0, TAU);
                            let par = cs[rng.integers_range(0, cs.len() as i64) as usize];
                            let dist = 0.8 * (rad[q] + rad[0] * 0.6);
                            cs.push((par.0 + dist * pyfloat::cos(a), par.1 + dist * pyfloat::sin(a)));
                        }
                        let mu = mean0(&cs);
                        let sh = ((mu.0 - c.0) * 0.6, (mu.1 - c.1) * 0.6);
                        for (cc, &rr) in cs.iter().zip(&rad) {
                            shapes.push(ring(blob((cc.0 - sh.0, cc.1 - sh.1), rr, &mut rng, wobble))?);
                        }
                    }
                }
                "pool" => {
                    let tail = pyfloat::min(l, 1.4 * d);
                    let x1 = sl[i1];
                    let xs = linspace(x1 - tail, x1, 16);
                    let g: Vec<Geom> = xs.iter().enumerate().map(|(k, &x)| {
                        let c = at_s(pts, &sl, x);
                        Geom::point(c.0, c.1).buffer(pyfloat::max(0.5 * pen, 0.5 * d * pyfloat::pow(k as f64 / 15.0, 2.2)), &buf(8))
                    }).collect::<Result<_, _>>()?;
                    let mut parts: Vec<Geom> = g.windows(2).map(|w| poly::unary_union([&w[0], &w[1]])?.convex_hull())
                        .collect::<Result<_, _>>()?;
                    let c = at_s(pts, &sl, x1);
                    parts.push(Geom::point(c.0, c.1).buffer(0.5 * d, &buf(16))?);
                    shapes.push(poly::unary_union(parts.iter())?);
                }
                _ => {}
            }
            let geom = poly::unary_union(shapes.iter())?;
            let polys: Vec<Geom> = if geom.type_id() == poly::MULTIPOLYGON {
                geom.parts().iter().map(|p| p.to_owned_geom()).collect()
            } else {
                vec![geom]
            };
            for pg in &polys {
                for (p, closed, filled) in super::kitmods::solid(pg, pen, pitch)? {
                    out.push(ink(p, pen, closed, filled));
                }
            }
        }
    }
    if !base.is_empty() {
        let mut spec = Map::new();
        spec.insert("style".into(), r["nib_style"].clone());
        spec.insert("pen".into(), Value::from(pen));
        let refs: Vec<&Mark> = base.iter().collect();
        let mut nibs = super::kitnib::nib(&spec, &refs)?;
        nibs.extend(out);
        out = nibs;
    }
    Ok(out)
}

fn at_s(pts: &[Pt], sl: &[f64], x: f64) -> Pt {
    let xs: Vec<f64> = pts.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = pts.iter().map(|q| q.1).collect();
    (interp(&[x], sl, &xs)[0], interp(&[x], sl, &ys)[0])
}

#[allow(dead_code)]
fn unused() -> f64 {
    kitpros::STEP
}
