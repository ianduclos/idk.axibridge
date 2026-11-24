//! The ccolour writer's morphing voices (Synthesis slice C2; the same files sit in the Gesture
//! Studies kit): `voices_gmorph.py` (`gmorph`: one hand whose grammar dials move along the line),
//! `voices_handover.py` (`morph_handover`: hand A becomes hand B one feature at a time) and
//! `voices_passage.py` (`passage`: one line through many hands, in sections).
//!
//! Only what reaches the drawing is built: points, channels and meta "voices". The token logs,
//! section tables and segment logs Python keeps in meta (`gmorph`, `handover`, `passage`) are read
//! by no relation, renderer or the played summary, so they are not reproduced.
//!
//! Numbers as Python computes them: `x ** 2` of a Python float is libm `pow` (rule 4), numpy's
//! element-wise `exp cos sin arctan` are libm (rule 35), `np.mean` / `np.sum` pairwise (rule 36),
//! `Generator.choice(k, p=)` through `Rng::choice_p`.

use std::f64::consts::PI;
use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::handdrift::{self, continuity, stroke_length, tok_corner, tok_seg, Grammar, Kind, Tok, END_FIT, MAX_RUN,
                       MAX_TOKENS, P_FOLLOW, START};
use super::kit::{fitted, Ctx, Mark, Tag};
use super::npmath;
use super::nprandom::Rng;

fn f(p: &Map<String, Value>, k: &str) -> f64 {
    p[k].as_f64().unwrap()
}

/// A schedule param: None for null, else its floats.
fn knots(p: &Map<String, Value>, k: &str) -> Option<Vec<f64>> {
    p.get(k).and_then(Value::as_array).map(|a| a.iter().map(|x| x.as_f64().unwrap_or(f64::NAN)).collect())
}

/// `np.sign` of a float.
fn sign(x: f64) -> f64 {
    if x > 0.0 {
        1.0
    } else if x < 0.0 {
        -1.0
    } else {
        x
    }
}

/// `np.clip` of a scalar (`_NPY_CLIP`: `min(max(x, lo), hi)`).
fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    let m = if x >= lo || x.is_nan() { x } else { lo };
    if m <= hi || m.is_nan() { m } else { hi }
}

// ---------------------------------------------------------------------------
// gmorph
// ---------------------------------------------------------------------------

/// The dials' schedules (`sched`): None = the hand's own.
#[derive(Clone, Default)]
pub(crate) struct Sched {
    pub span: Option<Vec<f64>>,
    pub turn: Option<Vec<f64>>,
    pub corners: Option<Vec<f64>>,
    pub sharp: Option<Vec<f64>>,
    pub sign: Option<Vec<f64>>,
    pub gain: Option<Vec<f64>>,
    pub pull: Option<Vec<f64>>,
}

/// `schedule(knots, u)` for a non-empty knot list, at each u.
fn schedule(k: &[f64], u: &[f64]) -> Vec<f64> {
    let mut pairs: Vec<(f64, f64)> = k.chunks(2).map(|c| (c[0], c[1])).collect();
    // np.argsort(kind="stable") of the knot u's
    pairs.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap_or(std::cmp::Ordering::Equal));
    let n = pairs.len();
    if n == 1 {
        return vec![pairs[0].1; u.len()];
    }
    u.iter().map(|&x| {
        let r = pairs.partition_point(|p| p.0 <= x) as i64;
        let j = (r - 1).clamp(0, n as i64 - 2) as usize;
        let (u0, v0) = pairs[j];
        let (u1, v1) = pairs[j + 1];
        let span = { let d = u1 - u0; if d >= 1e-9 || d.is_nan() { d } else { 1e-9 } };
        let fr = clip((x - u0) / span, 0.0, 1.0);
        let fr = 0.5 - 0.5 * pyfloat::cos(PI * fr);
        v0 + (v1 - v0) * fr
    }).collect()
}

/// `_at(knots, u, default)`: None/empty knots give `default`.
fn at(k: &Option<Vec<f64>>, u: f64, default: Option<f64>) -> Option<f64> {
    match k {
        Some(k) if !k.is_empty() => Some(schedule(k, &[u])[0]),
        _ => default,
    }
}

/// `hand_tables(g)`: a hand's sorted segment lengths, turnings and corner angles.
pub(crate) struct Tables {
    pub segl: Vec<f64>,
    pub turn: Vec<f64>,
    pub corner: Vec<f64>,
    pub corner_share: f64,
}

fn sorted(mut v: Vec<f64>) -> Vec<f64> {
    v.sort_by(|a, b| a.partial_cmp(b).unwrap_or(std::cmp::Ordering::Equal));
    v
}

pub(crate) fn hand_tables(g: &Grammar) -> Tables {
    let segs = || g.strokes.iter().flatten().filter(|t| t.kind != Kind::Corner);
    let segl = sorted(segs().map(|t| t.a).collect());
    let turn = sorted(segs().map(|t| (0.5 * (t.k0 + t.k1) * t.a).abs()).collect());
    let corner = sorted(g.strokes.iter().flatten().filter(|t| t.kind == Kind::Corner).map(|t| t.a.abs()).collect());
    let corner_share = corner.len() as f64 / (corner.len() + segl.len()).max(1) as f64;
    Tables { segl, turn, corner, corner_share }
}

/// `_q(sorted_vals, x)`.
fn q(v: &[f64], x: f64) -> f64 {
    if v.is_empty() {
        return 0.5;
    }
    v.partition_point(|&a| a < x) as f64 / v.len() as f64
}

/// `_realised(prev, kind, p)`: (length, turning) after the chain's κ-continuity.
fn realised(prev: Option<&Tok>, kind: Kind, p: &[f64]) -> (f64, f64) {
    let (l, k0, k1) = (p[0], p[1], p[2]);
    let kj = prev.filter(|t| t.kind.is_seg()).map(|t| t.k1);
    match kj {
        Some(kj) if kind != Kind::Arc => {
            if kind == Kind::Line {
                (l, (0.5 * kj * l).abs())
            } else {
                (l, (0.5 * (kj + k1) * l).abs())
            }
        }
        _ => (l, (0.5 * (k0 + k1) * l).abs()),
    }
}

/// `exp(-0.5 * ((a - b) / focus) ** 2)` with Python floats (`**` is libm pow).
fn gauss(a: f64, b: f64, focus: f64) -> f64 {
    handdrift::libm_exp(-0.5 * pyfloat::pow((a - b) / focus, 2.0))
}

/// `_weights(tab, span, turn, corners, focus, prev, sharp)` applied to one proposal list.
#[allow(clippy::too_many_arguments)]
fn weights(tab: &Tables, span: Option<f64>, turn: Option<f64>, corners: f64, focus: f64, prev: Option<&Tok>,
           sharp: Option<f64>, kinds: &[Kind], pars: &[&[f64]]) -> Vec<f64> {
    let mut w = vec![1.0; kinds.len()];
    let seg: Vec<bool> = kinds.iter().map(|&k| k != Kind::Corner).collect();
    for (i, (&k, p)) in kinds.iter().zip(pars).enumerate() {
        if k == Kind::Corner {
            continue;
        }
        let (l, tr) = realised(prev, k, p);
        if let Some(sp) = span {
            w[i] *= gauss(q(&tab.segl, l), sp, focus);
        }
        if let Some(tu) = turn {
            w[i] *= gauss(q(&tab.turn, tr), tu, focus);
        }
    }
    let ws: Vec<f64> = w.iter().zip(&seg).filter(|(_, &s)| s).map(|(v, _)| *v).collect();
    let base = if ws.is_empty() { 1.0 } else { npmath::mean(&ws) };
    let cw = corners * pyfloat::max(base, 0.05);
    let ci: Vec<usize> = (0..kinds.len()).filter(|&i| !seg[i]).collect();
    for &i in &ci {
        w[i] = cw;
    }
    if let Some(sh) = sharp {
        if !ci.is_empty() {
            let gc: Vec<f64> = ci.iter().map(|&i| gauss(q(&tab.corner, pars[i][0].abs()), sh, focus)).collect();
            let m = pyfloat::max(npmath::mean(&gc), 1e-6);
            for (&i, g) in ci.iter().zip(&gc) {
                w[i] *= g / m;
            }
        }
    }
    w.into_iter().map(|v| if v >= 0.0 || v.is_nan() { v } else { 0.0 }).collect()
}

