//! The kit modules slice 3 runs: voices `hand` and `drift` (`kit/voices_base.py`), `belt`
//! (`voices_belt.py`), `trail_brood` (`voices_trails.py`); renderers `wire` (`renderers_base.py`)
//! and `trail_gallery` (`voices_trails.py`, with `dev_beads.solid`).
//!
//! The kit's drift line (`kit/_research/hybrid.drift_line`) draws exactly what the Hand Drift copy
//! draws on the branches these voices take (no kmatch, weights or dscale; the merged tables of
//! `HybridGrammar` only consume one `integers(1 << 30)`, which both copies draw): it is
//! [`handdrift::drift_line`] on library hands.
//!
//! numpy facts used here (measured against the installed wheels, GESTURE-PORT.md slice 3):
//! `(n, 2) @ (2, 2)` goes through Accelerate's dgemm, fused per row pair as
//! `fma(b, R[1][j], a * R[0][j])`, except the last row of an odd n below 1600, which is plain
//! `a * R[0][j] + b * R[1][j]` (n = 1599 plain, 1601 fused; 0 of 3M mismatches with this rule), so
//! a single row `(1, 2) @ (2, 2)` is plain. `array ** 2.0` is `x * x` and `** 0.5` is `sqrt` (numpy's fast
//! scalar powers), other exponents libm `pow`.

use std::sync::Arc;

use rayon::prelude::*;

use serde_json::{Map, Value};

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::handdrift::{self, Grammar, RESEARCH_SIZE};
use super::kit::{fit, fitted, place, Ctx, Ink, Mark, Tag};
use super::npmath;
use super::nprandom::{Rng, SeedItem};
use super::scipy::{gaussian_filter1d, Mode};

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

fn s<'a>(p: &'a Map<String, Value>, k: &str) -> &'a str {
    p[k].as_str().unwrap()
}

/// `np.clip` of a scalar (`minimum(maximum(x, lo), hi)`).
fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    let m = if x >= lo || x.is_nan() { x } else { lo };
    if m <= hi || m.is_nan() { m } else { hi }
}

/// `np.linalg.norm` of a 2-vector: `sqrt(a*a + b*b)`, unfused (measured).
fn norm(a: f64, b: f64) -> f64 {
    (a * a + b * b).sqrt()
}

/// `np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]`.
fn arclen(p: &[Pt]) -> Vec<f64> {
    let mut out = Vec::with_capacity(p.len());
    out.push(0.0);
    let mut c = 0.0;
    for (i, w) in p.windows(2).enumerate() {
        let d = norm(w[1].0 - w[0].0, w[1].1 - w[0].1);
        c = if i == 0 { d } else { c + d };
        out.push(c);
    }
    out
}

fn xs(p: &[Pt]) -> Vec<f64> {
    p.iter().map(|q| q.0).collect()
}

fn ys(p: &[Pt]) -> Vec<f64> {
    p.iter().map(|q| q.1).collect()
}

fn zip(x: Vec<f64>, y: Vec<f64>) -> Vec<Pt> {
    x.into_iter().zip(y).collect()
}

/// `np.arange(0.0, stop, step)` (numpy: ceil((stop - start) / step) values `start + i * delta`).
fn arange0(stop: f64, step: f64) -> Vec<f64> {
    let n = (stop / step).ceil();
    if !(n > 0.0) {
        return Vec::new();
    }
    (0..n as usize).map(|i| i as f64 * step).collect()
}

/// `_rot(v, a)` = `v @ [[c, s], [-s, c]]` as Accelerate computes it (see the module doc).
pub fn rot(v: &[Pt], a: f64) -> Vec<Pt> {
    let (c, sn) = (pyfloat::cos(a), pyfloat::sin(a));
    let n = v.len();
    v.iter().enumerate().map(|(i, &(x, y))| {
        if n % 2 == 1 && n < 1600 && i == n - 1 {
            (x * c + y * (-sn), x * sn + y * c)
        } else {
            (y.mul_add(-sn, x * c), y.mul_add(c, x * sn))
        }
    }).collect()
}

/// numpy `x ** e` for a float array and a Python float exponent.
pub fn np_pow(x: f64, e: f64) -> f64 {
    if e == 2.0 {
        x * x
    } else if e == 0.5 {
        x.sqrt()
    } else if e == 1.0 {
        x
    } else {
        pyfloat::pow(x, e)
    }
}