/// `_signed(tok, want)`.
fn signed(t: Tok, want: f64) -> Tok {
    let km = 0.5 * (t.k0 + t.k1);
    let side = if km.abs() > 1e-9 { sign(km) } else { sign(t.k1) };
    if t.kind == Kind::Line || side == 0.0 || side == want {
        return t;
    }
    tok_seg(t.kind, t.a, -t.k0, -t.k1)
}

/// `morph_tokens(g, rng, length=, sched=, focus=, knn=, tab=, loop_rad=)` (tokens only).
pub(crate) fn morph_tokens(g: &Grammar, rng: &mut Rng, length: f64, sched: &Sched, focus: f64, knn: usize,
                           tab: &Tables, loop_rad: f64) -> Vec<Tok> {
    let mut toks: Vec<Tok> = Vec::new();
    let mut s_done = 0.0;
    let mut last_sign = 1.0;
    let mut coil = 0.0;
    let ls: Vec<f64> = if g.stroke_lengths.is_empty() { vec![0.1] } else { g.stroke_lengths.clone() };
    let mut guard = 0;
    while s_done < length - 1e-6 && guard < 4000 {
        guard += 1;
        let l_ = ls[rng.integers(ls.len() as u64) as usize];
        let big_l = pyfloat::max(pyfloat::min(l_, length - s_done), 1e-3);
        let (mut p2, mut p1) = (START, START);
        let mut chunk: Vec<Tok> = Vec::new();
        let mut s = 0.0;
        let mut rec: Option<usize> = None;
        let mut run = 0usize;
        let mut draws = 0;
        while draws < 4 * MAX_TOKENS && chunk.len() < MAX_TOKENS {
            draws += 1;
            let u = pyfloat::min((s_done + s) / length, 1.0);
            let span = at(&sched.span, u, None);
            let turn = at(&sched.turn, u, None);
            let cor = at(&sched.corners, u, Some(1.0)).unwrap();
            let sgn = at(&sched.sign, u, Some(0.0)).unwrap();
            let shp = at(&sched.sharp, u, None);
            let prevtok: Option<Tok> = chunk.last().or(toks.last()).copied();
            let ruled = sgn != 0.0 && rng.random() < sgn.abs();
            let want = if sgn > 0.0 || coil >= loop_rad { -last_sign } else { last_sign };
            let wprev = if ruled { None } else { prevtok };
            let cmax = pyfloat::max(cor, 0.0);
            let wf = |kinds: &[Kind], pars: &[&[f64]]| weights(tab, span, turn, cmax, focus, wprev.as_ref(), shp, kinds, pars);
            let (kind, p, rec_) = g.draw_knn(&p2, &p1, s, big_l, rng, rec,
                                             if run < MAX_RUN { P_FOLLOW } else { 0.0 }, knn, Some(&wf));
            run = if rec.is_some_and(|r| rec_ == r + 1) { run + 1 } else { 0 };
            rec = Some(rec_);
            let tok = if kind == Kind::Corner {
                if chunk.is_empty() && toks.is_empty() {
                    continue;
                }
                let prev = chunk.last().or(toks.last()).unwrap();
                if prev.kind == Kind::Corner || cor <= 0.0 {
                    continue;
                }
                let mut ang = p[0];
                if ruled {
                    ang = want * ang.abs();
                }
                tok_corner(ang)
            } else if ruled {
                signed(tok_seg(kind, p[0], p[1], p[2]), want)
            } else {
                let mut tok = tok_seg(kind, p[0], p[1], p[2]);
                if let Some(pt) = prevtok.filter(|t| t.kind.is_seg()) {
                    let (newprev, t2) = continuity(&pt, tok, chunk.is_empty());
                    tok = t2;
                    if let (false, Some(np)) = (chunk.is_empty(), newprev) {
                        *chunk.last_mut().unwrap() = np;
                    }
                }
                tok
            };
            if tok.kind != Kind::Corner && s + tok.a >= big_l {
                let frac = pyfloat::max(big_l - s, 1e-9) / tok.a;
                if frac < END_FIT && chunk.last().is_some_and(|t| t.kind.is_seg()) {
                    let pv = *chunk.last().unwrap();
                    *chunk.last_mut().unwrap() = tok_seg(pv.kind, pv.a + pyfloat::max(big_l - s, 0.0), pv.k0, pv.k1);
                } else {
                    chunk.push(tok_seg(tok.kind, tok.a * frac, tok.k0, tok.k0 + (tok.k1 - tok.k0) * frac));
                }
                break;
            }
            chunk.push(tok);
            if tok.kind != Kind::Corner {
                s += tok.a;
                let tr = 0.5 * (tok.k0 + tok.k1) * tok.a;
                if tr.abs() > 1e-3 {
                    coil = if sign(tr) == last_sign { coil + tr.abs() } else { tr.abs() };
                    last_sign = sign(tr);
                }
            } else if tok.a.abs() > 1e-9 {
                coil = if sign(tok.a) == last_sign { coil + tok.a.abs() } else { tok.a.abs() };
                last_sign = sign(tok.a);
            }
            p2 = if chunk.len() >= 2 { chunk[chunk.len() - 2] } else { p1 };
            p1 = chunk[chunk.len() - 1];
        }
        while chunk.last().is_some_and(|t| t.kind == Kind::Corner) {
            chunk.pop();
        }
        if chunk.is_empty() {
            continue;
        }
        s_done += stroke_length(&chunk);
        toks.extend(chunk);
    }
    toks
}

/// `integrate(toks, scale_mm=, step=, sched=, length=, pull0=, hold=)`: (points, u per point).
fn integrate(toks: &[Tok], r: f64, step: f64, sched: &Sched, length: f64, pull0: f64, hold: f64) -> (Vec<Pt>, Vec<f64>) {
    let (mut th, mut x, mut y, mut s) = (0.0f64, 0.0f64, 0.0f64, 0.0f64);
    let mut pts = vec![(x, y)];
    let mut us = vec![0.0];
    let ltot = pyfloat::max(length * r, 1e-9);
    for t in toks {
        if t.kind == Kind::Corner {
            th += t.a;
            continue;
        }
        let lmm = t.a * r;
        let n = ((lmm / step).ceil() as i64).max(1);
        let h = lmm / n as f64;
        for i in 0..n {
            let fr = (i as f64 + 0.5) / n as f64;
            let k = (t.k0 + (t.k1 - t.k0) * fr) / r;
            let u = pyfloat::min(s / ltot, 1.0);
            let gain = at(&sched.gain, u, Some(1.0)).unwrap();
            let pull = at(&sched.pull, u, Some(pull0)).unwrap();
            let tgt = -(hold * y).atan();
            th += h * (gain * k - pull * pyfloat::sin(th - tgt));
            x += h * pyfloat::cos(th);
            y += h * pyfloat::sin(th);
            s += h;
            pts.push((x, y));
            us.push(pyfloat::min(s / ltot, 1.0));
        }
    }
    (pts, us)
}

/// voice `gmorph`.
pub fn gmorph(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let hand = v["hand"].as_str().unwrap();
    let g = ctx.use_hand(hand)?;
    let sched = Sched {
        span: knots(v, "span"),
        turn: knots(v, "turn"),
        corners: knots(v, "corners"),
        sharp: knots(v, "sharp"),
        sign: knots(v, "sign"),
        gain: knots(v, "gain"),
        pull: knots(v, "pull"),
    };
    let r = knots(v, "r");
    for k in ["span", "turn", "corners", "sharp", "sign", "gain", "pull", "r"] {
        if knots(v, k).is_some_and(|x| x.len() % 2 == 1) {
            return Err(format!("gmorph: {k} is a flat list of (u, value) pairs"));
        }
    }
    let mut rng = ctx.rng(&[Tag::Str("chain")]);
    let tab = hand_tables(&g);
    let toks = morph_tokens(&g, &mut rng, f(v, "length"), &sched, f(v, "focus"), v["knn"].as_i64().unwrap() as usize,
                            &tab, f(v, "loop_rad"));
    let total = stroke_length(&toks);
    let (pts, u) = integrate(&toks, f(v, "scale_mm"), f(v, "step"), &sched, total, f(v, "pull0"), f(v, "hold"));
    let rch = r.filter(|k| !k.is_empty()).map(|k| schedule(&k, &u).into_iter().map(|x| clip(x, 0.0, 2.0)).collect());
    let mut ms = fitted(vec![(pts, None, None)], ctx.box_);
    ms[0].ch.insert("u".into(), u);
    if let Some(rc) = rch {
        ms[0].ch.insert("r".into(), rc);
    }
    ms[0].meta.voices = Some(Arc::new(vec![hand.to_string()]));
    Ok(ms)
}


// ---------------------------------------------------------------------------
// morph_handover
// ---------------------------------------------------------------------------

/// `FEATURES`, in this order.
pub(crate) const FEATURES: [&str; 4] = ["corner", "bend", "turn", "length"];

/// A segment carrying the corner before it (`segments`' dicts).
#[derive(Clone, Copy, Debug)]
pub(crate) struct Seg {
    pub corner: Option<f64>,
    pub kind: Kind,
    pub l: f64,
    pub k0: f64,
    pub k1: f64,
    pub sgn: f64,
}

/// `segments(toks)`.
pub(crate) fn segments(toks: &[Tok]) -> Vec<Seg> {
    let mut out = Vec::new();
    let mut pend: Option<f64> = None;
    let mut sg = 1.0;
    for t in toks {
        if t.kind == Kind::Corner {
            pend = Some(t.a);
            continue;
        }
        let net = 0.5 * (t.k0 + t.k1) * t.a;
        if net.abs() > 0.02 {
            sg = if net > 0.0 { 1.0 } else { -1.0 };
        } else if let Some(p) = pend.filter(|&p| p != 0.0) {
            sg = if p > 0.0 { 1.0 } else { -1.0 };
        }
        out.push(Seg { corner: pend, kind: t.kind, l: t.a, k0: t.k0, k1: t.k1, sgn: sg });
        pend = None;
    }
    out
}

/// `stream(g, rng, n)`: n segments of hand g's own chain, run stroke by stroke.
pub(crate) fn stream(g: &Grammar, rng: &mut Rng, n: usize) -> Result<Vec<Seg>, String> {
    let mut out: Vec<Seg> = Vec::new();
    let mut tries = 0;
    while out.len() < n && tries < 200 {
        tries += 1;
        let l = if g.stroke_lengths.is_empty() { 0.1 } else { g.stroke_lengths[rng.integers(g.stroke_lengths.len() as u64) as usize] };
        let toks = handdrift::generate_tokens_fit(g, rng, pyfloat::max(l, 1e-3), P_FOLLOW, END_FIT);
        out.extend(segments(&toks));
    }
    if out.is_empty() {
        // Python's fallback segment has no "sgn": compose raises KeyError on it
        return Err("KeyError: 'sgn' (a hand's chain gave no segment)".into());
    }
    while out.len() < n {
        let take = (n - out.len()).min(out.len());
        let ext = out[..take].to_vec();
        out.extend(ext);
    }
    out.truncate(n);
    Ok(out)
}

/// `compose(a, b, src)` of handover (two hands) and passage (N hands): each feature from
/// `pick(feature index)`.
fn compose_with(pick: &dyn Fn(usize) -> Seg) -> Seg {
    let c = pick(1);
    let l = pick(3).l;
    let sg = pick(2).sgn;
    let r = c.l / pyfloat::max(l, 1e-9);
    let net = c.k0 + c.k1;
    let flip = sg * if net < 0.0 { -1.0 } else { 1.0 };
    Seg { corner: pick(0).corner.map(|x| x.abs() * sg), kind: c.kind, l, k0: c.k0 * r * flip, k1: c.k1 * r * flip, sgn: sg }
}

/// `average(a, b, w)` (mode `average`, the control blend).
fn average(a: &Seg, b: &Seg, w: f64) -> Seg {
    let (la, lb) = (a.l, b.l);
    let l = handdrift::libm_exp((1.0 - w) * handdrift::libm_log(pyfloat::max(la, 1e-9))
        + w * handdrift::libm_log(pyfloat::max(lb, 1e-9)));
    let k0 = ((1.0 - w) * a.k0 * la + w * b.k0 * lb) / l;
    let k1 = ((1.0 - w) * a.k1 * la + w * b.k1 * lb) / l;
    let ca = a.corner.filter(|&c| c != 0.0).unwrap_or(0.0);
    let cb = b.corner.filter(|&c| c != 0.0).unwrap_or(0.0);
    let c = (1.0 - w) * ca + w * cb;
    let mut kind = if w < 0.5 { a.kind } else { b.kind };
    if kind == Kind::Line && k0.abs() + k1.abs() > 1e-9 {
        kind = Kind::Clothoid;
    }
    Seg { corner: if c.abs() > 1e-3 { Some(c) } else { None }, kind, l, k0, k1, sgn: if k0 + k1 >= 0.0 { 1.0 } else { -1.0 } }
}

/// `to_tokens(segs, first)`.
pub(crate) fn to_tokens(segs: &[Seg], first: bool) -> Vec<Tok> {
    let mut out = Vec::new();
    for (i, s) in segs.iter().enumerate() {
        if let Some(c) = s.corner {
            if !(first && i == 0) {
                out.push(tok_corner(c));
            }
        }
        out.push(tok_seg(s.kind, s.l, s.k0, s.k1));
    }
    out
}

/// `share_b(u, w0, w1, ease)`.
pub(crate) fn share_b(u: f64, w0: f64, w1: f64, ease: f64) -> f64 {
    if u <= w0 {
        return 0.0;
    }
    if u >= w1 {
        return 1.0;
    }
    pyfloat::pow((u - w0) / pyfloat::max(w1 - w0, 1e-9), ease)
}

/// `step_switch(state, p, run, rng)`.
pub(crate) fn step_switch(state: u8, p: f64, run: f64, rng: &mut Rng) -> u8 {
    if p <= 0.0 {
        return 0;
    }
    if p >= 1.0 {
        return 1;
    }
    if state == 0 {
        return if rng.random() < p / run { 1 } else { 0 };
    }
    if rng.random() < (1.0 - p) / run { 0 } else { 1 }
}

/// `rows_path(rows, inset)`.
pub(crate) fn rows_path(rows: i64, inset: f64) -> Vec<f64> {
    let mut pts = Vec::new();
    for r in 0..rows {
        let y = (r as f64 + 0.5) / rows as f64;
        let (a, b) = if r % 2 == 0 { (inset, 1.0 - inset) } else { (1.0 - inset, inset) };
        pts.extend([a, y, b, y]);
    }
    pts
}

/// `np.linalg.norm` of a 2-vector, `ddot` (`accel::norm`).
fn n1(x: f64, y: f64) -> f64 {
    super::accel::norm(&[x, y])
}

/// `np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]` (rows unfused).
pub(crate) fn arclen(p: &[Pt]) -> Vec<f64> {
    let mut out = Vec::with_capacity(p.len());
    out.push(0.0);
    let mut c = 0.0;
    for (i, w) in p.windows(2).enumerate() {
        let (a, b) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        let d = (a * a + b * b).sqrt();
        c = if i == 0 { d } else { c + d };
        out.push(c);
    }
    out
}

/// `_dense(path, box, step=0.5)`: (points, cumulative length).
pub(crate) fn dense(path: &[f64], bx: [f64; 4]) -> (Vec<Pt>, Vec<f64>) {
    let step = 0.5;
    let [x0, y0, w, h] = bx;
    let q: Vec<Pt> = path.chunks(2).map(|c| (c[0] * w + x0, c[1] * h + y0)).collect();
    let mut out = vec![q[0]];
    for ab in q.windows(2) {
        let (a, b) = (ab[0], ab[1]);
        let (dx, dy) = (b.0 - a.0, b.1 - a.1);
        let n = ((n1(dx, dy) / step).ceil() as i64).max(1);
        for j in 1..=n {
            let t = j as f64 / n as f64;
            out.push((a.0 + dx * t, a.1 + dy * t));
        }
    }
    let c = arclen(&out);
    (out, c)
}