// ---------------------------------------------------------------------------
// voices
// ---------------------------------------------------------------------------

/// `voices_base.grow(ctx, hands, ...)`: the research drift line in px, with its stroke meta.
fn grow(ctx: &Ctx, hands: &[&str], length: f64, interp: bool, chain: bool, plateau: f64) -> Result<handdrift::DriftLine, String> {
    let grams = hands.iter().map(|h| ctx.use_hand(h)).collect::<Result<Vec<Arc<Grammar>>, _>>()?;
    let mut rng = Rng::from_int(ctx.seed as u128);
    Ok(handdrift::drift_line_full(&grams, &mut rng, length, interp, RESEARCH_SIZE, plateau, chain))
}

/// `np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(points, axis=0), axis=1))] / max(R, 1e-9)`.
fn seg_r(p: &[Pt], r: f64) -> Vec<f64> {
    let d = pyfloat::max(r, 1e-9);
    arclen(p).into_iter().map(|s| s / d).collect()
}

/// `np.clip(np.searchsorted(a, x, side="right") - 1, 0, n - 1)`.
fn right_index(a: &[f64], x: f64) -> usize {
    (a.partition_point(|&v| v <= x) as i64 - 1).clamp(0, a.len() as i64 - 1) as usize
}

/// `voices_base._voice_channel(points, hand_log, R)`.
fn voice_channel(dl: &handdrift::DriftLine) -> Vec<f64> {
    if dl.hand_log.is_empty() {
        return vec![0.0; dl.points.len()];
    }
    let mut log = dl.hand_log.clone();
    log.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap());
    let s: Vec<f64> = log.iter().map(|e| e.0).collect();
    seg_r(&dl.points, dl.r).into_iter().map(|x| log[right_index(&s, x)].1 as f64).collect()
}

/// `prosody_voices.token_channels(points, toks, R)`: (token, tok_turn).
fn token_channels(dl: &handdrift::DriftLine) -> (Vec<f64>, Vec<f64>) {
    let (mut starts, mut turns, mut pend, mut s) = (Vec::new(), Vec::new(), 0.0, 0.0);
    for t in &dl.tokens {
        if t.kind == handdrift::Kind::Corner {
            pend += t.a.abs();
            continue;
        }
        starts.push(s);
        turns.push(pend);
        pend = 0.0;
        s += t.a;
    }
    let n = dl.points.len();
    if starts.is_empty() {
        return (vec![0.0; n], vec![0.0; n]);
    }
    let j: Vec<usize> = seg_r(&dl.points, dl.r).into_iter().map(|x| right_index(&starts, x)).collect();
    (j.iter().map(|&k| k as f64).collect(), j.iter().map(|&k| turns[k]).collect())
}

fn drift_marks(ctx: &Ctx, dl: handdrift::DriftLine, tokens: bool, hands: &[&str], length: f64) -> Vec<Mark> {
    let vc = voice_channel(&dl);
    let tk = if tokens { Some(token_channels(&dl)) } else { None };
    let mut ms = fitted(vec![(dl.points, None, None)], ctx.box_);
    ms[0].ch.insert("voice".into(), vc);
    ms[0].meta.voices = Some(Arc::new(hands.iter().map(|h| h.to_string()).collect()));
    ms[0].meta.length_r = Some(length);
    if let Some((t, tt)) = tk {
        ms[0].ch.insert("token".into(), t);
        ms[0].ch.insert("tok_turn".into(), tt);
    }
    ms
}

/// `Mark(*grow(ctx, hands, length=, blend="mixture", joins=, plateau=0.12))`: the raw drift line in px
/// (no fit), its voice channel and meta voices (the `diagram` voice's measured line).
pub fn raw_drift(ctx: &Ctx, hands: &[&str], length: f64, chain: bool) -> Result<Mark, String> {
    let dl = grow(ctx, hands, length, false, chain, 0.12)?;
    let vc = voice_channel(&dl);
    let mut m = Mark::new(dl.points);
    m.ch.insert("voice".into(), vc);
    m.meta.voices = Some(Arc::new(hands.iter().map(|h| h.to_string()).collect()));
    Ok(m)
}