/// `np.searchsorted(a, x)` (side left).
fn ss_left(a: &[f64], x: f64) -> usize {
    a.partition_point(|&v| v < x)
}

/// cKDTree over a slice of points, for `query(q, k=1)`: the exact distance (scipy's
/// `sqrt(fma(dy, dy, dx * dx))`) and the index, an exact tie going to the lower position in
/// `tree.indices` (synrel trap 7; the tree's order is built only when a tie happens).
pub(crate) struct Nearest<'a> {
    pts: &'a [Pt],
    rank: std::cell::OnceCell<Vec<usize>>,
}

impl<'a> Nearest<'a> {
    pub fn new(pts: &'a [Pt]) -> Nearest<'a> {
        Nearest { pts, rank: std::cell::OnceCell::new() }
    }

    fn d(&self, q: Pt, i: usize) -> f64 {
        let p = self.pts[i];
        let (dx, dy) = (q.0 - p.0, q.1 - p.1);
        dy.mul_add(dy, dx * dx).sqrt()
    }

    pub fn dist(&self, q: Pt) -> f64 {
        let mut b = f64::INFINITY;
        for i in 0..self.pts.len() {
            let d = self.d(q, i);
            if d < b {
                b = d;
            }
        }
        b
    }

    pub fn query(&self, q: Pt) -> (f64, usize) {
        let mut best = (f64::INFINITY, 0usize);
        let mut tie = false;
        for i in 0..self.pts.len() {
            let d = self.d(q, i);
            if d < best.0 {
                best = (d, i);
                tie = false;
            } else if d == best.0 {
                tie = true;
            }
        }
        if tie {
            let rank = self.rank.get_or_init(|| {
                let mut r = vec![0usize; self.pts.len()];
                for (k, &i) in super::kdtree::KdOrder::new(self.pts.to_vec()).idx.iter().enumerate() {
                    r[i] = k;
                }
                r
            });
            for i in 0..self.pts.len() {
                if self.d(q, i) == best.0 && rank[i] < rank[best.1] {
                    best.1 = i;
                }
            }
        }
        best
    }
}

/// "Is the nearest of the first `n` points closer than `r`" against a growing line (cKDTree's
/// distance; only the comparison is read): points in cells `r` wide, so a hit is in the 9 cells
/// around the query.
pub(crate) struct Crowd {
    cell: f64,
    cells: crate::fasthash::FxHashMap<(i64, i64), Vec<u32>>,
    pts: Vec<Pt>,
}

impl Crowd {
    pub fn new(r: f64) -> Crowd {
        Crowd { cell: r.max(1e-6), cells: Default::default(), pts: Vec::new() }
    }

    fn key(&self, p: Pt) -> (i64, i64) {
        ((p.0 / self.cell).floor() as i64, (p.1 / self.cell).floor() as i64)
    }

    pub fn push(&mut self, p: Pt) {
        let k = self.key(p);
        self.cells.entry(k).or_default().push(self.pts.len() as u32);
        self.pts.push(p);
    }

    pub fn within(&self, q: Pt, r: f64, n: usize) -> bool {
        let (cx, cy) = self.key(q);
        for ix in cx - 1..=cx + 1 {
            for iy in cy - 1..=cy + 1 {
                if let Some(v) = self.cells.get(&(ix, iy)) {
                    for &i in v {
                        if (i as usize) < n {
                            let p = self.pts[i as usize];
                            let (dx, dy) = (q.0 - p.0, q.1 - p.1);
                            if dy.mul_add(dy, dx * dx).sqrt() < r {
                                return true;
                            }
                        }
                    }
                }
            }
        }
        false
    }
}

/// `float(np.sum(np.clip(lo - p, 0, None) + np.clip(p - hi, 0, None)))`.
fn outside(p: &[Pt], lo: Pt, hi: Pt) -> f64 {
    let pos = |x: f64| if x >= 0.0 || x.is_nan() { x } else { 0.0 };
    let v: Vec<f64> = p.iter().flat_map(|&(x, y)| [pos(lo.0 - x) + pos(x - hi.0), pos(lo.1 - y) + pos(y - hi.1)]).collect();
    npmath::sum(&v)
}

/// The per-segment arc-length ends of `tokens_to_points`' segments (`segs[i]["s1"]`).
fn seg_ends(toks: &[Tok], r: f64) -> Vec<f64> {
    let mut s = 0.0;
    let mut out = Vec::new();
    for t in toks.iter().filter(|t| t.kind != Kind::Corner) {
        s += t.a * r;
        out.push(s);
    }
    out
}

#[derive(Clone, Copy, PartialEq)]
enum HMode {
    Features,
    Tokens,
    Average,
}

/// voice `morph_handover`.
pub fn morph_handover(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let order = v["order"].as_str().unwrap();
    let fs: Vec<&str> = order.split(',').map(str::trim).filter(|x| !x.is_empty()).collect();
    let mut seen = std::collections::HashSet::new();
    if fs.is_empty() || !fs.iter().all(|x| seen.insert(*x)) || fs.iter().any(|x| !FEATURES.contains(x)) {
        return Err(format!("morph_handover: order names features of ('corner', 'bend', 'turn', 'length'), each at most once, got {order:?}"));
    }
    let fidx: Vec<usize> = fs.iter().map(|x| FEATURES.iter().position(|f| f == x).unwrap()).collect();
    let windows = knots(v, "windows").unwrap_or_default();
    let wn: Vec<f64> = if windows.is_empty() {
        let k = fs.len();
        let (gap, lo, hi) = (0.06, 0.1, 0.92);
        let span = (hi - lo - gap * (k as f64 - 1.0)) / k as f64;
        (0..k).flat_map(|i| { let a = lo + i as f64 * (span + gap); [a, a + span] }).collect()
    } else {
        windows
    };
    if wn.len() != 2 * fs.len() || (0..fs.len()).any(|i| wn[2 * i] > wn[2 * i + 1]) {
        return Err("morph_handover: windows are start, end pairs (start ≤ end), one per feature".into());
    }
    let route = knots(v, "route").unwrap_or_default();
    let path = if route.is_empty() { rows_path(v["rows"].as_i64().unwrap(), 0.03) } else { route };
    if path.len() < 4 || path.len() % 2 == 1 {
        return Err("morph_handover: route is x, y pairs, at least two".into());
    }
    let hands: Vec<&str> = v["hands"].as_array().unwrap().iter().map(|h| h.as_str().unwrap()).collect();
    let ga = ctx.use_hand(hands[0])?;
    let gb = ctx.use_hand(hands[1])?;
    let mode = match v["mode"].as_str().unwrap() {
        "tokens" => HMode::Tokens,
        "average" => HMode::Average,
        _ => HMode::Features,
    };
    let (pts, ch) = grow_handover(&ga, &gb, ctx.seed, ctx.box_, f(v, "R_mm"), &fidx, &wn, f(v, "ease"), f(v, "run"),
                                  &path, f(v, "ahead"), f(v, "band"), v["chunk"].as_i64().unwrap() as usize,
                                  v["K"].as_i64().unwrap() as usize, f(v, "pull"), f(v, "clear"), f(v, "step"),
                                  f(v, "max_mm"), mode)?;
    let mut m = Mark::new(pts);
    m.ch = ch;
    m.meta.voices = Some(Arc::new(hands.iter().map(|h| h.to_string()).collect()));
    Ok(vec![m])
}

/// `grow_handover(gA, gB, ...)`: (points, channels).
#[allow(clippy::too_many_arguments)]
fn grow_handover(ga: &Grammar, gb: &Grammar, seed: i64, bx: [f64; 4], r_mm: f64, order: &[usize], windows: &[f64],
                 ease: f64, run: f64, path: &[f64], ahead: f64, band: f64, chunk: usize, kk: usize, pull: f64,
                 clear: f64, step: f64, max_mm: f64, mode: HMode)
                 -> Result<(Vec<Pt>, std::collections::BTreeMap<String, Vec<f64>>), String> {
    use super::nprandom::SeedItem;
    let mut rng = Rng::from_items(&[SeedItem::Int(seed as u128), SeedItem::Int(0x4A4D0)]);
    let mut win: [Option<(f64, f64)>; 4] = [None; 4];
    for (i, &f) in order.iter().enumerate() {
        win[f] = Some((windows[2 * i], windows[2 * i + 1]));
    }
    let last = win[order[order.len() - 1]].unwrap();
    let win: [(f64, f64); 4] = [0, 1, 2, 3].map(|f| win[f].unwrap_or(last));
    // min / max over the dict's values in insertion order (listed features first, then the rest)
    let ins: Vec<usize> = order.iter().copied().chain((0..4).filter(|f| !order.contains(f))).collect();
    let mut span = (win[ins[0]].0, win[ins[0]].1);
    for &f in &ins[1..] {
        span.0 = pyfloat::min(span.0, win[f].0);
        span.1 = pyfloat::max(span.1, win[f].1);
    }
    let [x0, y0, w, h] = bx;
    let (lo, hi) = ((x0, y0), (x0 + w, y0 + h));
    let (q, c) = dense(path, bx);
    let lp = c[c.len() - 1];
    let mut pos = q[0];
    let j1 = ss_left(&c, pyfloat::min(ahead, lp));
    let mut heading = (q[j1].1 - pos.1).atan2(q[j1].0 - pos.0);
    let mut state = [0u8; 4];
    let mut drawn = Crowd::new(clear);
    drawn.push(pos);
    let mut all: Vec<Pt> = vec![pos];
    let mut chans: [Vec<f64>; 4] = [vec![0.0], vec![0.0], vec![0.0], vec![0.0]];
    let mut chv: Vec<f64> = vec![0.0];
    let (mut s_done, mut v_mm, mut first) = (0.0f64, 0.0f64, true);
    let lag = ((3.0 * clear / step) as i64).max(4) as usize;
    let mut n_chunks = 0;
    while v_mm < lp - 0.3 * ahead && s_done < max_mm && n_chunks < 4000 {
        n_chunks += 1;
        let nd = all.len();
        let tree = nd > 2 * lag;
        let i0 = ss_left(&c, pyfloat::max(v_mm - 2.0 * ahead, 0.0));
        let i1 = (ss_left(&c, pyfloat::min(v_mm + 4.0 * ahead, lp)) + 1).min(q.len());
        let near = Nearest::new(&q[i0..i1]);
        let tgt = q[ss_left(&c, v_mm + ahead).min(q.len() - 1)];
        let u = v_mm / lp;
        let mut best: Option<(f64, Vec<Tok>, Vec<Pt>, Vec<[u8; 4]>, [u8; 4])> = None;
        for _ in 0..kk {
            let sa = stream(ga, &mut rng, chunk)?;
            let sb = stream(gb, &mut rng, chunk)?;
            let mut st = state;
            let mut srcs = Vec::with_capacity(chunk);
            let mut segs = Vec::with_capacity(chunk);
            for i in 0..chunk {
                match mode {
                    HMode::Features => {
                        for f in 0..4 {
                            st[f] = step_switch(st[f], share_b(u, win[f].0, win[f].1, ease), run, &mut rng);
                        }
                        let src = st;
                        segs.push(compose_with(&|k| if src[k] != 0 { sb[i] } else { sa[i] }));
                    }
                    HMode::Tokens => {
                        let x = step_switch(st[1], share_b(u, span.0, span.1, ease), run, &mut rng);
                        st = [x; 4];
                        segs.push(if x != 0 { sb[i] } else { sa[i] });
                    }
                    HMode::Average => {
                        let wv = share_b(u, span.0, span.1, 1.0);
                        st = [(wv >= 0.5) as u8; 4];
                        segs.push(average(&sa[i], &sb[i], wv));
                    }
                }
                srcs.push(st);
            }
            let toks = to_tokens(&segs, first);
            let p = handdrift::tokens_to_points(&toks, r_mm, pos, heading, step);
            let out = outside(&p, lo, hi) / r_mm;
            let crowd = if tree {
                let hits = p.iter().filter(|&&x| drawn.within(x, clear, nd - lag)).count();
                hits as f64 / p.len() as f64
            } else {
                0.0
            };
            let dv: Vec<f64> = p.iter().map(|&x| { let d = near.dist(x) - band; if d >= 0.0 || d.is_nan() { d } else { 0.0 } }).collect();
            let stray = npmath::mean(&dv) / r_mm;
            let last = p[p.len() - 1];
            let d = n1(last.0 - tgt.0, last.1 - tgt.1) / r_mm;
            let score = 50.0 * out + 2.0 * crowd + 20.0 * stray + pull * d + 0.05 * rng.random();
            if best.as_ref().is_none_or(|b| score < b.0) {
                best = Some((score, toks, p, srcs, st));
            }
        }
        let (_, toks, p, srcs, st) = best.unwrap();
        state = st;
        let sp = arclen(&p);
        let s1 = seg_ends(&toks, r_mm);
        for &s in &sp[1..] {
            let jj = ss_left(&s1, s).min(srcs.len() - 1);
            for f in 0..4 {
                chans[f].push(srcs[jj][f] as f64);
            }
            chv.push(u);
        }
        for &x in &p[1..] {
            drawn.push(x);
            all.push(x);
        }
        heading = handdrift::end_heading(&toks, heading);
        pos = p[p.len() - 1];
        s_done += sp[sp.len() - 1];
        let (_, jn) = near.query(pos);
        v_mm = pyfloat::max(v_mm, c[i0 + jn]);
        first = false;
    }
    let mut ch = std::collections::BTreeMap::new();
    let n = all.len();
    let stage: Vec<f64> = (0..n).map(|i| 0.0 + chans[0][i] + chans[1][i] + chans[2][i] + chans[3][i]).collect();
    ch.insert("voice".to_string(), stage.iter().map(|&s| if s > 2.0 { 1.0 } else { 0.0 }).collect());
    ch.insert("stage".to_string(), stage);
    for (f, v) in FEATURES.iter().zip(chans) {
        ch.insert(format!("src_{f}"), v);
    }
    ch.insert("handover_u".to_string(), chv);
    Ok((all, ch))
}

// ---------------------------------------------------------------------------
// passage
// ---------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Debug)]
enum PK {
    Hold,
    Glide,
    Jolt,
    Split,
    Many,
    Recall,
}

impl PK {
    /// `SECTION_CODES`
    fn code(self) -> f64 {
        match self {
            PK::Hold => 0.0,
            PK::Glide => 1.0,
            PK::Jolt => 2.0,
            PK::Split => 3.0,
            PK::Many => 4.0,
            PK::Recall => 5.0,
        }
    }
}

/// `_new_plan`'s dict.
#[derive(Clone, Debug)]
struct Plan {
    id: usize,
    kind: PK,
    count: i64,
    target: usize,
    pool: Vec<usize>,
    base: [usize; 4],
    from: [usize; 4],
    order: [usize; 4],
    /// (turn, span, sign)
    dials: Option<[f64; 3]>,
    align: bool,
}

/// `character_distances(grammars, tables)`: the whitened distance matrix, normalised.
fn character_distances(gs: &[Arc<Grammar>], tabs: &[Tables]) -> Vec<Vec<f64>> {
    let mut vectors: Vec<[f64; 8]> = Vec::new();
    for (g, tab) in gs.iter().zip(tabs) {
        let mut persistence: Vec<f64> = Vec::new();
        for toks in &g.strokes {
            let mut signs: Vec<f64> = Vec::new();
            for s in segments(toks) {
                let tr = (s.k0 + s.k1) * s.l * 0.5;
                if tr.abs() > 0.02 || s.corner.is_some() {
                    signs.push(s.sgn);
                }
            }
            persistence.extend(signs.windows(2).map(|w| if w[0] == w[1] { 1.0 } else { 0.0 }));
        }
        let qs = |v: &[f64]| -> [f64; 3] {
            if v.is_empty() { [0.0; 3] } else { [0.2, 0.5, 0.8].map(|qq| npmath::quantile(v, qq)) }
        };
        let a = qs(&tab.segl).map(|x| handdrift::libm_log(if x >= 1e-6 || x.is_nan() { x } else { 1e-6 }));
        let b = qs(&tab.turn).map(libm_log1p);
        let pers = if persistence.is_empty() { 0.5 } else { npmath::mean(&persistence) };
        vectors.push([a[0], a[1], a[2], b[0], b[1], b[2], tab.corner_share, pers]);
    }
    let n = vectors.len();
    // mean / std over axis 0: sequential folds down the rows
    let mut mean = [0.0f64; 8];
    for j in 0..8 {
        let mut acc = vectors[0][j];
        for v in &vectors[1..] {
            acc += v[j];
        }
        mean[j] = acc / n as f64;
    }
    let mut std = [0.0f64; 8];
    for j in 0..8 {
        let dev = |v: &[f64; 8]| { let d = v[j] - mean[j]; d * d };
        let mut acc = dev(&vectors[0]);
        for v in &vectors[1..] {
            acc += dev(v);
        }
        let s = (acc / n as f64).sqrt();
        std[j] = if s >= 0.1 || s.is_nan() { s } else { 0.1 };
    }
    let w: Vec<[f64; 8]> = vectors.iter().map(|v| { let mut o = [0.0; 8]; for j in 0..8 { o[j] = (v[j] - mean[j]) / std[j]; } o }).collect();
    let mut d = vec![vec![0.0; n]; n];
    let mut dmax = f64::NEG_INFINITY;
    for i in 0..n {
        for k in 0..n {
            let mut sq = [0.0; 8];
            for j in 0..8 {
                let x = w[i][j] - w[k][j];
                sq[j] = x * x;
            }
            d[i][k] = npmath::sum(&sq).sqrt();
            if d[i][k] > dmax || d[i][k].is_nan() {
                dmax = d[i][k];
            }
        }
    }
    let den = pyfloat::max(dmax, 1e-9);
    d.iter().map(|r| r.iter().map(|x| x / den).collect()).collect()
}

/// numpy's `log1p` (libm).
#[inline(never)]
fn libm_log1p(x: f64) -> f64 {
    x.ln_1p()
}

/// `Streams`: lazy per-(plan, dials) reservoirs of every hand's segments.
struct Streams<'a> {
    gs: &'a [Arc<Grammar>],
    tabs: &'a [Tables],
    seed: i64,
    banks: std::collections::HashMap<(usize, Option<[u64; 3]>), Vec<(Rng, std::collections::VecDeque<Seg>)>>,
}