/// A registered voice's marks, fitted into `ctx.box_`.
pub fn voice(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    match s(v, "id") {
        "hand" => {
            let dl = grow(ctx, &[s(v, "hand")], f(v, "length"), false, s(v, "joins") == "chain", 0.12)?;
            Ok(drift_marks(ctx, dl, false, &[s(v, "hand")], f(v, "length")))
        }
        id @ ("drift" | "drift_tokens") => {
            let hands: Vec<&str> = v["hands"].as_array().unwrap().iter().map(|h| h.as_str().unwrap()).collect();
            let dl = grow(ctx, &hands, f(v, "length"), s(v, "blend") == "interp", s(v, "joins") == "chain",
                          f(v, "plateau"))?;
            Ok(drift_marks(ctx, dl, id == "drift_tokens", &hands, f(v, "length")))
        }
        "belt" => belt(ctx, v),
        "dance" => super::kitcorpus::dance(ctx, v),
        "diagram" => super::kitmachine::diagram(ctx, v),
        "machine" => super::kitmachine::machine(ctx, v),
        "accrue_walk" => super::kitaccrue::accrue_walk(ctx, v),
        "river_zoom" => super::kitrzoom::river_zoom(ctx, v),
        "hdist_zoom" => super::kithdist::hdist_zoom(ctx, v),
        "revisit_glyph" => super::kitrevisit::revisit_glyph(ctx, v),
        "oehlen_found_river" => super::kitfound::oehlen_found_river(ctx, v),
        "trail_brood" => trail_brood(ctx, v),
        "gmorph" => super::kitmorph::gmorph(ctx, v),
        "morph_handover" => super::kitmorph::morph_handover(ctx, v),
        "passage" => super::kitmorph::passage(ctx, v),
        other => Err(format!("kit voice {other:?} is not ported")),
    }
}

/// `voices_belt.kappa_of(p, step)`.
fn kappa_of(p: &[Pt], step: f64) -> Vec<f64> {
    let mut q: Vec<Pt> = vec![p[0]];
    for w in p.windows(2) {
        if norm(w[1].0 - w[0].0, w[1].1 - w[0].1) > 1e-9 {
            q.push(w[1]);
        }
    }
    let sl = arclen(&q);
    let u = arange0(sl[sl.len() - 1], step);
    let r = zip(npmath::interp(&u, &sl, &xs(&q)), npmath::interp(&u, &sl, &ys(&q)));
    let th: Vec<f64> = r.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect();
    let th = npmath::unwrap(&th);
    let k: Vec<f64> = th.windows(2).map(|w| (w[1] - w[0]) / step).collect();
    gaussian_filter1d(&k, 2.0, Mode::Nearest)
}

/// `voices_belt.belt_line(kappa, ...)`.
fn belt_line(kappa: &[f64], gain: f64, pull: f64, step: f64, drift_mm: f64, gain_end: Option<f64>) -> Vec<Pt> {
    let sm = gaussian_filter1d(kappa, drift_mm / step, Mode::Nearest);
    let kappa: Vec<f64> = kappa.iter().zip(&sm).map(|(a, b)| a - b).collect();
    let n = kappa.len();
    let g: Vec<f64> = match gain_end {
        None => vec![gain; n],
        Some(ge) => {
            let den = (n.max(2) - 1) as f64;
            (0..n).map(|i| gain + (ge - gain) * (i as f64 / den)).collect()
        }
    };
    let (mut th, mut x, mut y) = (0.0f64, 0.0f64, 0.0f64);
    let mut pts = vec![(x, y)];
    for (k, gk) in kappa.iter().zip(&g) {
        th += step * (gk * k - pull * pyfloat::sin(th));
        x += step * pyfloat::cos(th);
        y += step * pyfloat::sin(th);
        pts.push((x, y));
    }
    pts
}

/// voice `belt`.
fn belt(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let rb: Vec<f64> = v["read_box"].as_array().unwrap().iter().map(|x| x.as_f64().unwrap()).collect();
    if rb.len() != 4 || rb[2] <= 0.0 || rb[3] <= 0.0 {
        return Err("belt: read_box is x0, y0, w, h with w, h > 0".into());
    }
    let pts = grow(ctx, &[s(v, "hand")], f(v, "length"), false, s(v, "joins") == "chain", 0.12)?.points;
    let (sc, off) = fit(&[&pts], [rb[0], rb[1], rb[2], rb[3]]);
    let line = place(&pts, sc, off);
    let step = f(v, "step");
    let p = belt_line(&kappa_of(&line, step), f(v, "gain"), f(v, "pull"), step, f(v, "drift_mm"), v["gain_end"].as_f64());
    Ok(fitted(vec![(p, None, None)], ctx.box_))
}