impl Streams<'_> {
    /// `take(plan, n)`: per segment i, every hand's next segment.
    fn take(&mut self, plan: &Plan, n: usize) -> Result<Vec<Vec<Seg>>, String> {
        use super::nprandom::SeedItem;
        let key = (plan.id, plan.dials.map(|d| d.map(f64::to_bits)));
        let (gs, tabs, seed) = (self.gs, self.tabs, self.seed);
        let bank = self.banks.entry(key).or_insert_with(|| {
            (0..gs.len()).map(|j| (Rng::from_items(&[SeedItem::Int(seed as u128), SeedItem::Int(0xBA4C),
                                                     SeedItem::Int(plan.id as u128), SeedItem::Int(j as u128)]),
                                    std::collections::VecDeque::new())).collect()
        });
        let mut result: Vec<Vec<Seg>> = Vec::new();
        for (j, (rng, buf)) in bank.iter_mut().enumerate() {
            while buf.len() < n {
                match plan.dials {
                    None => buf.extend(stream(&gs[j], rng, n.max(32))?),
                    Some([turn, span, sign]) => {
                        let tab = &tabs[j];
                        let mean = if tab.segl.is_empty() { 0.05 } else { npmath::median(&tab.segl) };
                        let sched = Sched { turn: Some(vec![0.0, turn]), span: Some(vec![0.0, span]), sign: Some(vec![0.0, sign]),
                                            ..Default::default() };
                        let toks = morph_tokens(&gs[j], rng, pyfloat::max(0.5, mean * n.max(40) as f64), &sched, 0.18, 24, tab, 7.0);
                        let got = segments(&toks);
                        if got.is_empty() {
                            buf.extend(stream(&gs[j], rng, n.max(32))?);
                        } else {
                            buf.extend(got);
                        }
                    }
                }
            }
            result.push(buf.drain(..n).collect());
        }
        Ok((0..n).map(|i| result.iter().map(|r| r[i]).collect()).collect())
    }
}

/// `_majority(assignment, n)`: argmax of the bincount (the first on ties).
fn majority(a: &[usize; 4], n: usize) -> usize {
    let mut c = vec![0usize; n.max(a.iter().max().unwrap() + 1)];
    for &x in a {
        c[x] += 1;
    }
    let mut b = 0;
    for i in 1..c.len() {
        if c[i] > c[b] {
            b = i;
        }
    }
    b
}

fn n_distinct(a: &[usize; 4]) -> usize {
    let mut v = a.to_vec();
    v.sort_unstable();
    v.dedup();
    v.len()
}

/// The `grow` params `_new_plan` reads.
struct PlanArgs {
    erratic: f64,
    many: f64,
    specimen: f64,
    section_length: f64,
    asym: f64,
    aware: f64,
    malleable: f64,
}

/// `_new_plan(rng, index=, assignment=, recent=, distances=, hands=, echo=, ...)`.
fn new_plan(rng: &mut Rng, index: usize, assignment: &[usize; 4], recent: &[usize], distances: &[Vec<f64>],
            hands: &[&str], echo: Option<[usize; 4]>, a: &PlanArgs) -> Result<Plan, String> {
    let n = hands.len();
    let current = majority(assignment, n);
    let wk = [0.22, 0.8 * (1.0 - a.erratic), 0.8 * a.erratic, 1.2 * a.specimen, 1.6 * a.many];
    let kind = if echo.is_some() {
        PK::Recall
    } else {
        let s = npmath::sum(&wk);
        let p: Vec<f64> = wk.iter().map(|x| x / s).collect();
        [PK::Hold, PK::Glide, PK::Jolt, PK::Split, PK::Many][rng.choice_p(&p)]
    };
    let prox = &distances[current];
    let mut w: Vec<f64> = prox.iter().map(|&x| handdrift::libm_exp(a.aware * if kind == PK::Jolt { 4.0 * x } else { -3.0 * x })).collect();
    let tail = &recent[recent.len().saturating_sub(6)..];
    for (age, &hd) in tail.iter().rev().enumerate() {
        w[hd] *= pyfloat::pow(0.35 + 0.08 * age as f64, a.aware);
    }
    w[current] = 0.0;
    let s = npmath::sum(&w);
    let p: Vec<f64> = w.iter().map(|x| x / s).collect();
    let target = rng.choice_p(&p);
    let sigma = 0.06 + 1.15 * a.asym;
    let ln = handdrift::libm_exp(rng.normal(handdrift::libm_log(a.section_length) - sigma * sigma / 2.0, sigma));
    let mut count = clip(ln, 2.0, 5.0 * a.section_length) as i64;
    count = 2.max((count as f64 * (1.0 - 0.3 * a.erratic)) as i64);
    let mut pool = vec![target];
    let mut base = *assignment;
    match kind {
        PK::Glide => count = count.max(10),
        PK::Jolt => {
            count = rng.integers_range(1, 3);
            base = [target; 4];
        }
        PK::Hold => base = [target; 4],
        PK::Split => {
            let (mut x, mut y) = (current, target);
            let im = hands.iter().position(|h| *h == "meander69");
            let iflo = hands.iter().position(|h| *h == "fly_open");
            if let (Some(i), Some(j)) = (im, iflo) {
                if rng.random() < 0.65 {
                    x = i;
                    y = j;
                }
            }
            let pattern = [[x, y, x, x], [x, y, y, x], [y, y, x, y]];
            base = pattern[rng.integers(3) as usize];
            pool = vec![x, y];
            count = count.max(6);
        }
        PK::Many => {
            let k = n.min(rng.integers_range(3, 5) as usize);
            let others: Vec<usize> = (0..n).filter(|&j| j != target).collect();
            let pick = rng.choice_noreplace(others.len(), k - 1)?;
            pool = std::iter::once(target).chain(pick.into_iter().map(|i| others[i])).collect();
            let perm = rng.permutation(pool.len());
            let values: Vec<usize> = perm.iter().map(|&i| pool[i]).collect();
            let twice: Vec<usize> = values.iter().chain(values.iter()).copied().collect();
            base = [twice[0], twice[1], twice[2], twice[3]];
            count = count.max(8);
        }
        PK::Recall => {
            base = echo.unwrap();
            let mut v = base.to_vec();
            v.sort_unstable();
            v.dedup();
            pool = v;
            count = count.max(5);
        }
    }
    let perm = rng.permutation(4);
    let order = [perm[0], perm[1], perm[2], perm[3]];
    let dials = if rng.random() < a.malleable {
        let turn = rng.uniform(0.12, 0.9);
        let span = rng.uniform(0.15, 0.85);
        let sign = [-1.0, 0.0, 1.0][rng.integers(3) as usize];
        Some([turn, span, sign])
    } else {
        None
    };
    let align = rng.random() < a.aware;
    Ok(Plan { id: index, kind, count, target, pool, base, from: *assignment, order, dials, align })
}

/// `_assign(plan, state, position, rng)`.
fn assign(plan: &Plan, state: &[usize; 4], position: i64, rng: &mut Rng) -> [usize; 4] {
    let mut out = *state;
    match plan.kind {
        PK::Glide => {
            let u = pyfloat::min(position as f64 / (plan.count - 1).max(1) as f64, 1.0);
            for (rank, &f) in plan.order.iter().enumerate() {
                let p = share_b(u, rank as f64 * 0.19, rank as f64 * 0.19 + 0.43, 1.5);
                let old = plan.from[f];
                let b = step_switch((out[f] == plan.target) as u8, p, 2.0, rng);
                out[f] = if b != 0 { plan.target } else { old };
            }
        }
        PK::Many => {
            for f in 0..4 {
                if rng.random() < 0.22 {
                    let mut trial = out;
                    trial[f] = plan.pool[rng.integers(plan.pool.len() as u64) as usize];
                    if n_distinct(&trial) >= 3 {
                        out = trial;
                    }
                }
            }
        }
        _ => out = plan.base,
    }
    out
}

fn compose_n(sources: &[Seg], a: &[usize; 4]) -> Seg {
    compose_with(&|k| sources[a[k]])
}

/// `_integrate(segs, pos, heading, R, step)`: (points, ranges, heading).
fn integrate_segs(segs: &[Seg], mut pos: Pt, mut heading: f64, r: f64, step: f64) -> (Vec<Pt>, Vec<(usize, usize)>, f64) {
    let mut pts = vec![pos];
    let mut ranges = Vec::with_capacity(segs.len());
    let mut size = 1;
    for s in segs {
        let toks = to_tokens(std::slice::from_ref(s), false);
        let p = handdrift::tokens_to_points(&toks, r, pos, heading, step);
        pts.extend_from_slice(&p[1..]);
        ranges.push((size, size + p.len() - 1));
        size += p.len() - 1;
        heading = handdrift::end_heading(&toks, heading);
        pos = p[p.len() - 1];
    }
    (pts, ranges, heading)
}

/// voice `passage`.
pub fn passage(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let hands: Vec<&str> = v["hands"].as_array().unwrap().iter().map(|h| h.as_str().unwrap()).collect();
    let mut seen = std::collections::HashSet::new();
    if !hands.iter().all(|h| seen.insert(*h)) {
        return Err("passage: hands must be distinct".into());
    }
    let opening = v["opening"].as_str().unwrap() == "free";
    if opening && !hands.contains(&"river_belt") {
        return Err("passage: opening=free requires river_belt in hands so its channels name a real source".into());
    }
    let gs = hands.iter().map(|h| ctx.use_hand(h)).collect::<Result<Vec<_>, _>>()?;
    let start = if opening {
        if v["free_seed"].as_i64() != Some(3966) {
            return Err("kit voice \"passage\" with a free_seed other than 3966 is not ported".into());
        }
        let g = &gs[hands.iter().position(|h| *h == "river_belt").unwrap()];
        Some(super::kitaccrue::free_opening(g, ctx.box_)?)
    } else {
        None
    };
    let (pts, ch) = grow_passage(&gs, ctx.seed, ctx.box_, &hands, start, v)?;
    let mut m = Mark::new(pts);
    m.ch = ch;
    m.meta.voices = Some(Arc::new(hands.iter().map(|h| h.to_string()).collect()));
    Ok(vec![m])
}