/// `voices_trails._resample(p, n)`.
fn resample(p: &[Pt], n: usize) -> Vec<Pt> {
    let sl = arclen(p);
    let t = npmath::linspace(0.0, sl[sl.len() - 1], n);
    zip(npmath::interp(&t, &sl, &xs(p)), npmath::interp(&t, &sl, &ys(p)))
}

/// voice `trail_brood`.
fn trail_brood(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let gm = ctx.use_hand(s(v, "mother"))?;
    let gl = ctx.use_hand(s(v, "larvae"))?;
    let (straighten, fan, larva_length) = (f(v, "straighten"), f(v, "fan"), f(v, "larva_length"));
    let count = v["count"].as_i64().unwrap();
    let mut rng = Rng::from_int(ctx.seed as u128);
    let st = handdrift::drift_line(std::slice::from_ref(&gm), &mut rng, f(v, "mother_length"), false, RESEARCH_SIZE,
                                   0.12, false);
    let m = resample(&st, 400);
    let d: Vec<Pt> = m.windows(2).map(|w| (w[1].0 - w[0].0, w[1].1 - w[0].1)).collect();
    let step: Vec<f64> = d.iter().map(|&(a, b)| norm(a, b)).collect();
    let th = npmath::unwrap(&d.iter().map(|&(a, b)| b.atan2(a)).collect::<Vec<_>>());
    let th: Vec<f64> = th.iter().map(|&t| th[0] + (t - th[0]) * (1.0 - straighten)).collect();
    let mut mm = vec![m[0]];
    let (mut cx, mut cy) = (0.0, 0.0);
    for (i, (&t, &sp)) in th.iter().zip(&step).enumerate() {
        let (ax, ay) = (pyfloat::cos(t) * sp, pyfloat::sin(t) * sp);
        cx = if i == 0 { ax } else { cx + ax };
        cy = if i == 0 { ay } else { cy + ay };
        mm.push((m[0].0 + cx, m[0].1 + cy));
    }
    let sm = arclen(&mm);
    let lm = sm[sm.len() - 1];
    let n = mm.len();
    let mut lines: Vec<(Vec<Pt>, Option<Vec<f64>>, Option<&'static str>)> = Vec::new();
    let mut r2 = ctx.rng(&[Tag::Str("larvae")]);
    let half = std::cmp::max((count + 1) / 2, 1) as f64;
    // r2 draws twice per larva whether or not the larva is kept, so the placements come first, in
    // order; each larva then grows from its own stream ([seed, k]), in parallel, kept in order.
    let mut plan = Vec::new();
    for k in 0..count {
        let side = if k % 2 == 0 { 1.0 } else { -1.0 };
        let q = ((k / 2) as f64 + 0.5 + r2.uniform(-0.25, 0.25)) / half;
        let q = clip(0.04 + 0.92 * q, 0.02, 0.98);
        let x = q * lm;
        let i = sm.partition_point(|&v| v < x).clamp(1, n - 1);
        let p0 = mm[i];
        let j = std::cmp::min(i + 1, n - 1);
        let tg = (mm[j].0 - mm[i - 1].0, mm[j].1 - mm[i - 1].1);
        let nt = pyfloat::max(norm(tg.0, tg.1), 1e-9);
        let tg = (tg.0 / nt, tg.1 / nt);
        let nrm = (-tg.1 * side, tg.0 * side);
        let env = 0.45 + 0.55 * pyfloat::sin(std::f64::consts::PI * q);
        let ll = larva_length * env * r2.uniform(0.8, 1.15);
        plan.push((k, side, q, p0, nrm, ll));
    }
    let grown: Vec<Option<(Vec<Pt>, Option<Vec<f64>>, Option<&'static str>)>> = plan.par_iter().map(|&(k, side, q, p0, nrm, ll)| {
        let mut lr = Rng::from_items(&[SeedItem::Int(ctx.seed as u128), SeedItem::Int(k as u128)]);
        let sl = handdrift::drift_line(std::slice::from_ref(&gl), &mut lr, pyfloat::max(ll, 0.05), false, RESEARCH_SIZE,
                                       0.12, false);
        let pp: Vec<Pt> = sl.iter().map(|&(a, b)| (a - sl[0].0, b - sl[0].1)).collect();
        if pp.len() < 3 {
            return None;
        }
        let lean = pyfloat::radians(fan) * (2.0 * q - 1.0);
        let want = rot(&[nrm], -side * lean)[0];
        let e = pp[pp.len() - 1];
        let ne = pyfloat::max(norm(e.0, e.1), 1e-9);
        let have = (e.0 / ne, e.1 / ne);
        let ang = want.1.atan2(want.0) - have.1.atan2(have.0);
        let pr: Vec<Pt> = rot(&pp, -ang).into_iter().map(|(a, b)| (a + p0.0, b + p0.1)).collect();
        let sp = arclen(&pr);
        let den = pyfloat::max(sp[sp.len() - 1], 1e-9);
        let age: Vec<f64> = sp.iter().map(|v| v / den).collect();
        Some((pr, Some(age), Some("larva")))
    }).collect();
    let larvae: Vec<_> = grown.into_iter().flatten().collect();
    lines.push((mm, None, Some("mother")));
    lines.extend(larvae);
    // meta "voices" [mother, larvae] and the `voice` channel (0 the mother, 1 a larva), as Python writes them
    let voices = Arc::new(vec![s(v, "mother").to_string(), s(v, "larvae").to_string()]);
    let mut out = fitted(lines, ctx.box_);
    for m in &mut out {
        let k = if m.role == Some("larva") { 1.0 } else { 0.0 };
        m.ch.insert("voice".into(), vec![k; m.points.len()]);
        m.meta.voices = Some(voices.clone());
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// renderers
// ---------------------------------------------------------------------------

/// A registered renderer's inks for the marks of its part.
pub fn render(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    match s(r, "id") {
        "wire" => {
            let pen = f(r, "pen");
            Ok(marks.iter().filter(|m| m.points.len() >= 2)
                .map(|m| Ink { points: m.points.clone(), closed: false, filled: false, pen, part: 0, role: m.meta.vrole, name: None }).collect())
        }
        "trail_gallery" => trail_gallery(ctx, r, marks),
        "nib" => super::kitnib::nib(r, marks),
        "arch_ink" => super::kitarch::arch_ink(ctx, r, marks),
        "swell" => super::kitswell::swell(ctx, r, marks),
        "swell_dots" => super::kitswell::swell_dots(ctx, r, marks),
        "restate" => super::kitchorus::restate(ctx, r, marks),
        "coil" => super::kitchorus::coil(ctx, r, marks),
        "dev_beads" => super::kitchorus::dev_beads(ctx, r, marks),
        "measure_wire" => Ok(super::kitmeasure::measure_wire(r, marks)),
        "revisit_nib" => super::kitrevisit::revisit_nib(r, marks),
        "oehlen_found_ink" => Ok(super::kitfound::oehlen_found_ink(r, marks)),
        "lcorp_ink" => Ok(super::kithdist::lcorp_ink(r, marks)),
        other => Err(format!("kit renderer {other:?} is not ported")),
    }
}

fn smoothstep(x: f64) -> f64 {
    let x = clip(x, 0.0, 1.0);
    x * x * (3.0 - 2.0 * x)
}

/// `gallery_radius(age, w0, w1, grow, chamber, ramp, s)`.
fn gallery_radius(age: &[f64], w0: f64, w1: f64, grow: f64, chamber: f64, ramp: f64, sl: &[f64]) -> Vec<f64> {
    let mut h: Vec<f64> = age.iter().map(|&a| 0.5 * (w0 + (w1 - w0) * np_pow(clip(a, 0.0, 1.0), grow))).collect();
    if chamber > 0.0 {
        let rc = 0.5 * chamber * w1;
        let l = sl[sl.len() - 1];
        let den = pyfloat::max(ramp * 2.0 * rc, 1e-9);
        for (hv, &sv) in h.iter_mut().zip(sl) {
            let z = 1.0 - clip((l - sv) / den, 0.0, 1.0);
            let b = *hv + (rc - *hv) * pyfloat::pow(smoothstep(z), 1.5);
            // np.maximum(h, b)
            *hv = if *hv >= b || hv.is_nan() { *hv } else { b };
        }
    }
    h
}

fn buf(q: i32) -> Buffer {
    Buffer { quad_segs: q, ..Buffer::METHOD }
}

/// The polygons of a Polygon / MultiPolygon (`list(g.geoms) if Multi else [g]`).
fn polys_of(g: &Geom) -> Vec<Geom> {
    if g.type_id() == poly::MULTIPOLYGON {
        g.parts().iter().map(|p| p.to_owned_geom()).collect()
    } else {
        vec![g.to_owned_geom()]
    }
}

/// `max(g.geoms, key=area)` (the first largest).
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

/// `dev_beads.solid(poly, pen, pitch)`: the outer ring (closed, filled) and one spiral through
/// concentric insets (open), as (points, closed, filled).
pub fn solid(g: &Geom, pen: f64, pitch: f64) -> Result<Vec<(Vec<Pt>, bool, bool)>, String> {
    if g.is_empty() {
        return Ok(vec![]);
    }
    let g = largest(g.to_owned_geom());
    let g = g.buffer(-0.5 * pen, &buf(8))?;
    if g.is_empty() {
        return Ok(vec![]);
    }
    let g = largest(g);
    let mut rings: Vec<Vec<Pt>> = Vec::new();
    let mut cur = g.to_owned_geom();
    let step = pyfloat::max(pitch * pen, 0.05);
    while !cur.is_empty() && cur.area() > 0.05 * step * step {
        cur = largest(cur);
        rings.push(cur.exterior().coords());
        cur = cur.buffer(-step, &buf(8))?;
    }
    if rings.is_empty() {
        return Ok(vec![]);
    }
    let mut out = vec![(rings[0].clone(), true, true)];
    if rings.len() > 1 {
        let mut path: Vec<Pt> = Vec::new();
        let mut here = rings[0][0];
        for r in &rings[1..] {
            let body = &r[..r.len() - 1];
            let mut k = 0;
            let mut bd = f64::INFINITY;
            for (i, &(x, y)) in body.iter().enumerate() {
                let d = norm(x - here.0, y - here.1);
                if i == 0 || d < bd {
                    k = i;
                    bd = d;
                }
            }
            let mut r2: Vec<Pt> = body[k..].iter().chain(&body[..k]).copied().collect();
            r2.push(r2[0]);
            here = r2[r2.len() - 1];
            path.extend(r2);
        }
        out.push((path, false, false));
    } else {
        let c = g.centroid()?.coords()[0];
        out.push((vec![c, (c.0 + 1e-3, c.1 + 1e-3)], false, false));
    }
    Ok(out)
}

/// renderer `trail_gallery`.
fn trail_gallery(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let (pen, w0, w1, grow, chamber, ramp) = (f(r, "pen"), f(r, "w0"), f(r, "w1"), f(r, "grow"), f(r, "chamber"), f(r, "ramp"));
    let (fill, solid_from, frass, mother_w, pitch) = (s(r, "fill"), f(r, "solid_from"), s(r, "frass"), f(r, "mother_w"), f(r, "pitch"));
    let ink = |points: Vec<Pt>, closed: bool, filled: bool| Ink { points, closed, filled, pen, part: 0, role: None, name: None };
    // each mark is inked on its own (its frass stream is tagged by its index): in parallel, in order
    let per: Vec<Result<Vec<Ink>, String>> = marks.par_iter().enumerate().map(|(mi, m)| {
    let mut out = Vec::new();
    {
        let pts = &m.points;
        if pts.len() < 2 {
            return Ok(out);
        }
        let sl = arclen(pts);
        let total = sl[sl.len() - 1];
        if total <= 1e-6 {
            return Ok(out);
        }
        if m.role == Some("mother") {
            let g = Geom::line_string(pts)?.buffer(0.5 * mother_w, &buf(8))?;
            out.push(ink(g.exterior().coords(), true, false));
            return Ok(out);
        }
        let age: Vec<f64> = match &m.age {
            Some(a) => a.clone(),
            None => sl.iter().map(|v| v / total).collect(),
        };
        let ch = if fill != "none" || chamber > 0.0 { chamber } else { 0.0 };
        let h = gallery_radius(&age, w0, w1, grow, ch, ramp, &sl);
        let step_s: Vec<f64> = h.iter().map(|&v| {
            let a = 0.45 * v;
            if a >= 0.15 || a.is_nan() { a } else { 0.15 }
        }).collect();
        let mut xs_: Vec<f64> = Vec::new();
        let mut x = 0.0;
        while x < total {
            xs_.push(x);
            x += npmath::interp(&[x], &sl, &step_s)[0];
        }
        xs_.push(total);
        let cx = npmath::interp(&xs_, &sl, &xs(pts));
        let cy = npmath::interp(&xs_, &sl, &ys(pts));
        let half = 0.5 * pen;
        let rr: Vec<f64> = npmath::interp(&xs_, &sl, &h).into_iter().map(|v| if v >= half || v.is_nan() { v } else { half }).collect();
        let fast = super::gfast::on();
        let discs: Vec<Geom> = if fast && fill != "late" { Vec::new() } else {
            (0..xs_.len()).map(|i| Geom::point(cx[i], cy[i]).buffer(rr[i], &buf(10))).collect::<Result<_, _>>()?
        };
        let tube = if fast { super::gfast::disc_union(&cx, &cy, &rr, 10)? } else { poly::unary_union(discs.iter().map(|d| d.view()))? };
        let geom = tube.buffer(0.15, &buf(6))?.buffer(-0.15, &buf(6))?;
        let polys = polys_of(&geom);
        let mut solid_geom: Option<Geom> = None;
        if fill == "chamber" && chamber > 0.0 {
            let rc = 0.5 * chamber * w1;
            let e = pts[pts.len() - 1];
            solid_geom = Some(Geom::point(e.0, e.1).buffer(rc * 0.98, &buf(16))?.intersection(&geom)?);
        } else if fill == "late" {
            if age.iter().filter(|&&a| a >= solid_from).count() >= 2 {
                let at = npmath::interp(&[solid_from], &age, &sl)[0];
                let k: Vec<usize> = (0..xs_.len()).filter(|&i| xs_[i] >= at).collect();
                if !k.is_empty() {
                    solid_geom = Some(poly::unary_union(k.iter().map(|&i| discs[i].view()))?);
                }
            }
        }
        for pg in &polys {
            out.push(ink(pg.exterior().coords(), true, false));
        }
        if let Some(sg) = solid_geom.filter(|g| !g.is_empty()) {
            for pg in polys_of(&sg) {
                if pg.type_id() != poly::POLYGON && pg.type_id() != poly::MULTIPOLYGON {
                    return Err(format!("trail_gallery: a solid chamber of geometry type {}", pg.type_id()));
                }
                for (p, closed, filled) in solid(&pg, pen, pitch)? {
                    out.push(ink(p, closed, filled));
                }
            }
        }
        let stop_by = if chamber > 0.0 { 0.5 * chamber * w1 } else { 0.0 };
        if frass == "line" {
            let stop = total - stop_by;
            let lim = pyfloat::max(stop, 0.5 * total);
            let k: Vec<Pt> = pts.iter().zip(&sl).filter(|(_, &v)| v <= lim).map(|(p, _)| *p).collect();
            if k.len() >= 2 {
                out.push(ink(k, false, false));
            }
        } else if frass == "wander" {
            let mut rng = ctx.rng(&[Tag::Str("frass"), Tag::Int(mi as u64)]);
            let xs2 = arange0(total, 0.4);
            if xs2.len() >= 2 {
                let c = zip(npmath::interp(&xs2, &sl, &xs(pts)), npmath::interp(&xs2, &sl, &ys(pts)));
                let gx = npmath::gradient(&xs(&c));
                let gy = npmath::gradient(&ys(&c));
                let hh = npmath::interp(&xs2, &sl, &h);
                let u: Vec<f64> = (0..xs2.len()).map(|_| rng.uniform(0.25, 0.6)).collect();
                let ph = npmath::cumsum(&u);
                let lim = total - stop_by;
                let mut k = Vec::new();
                for i in 0..xs2.len() {
                    let nn = norm(gx[i], gy[i]);
                    let nn = if nn >= 1e-9 || nn.is_nan() { nn } else { 1e-9 };
                    let (nvx, nvy) = (-gy[i] / nn, gx[i] / nn);
                    let hp = hh[i] - pen;
                    let off = 0.55 * (if hp >= 0.0 || hp.is_nan() { hp } else { 0.0 }) * pyfloat::sin(ph[i]);
                    if xs2[i] <= lim {
                        k.push((c[i].0 + nvx * off, c[i].1 + nvy * off));
                    }
                }
                if k.len() >= 2 {
                    out.push(ink(k, false, false));
                }
            }
        }
    }
    Ok(out)
    }).collect();
    let mut out = Vec::new();
    for r in per {
        out.extend(r?);
    }
    Ok(out)
}