/// `grow(grammars, seed=, box=, hands=, start_points=, ...)`: (points, channels).
fn grow_passage(gs: &[Arc<Grammar>], seed: i64, bx: [f64; 4], hands: &[&str], start: Option<Vec<Pt>>,
                p: &Map<String, Value>) -> Result<(Vec<Pt>, std::collections::BTreeMap<String, Vec<f64>>), String> {
    use super::nprandom::SeedItem;
    let pi = |k: &str| p[k].as_i64().unwrap();
    let (ahead, clear, step, band, pull, r_mm, max_mm) =
        (f(p, "ahead"), f(p, "clear"), f(p, "step"), f(p, "band"), f(p, "pull"), f(p, "R_mm"), f(p, "max_mm"));
    let (kk, chunk_n) = (pi("K") as usize, pi("chunk"));
    let (aware, recall, recall_gap) = (f(p, "aware"), f(p, "recall"), f(p, "recall_gap"));
    let args = PlanArgs { erratic: f(p, "erratic"), many: f(p, "many"), specimen: f(p, "specimen"),
                          section_length: f(p, "section_length"), asym: f(p, "asym"), aware, malleable: f(p, "malleable") };
    let mut rng = Rng::from_items(&[SeedItem::Int(seed as u128), SeedItem::Int(0xFA55A6E)]);
    let mut srng = Rng::from_items(&[SeedItem::Int(seed as u128), SeedItem::Int(0x5EC710)]);
    let n = hands.len();
    let tabs: Vec<Tables> = gs.iter().map(|g| hand_tables(g)).collect();
    let distances = character_distances(gs, &tabs);
    let mut banks = Streams { gs, tabs: &tabs, seed, banks: Default::default() };
    let [x0, y0, w, h] = bx;
    let (lo, hi) = ((x0 + 0.2, y0 + 0.2), (x0 + w - 0.2, y0 + h - 0.2));
    let has_opening = start.is_some();
    let lower = if has_opening { [x0, y0 + 93.0, w, h - 93.0] } else { bx };
    let rp = rows_path(pi("rows"), 0.065);
    let mut route: Vec<Pt> = rp.chunks(2).map(|c| {
        let rx = if has_opening { 1.0 - c[0] } else { c[0] };
        (rx * lower[2] + lower[0], c[1] * lower[3] + lower[1])
    }).collect();
    if let Some(sp) = &start {
        route.insert(0, sp[sp.len() - 1]);
    }
    let fractions: Vec<f64> = route.iter().flat_map(|&(x, y)| [(x - x0) / w, (y - y0) / h]).collect();
    let (q, c) = dense(&fractions, bx);
    let route_length = c[c.len() - 1];
    let opening_hand: i64 = hands.iter().position(|h| *h == "river_belt").map(|i| i as i64).unwrap_or(-1);
    let initial = if opening_hand >= 0 { opening_hand as usize } else { 0 };
    let mut state = [initial; 4];
    let mut drawn: Vec<Pt>;
    let mut heading;
    let mut arcs: Vec<f64>;
    match &start {
        Some(sp) => {
            drawn = sp.clone();
            let (a, b) = (sp[sp.len() - 1], sp[sp.len() - 2]);
            heading = (a.1 - b.1).atan2(a.0 - b.0);
            arcs = arclen(sp);
        }
        None => {
            drawn = vec![q[0]];
            heading = (q[1].1 - q[0].1).atan2(q[1].0 - q[0].0);
            arcs = vec![0.0];
        }
    }
    let mut arc_done = arcs[arcs.len() - 1];
    let initial_mm = arc_done;
    let n0 = arcs.len();
    let oh = if has_opening { opening_hand as f64 } else { initial as f64 };
    let mut src: [Vec<f64>; 4] = [vec![oh; n0], vec![oh; n0], vec![oh; n0], vec![oh; n0]];
    let mut voice = vec![oh; n0];
    let mut section = vec![if has_opening { -1.0 } else { 0.0 }; n0];
    let mut n_sources = vec![1.0; n0];
    let mut recent = vec![initial];
    let mut plan = new_plan(&mut srng, 0, &state, &recent, &distances, hands, None, &args)?;
    state = plan.base;
    let mut n_sections = 1usize;
    if !has_opening {
        for fi in 0..4 {
            src[fi][0] = state[fi] as f64;
        }
        voice[0] = majority(&state, n) as f64;
        section[0] = plan.kind.code();
        n_sources[0] = n_distinct(&state) as f64;
    }
    let mut index: i64 = 0;
    let mut next_plan: Option<Plan> = None;
    let mut echo: Option<[usize; 4]> = None;
    let mut last_recall = -1e9;
    let (mut wait, mut same_turn, mut last_sign) = (0usize, 0.0f64, 0.0f64);
    let (mut vv, mut chunks) = (0.0f64, 0);
    while vv < route_length - 0.4 * ahead && arc_done - initial_mm < max_mm && chunks < 1600 {
        chunks += 1;
        let lag = ((3.0 * clear / step) as i64).max(5) as usize;
        let nd = drawn.len();
        let tree = if nd > 2 * lag {
            let mut t = Crowd::new(clear);
            for &x in &drawn[..nd - lag] {
                t.push(x);
            }
            Some(t)
        } else {
            None
        };
        let i0 = ss_left(&c, if vv - 2.0 * ahead >= 0.0 { vv - 2.0 * ahead } else { 0.0 });
        let i1 = (ss_left(&c, vv + 4.0 * ahead) + 1).min(q.len());
        let near = Nearest::new(&q[i0..i1]);
        let target = q[ss_left(&c, vv + ahead).min(q.len() - 1)];
        let due = index >= plan.count;
        if due && next_plan.is_none() {
            next_plan = Some(new_plan(&mut srng, n_sections, &state, &recent, &distances, hands, echo, &args)?);
        }
        let mut count = if due { 1 } else { chunk_n.min(plan.count - index) as usize };
        // (score, pts, ranges, heading, assignments, segs, chose next)
        type Best = (f64, Vec<Pt>, Vec<(usize, usize)>, f64, Vec<[usize; 4]>, Vec<Seg>, bool);
        let mut best: Option<Best> = None;
        let last_pt = drawn[nd - 1];
        for _attempt in 0..3 {
            for _ in 0..kk {
                let mut chose_next = false;
                let (mut start_state, mut start_index) = (state, index);
                let mut first_assignment: Option<[usize; 4]> = None;
                let sources: Vec<Vec<Seg>> = if due {
                    let np = next_plan.as_ref().unwrap();
                    let prospective = banks.take(np, 1)?;
                    let ns = assign(np, &np.base, 0, &mut rng);
                    let ns_seg = compose_n(&prospective[0], &ns);
                    if !np.align || ns_seg.corner.is_some() || same_turn >= PI || wait >= 4 {
                        chose_next = true;
                        start_state = np.base;
                        start_index = 0;
                        first_assignment = Some(ns);
                        prospective
                    } else {
                        banks.take(&plan, 1)?
                    }
                } else {
                    banks.take(&plan, count)?
                };
                let chosen = if chose_next { next_plan.as_ref().unwrap() } else { &plan };
                let mut assignments = Vec::with_capacity(sources.len());
                let mut segs = Vec::with_capacity(sources.len());
                let mut st = start_state;
                for (i, s) in sources.iter().enumerate() {
                    st = match (i, first_assignment) {
                        (0, Some(fa)) => fa,
                        _ => assign(chosen, &st, start_index + i as i64, &mut rng),
                    };
                    assignments.push(st);
                    segs.push(compose_n(s, &st));
                }
                let (pts, ranges, head) = integrate_segs(&segs, last_pt, heading, r_mm, step);
                if pts.iter().any(|&(x, y)| x < lo.0 || y < lo.1 || x > hi.0 || y > hi.1) {
                    continue;
                }
                let crowd = match &tree {
                    Some(t) => pts[1..].iter().filter(|&&x| t.within(x, clear, usize::MAX)).count() as f64 / (pts.len() - 1) as f64,
                    None => 0.0,
                };
                let dv: Vec<f64> = pts[1..].iter().map(|&x| { let d = near.dist(x) - band; if d >= 0.0 || d.is_nan() { d } else { 0.0 } }).collect();
                let stray = npmath::mean(&dv) / r_mm;
                let lp = pts[pts.len() - 1];
                let mut score = 2.0 * crowd + 20.0 * stray + pull * n1(lp.0 - target.0, lp.1 - target.1) / r_mm;
                score += 0.025 * rng.random();
                if best.as_ref().is_none_or(|b| score < b.0) {
                    best = Some((score, pts, ranges, head, assignments, segs, chose_next));
                }
            }
            if best.is_some() {
                break;
            }
            count = 1;
        }
        let Some((_, pts, ranges, head, assignments, segs, chose_next)) = best else { break };
        heading = head;
        if chose_next {
            plan = next_plan.take().unwrap();
            index = 0;
            wait = 0;
            same_turn = 0.0;
            echo = None;
            recent.push(plan.target);
            n_sections += 1;
        } else if due {
            wait += segs.len();
        }
        let sp = arclen(&pts);
        let m = pts.len() - 1;
        let base_len = voice.len();
        for a in src.iter_mut() {
            a.resize(base_len + m, f64::NAN);
        }
        voice.resize(base_len + m, f64::NAN);
        section.resize(base_len + m, f64::NAN);
        n_sources.resize(base_len + m, f64::NAN);
        for ((&(a, b), asg), seg) in ranges.iter().zip(&assignments).zip(&segs) {
            for k in (base_len + a - 1)..(base_len + b - 1) {
                for fi in 0..4 {
                    src[fi][k] = asg[fi] as f64;
                }
                voice[k] = majority(asg, n) as f64;
                section[k] = plan.kind.code();
                n_sources[k] = n_distinct(asg) as f64;
            }
            let tr = 0.5 * (seg.k0 + seg.k1) * seg.l;
            if seg.corner.is_some() {
                same_turn = 0.0;
            }
            let sg = sign(tr);
            same_turn = if sg == last_sign { same_turn + tr.abs() } else { tr.abs() };
            last_sign = sg;
        }
        state = *assignments.last().unwrap();
        let s_before = arcs.clone();
        drawn.extend_from_slice(&pts[1..]);
        arcs.extend(sp[1..].iter().map(|x| arc_done + x));
        arc_done += sp[sp.len() - 1];
        index += segs.len() as i64;
        let chunk_start = arc_done - sp[sp.len() - 1];
        if echo.is_none() && aware > 0.0 && recall > 0.0 && chunk_start - last_recall >= recall_gap {
            let old: Vec<usize> = (0..s_before.len()).filter(|&i| s_before[i] < chunk_start - recall_gap).collect();
            if !old.is_empty() {
                let mem: Vec<Pt> = old.iter().map(|&i| drawn[i]).collect();
                let memory = Nearest::new(&mem);
                let rr = aware * recall;
                let mut hit = None;
                for (k, &x) in pts[1..].iter().enumerate() {
                    if memory.dist(x) < rr {
                        hit = Some(k);
                        break;
                    }
                }
                if let Some(k) = hit {
                    let (_, js) = memory.query(pts[k + 1]);
                    let j = old[js];
                    let remembered = [src[0][j], src[1][j], src[2][j], src[3][j]];
                    if remembered.iter().all(|&x| x >= 0.0) {
                        echo = Some(remembered.map(|x| x as usize));
                        last_recall = chunk_start + sp[k + 1];
                        next_plan = None;
                    }
                }
            }
        }
        let (_, j) = near.query(pts[pts.len() - 1]);
        vv = pyfloat::max(vv, c[i0 + j]);
    }
    let mut ch = std::collections::BTreeMap::new();
    for (fi, a) in src.into_iter().enumerate() {
        ch.insert(format!("src_{}", FEATURES[fi]), a);
    }
    ch.insert("voice".into(), voice);
    ch.insert("section".into(), section);
    ch.insert("n_sources".into(), n_sources);
    Ok((drawn, ch))
}
