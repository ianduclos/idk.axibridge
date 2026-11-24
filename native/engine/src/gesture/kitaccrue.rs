//! `voices_accrue.py`: `walk` (one line whose own accumulated turning, habit, self-density,
//! breaks and paper memory change its gesture type) and the `accrue_walk` voice; and
//! `voices_passage.free_opening` (the half-A4 accrue recipe 3966, which is that walk at fixed
//! parameters).
//!
//! Only the points are built: the `acc_*` channels are read by no ported consumer (the
//! counterweight keeps the points and its pen; the passer keeps the points).
//!
//! Numbers as Python computes them: `cKDTree.query(p, k=1)` distances are the exact nearest
//! distance with scipy's `sqrt(fma(dy, dy, dx * dx))` (any exact search gives it); the index of
//! the nearest point (paper memory) is the lowest index on an exact distance tie, where cKDTree's
//! answer follows its traversal (GESTURE-PORT.md slice 2, trap 5; not seen). `np.clip` is
//! `min(max(x, lo), hi)` as numpy's `_NPY_CLIP`; `x ** y` of Python floats is libm `pow`.

use std::f64::consts::PI;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::handdrift::{continuity, end_heading, generate_tokens_fit, stroke_length, tokens_to_points, Grammar, Kind, Tok};
use super::kit::{Ctx, Mark};
use super::npmath;
use super::nprandom::{Rng, SeedItem};

const P_FOLLOW: f64 = 0.9;
const END_FIT: f64 = 0.5;

/// The walk's parameters (`PARAMS` of the voice, mm unless named).
#[derive(Clone, Debug)]
pub struct WalkParams {
    pub length: f64,
    pub k: i64,
    pub step: f64,
    pub chunk: f64,
    pub clear: f64,
    pub h0: f64,
    pub h_len: f64,
    pub h_use: f64,
    pub lam: f64,
    pub c_max: f64,
    pub leaky: bool,
    pub c0: f64,
    pub grow: f64,
    pub learn: f64,
    pub relapse: f64,
    pub relapse_turn: f64,
    pub c_rate: f64,
    pub keep: f64,
    pub transfer: f64,
    pub spin_half: f64,
    pub release: f64,
    pub release_damp: f64,
    pub press_r: f64,
    pub press_on: f64,
    pub press_hold: f64,
    pub tire: f64,
    pub exhaust: i64,
    pub recall: f64,
    pub recall_gap: f64,
    pub mix: f64,
    pub stereo: f64,
    pub ltr: bool,
    pub pull: f64,
    pub look: f64,
    pub edge_k: f64,
}

impl WalkParams {
    fn from_spec(v: &Map<String, Value>) -> WalkParams {
        let f = |k: &str| v[k].as_f64().unwrap();
        let i = |k: &str| v[k].as_i64().unwrap();
        WalkParams {
            length: f("length"), k: i("K"), step: f("step"), chunk: f("chunk"), clear: f("clear"), h0: f("h0"),
            h_len: f("h_len"), h_use: f("h_use"), lam: f("lam"), c_max: f("c_max"), leaky: v["habit"].as_str() == Some("leaky"),
            c0: f("c0"), grow: f("grow"), learn: f("learn"), relapse: f("relapse"), relapse_turn: f("relapse_turn"),
            c_rate: f("c_rate"), keep: f("keep"), transfer: f("transfer"), spin_half: f("spin_half"), release: f("release"),
            release_damp: f("release_damp"), press_r: f("press_r"), press_on: f("press_on"), press_hold: f("press_hold"),
            tire: f("tire"), exhaust: i("exhaust"), recall: f("recall"), recall_gap: f("recall_gap"), mix: f("mix"),
            stereo: f("stereo"), ltr: v["route"].as_str() == Some("ltr"), pull: f("pull"), look: f("look"),
            edge_k: f("edge_k"),
        }
    }

    /// `voices_passage.FREE_VOICE` (without its scale).
    pub fn free_voice() -> WalkParams {
        WalkParams {
            length: 9.0, k: 8, step: 0.3, chunk: 0.06, clear: 2.0, h0: 0.3, h_len: 0.25, h_use: 1.5, lam: 0.08, c_max: 32.0,
            leaky: false, c0: 3.0, grow: 0.45, learn: 1.0, relapse: 0.5, relapse_turn: 3.1416, c_rate: 1.0, keep: 0.0,
            transfer: 4.0, spin_half: 35.0, release: 40.0, release_damp: 0.35, press_r: 3.0, press_on: 0.45,
            press_hold: 30.0, tire: 0.35, exhaust: 2, recall: 6.0, recall_gap: 150.0, mix: 0.8, stereo: 0.6, ltr: true,
            pull: 6.0, look: 15.0, edge_k: 40.0,
        }
    }
}

/// numpy's `np.clip(x, lo, hi)` of a scalar: `MIN(MAX(x, lo), hi)`.
fn npclip(x: f64, lo: f64, hi: f64) -> f64 {
    let v = if x > lo { x } else { lo };
    if v < hi { v } else { hi }
}

fn bend(toks: &[Tok], bias: f64, damp: f64) -> Vec<Tok> {
    toks.iter().map(|t| if t.kind == Kind::Corner { Tok { a: t.a * damp, ..*t } }
                        else { Tok { k0: t.k0 * damp + bias, k1: t.k1 * damp + bias, ..*t } }).collect()
}

/// The exact nearest distance (scipy's distance) from q to the first `n` points of `drawn`, and its
/// index (the lowest on a tie).
fn nearest(drawn: &[Pt], n: usize, q: Pt) -> (f64, usize) {
    let (mut best, mut j) = (f64::INFINITY, 0);
    for (i, p) in drawn[..n].iter().enumerate() {
        let (dx, dy) = (p.0 - q.0, p.1 - q.1);
        let d = dy.mul_add(dy, dx * dx);
        if d < best {
            best = d;
            j = i;
        }
    }
    (best.sqrt(), j)
}

/// `walk(g, rng, R=, box=, **params)`: the line's points (mm).
pub fn walk(g: &Grammar, rng: &mut Rng, r: f64, bx: [f64; 4], q: &WalkParams) -> Vec<Pt> {
    let [x0, y0, w, h] = bx;
    let m_ = 0.02 * pyfloat::min(w, h);
    let lo = (x0 + m_, y0 + m_);
    let hi = (x0 + w - m_, y0 + h - m_);
    let total_mm = q.length * r;
    let target = |u: f64| -> Pt { if q.ltr { (x0 + (0.06 + 0.88 * u) * w, y0 + 0.5 * h) } else { (x0 + w / 2.0, y0 + h / 2.0) } };
    let mut pos: Pt = if q.ltr {
        (x0 + 0.04 * w, y0 + (0.35 + 0.3 * rng.random()) * h)
    } else {
        let t = target(0.0);
        let (a, b) = (rng.random(), rng.random());
        (t.0 + ((a - 0.5) * w) * 0.4, t.1 + ((b - 0.5) * h) * 0.4)
    };
    let mut head = if q.ltr { rng.uniform(-0.5, 0.5) } else { rng.uniform(0.0, 2.0 * PI) };
    let (mut a_, mut h_, mut f_, mut spin) = (0.0, q.h0, 0i64, 0.0);
    let (mut sigma, mut cl, mut tacc, mut nl) = (0.0f64, 0.0f64, 0.0f64, 0i64);
    let (mut c_prev, mut lprev) = (0.0, 0.0);
    let (mut rel_left, mut press, mut press_run) = (0.0, 0.0, 0.0);
    let mut drawn: Vec<Pt> = vec![pos];
    // deposited state per point: A, H, spin, s
    let mut st: Vec<[f64; 4]> = vec![[0.0, h_, 0.0, 0.0]];
    let mut s_mm = 0.0;
    let lag = ((3.0 * pyfloat::max(pyfloat::max(q.press_r, q.recall), q.clear) / q.step) as i64).max(8) as usize;
    let mut toks_prev: Option<Vec<Tok>> = None;
    let first_free = 0.0;
    let mut last_recall = -1e9;
    let ls: Vec<f64> = if g.stroke_lengths.is_empty() { vec![0.1] } else { g.stroke_lengths.clone() };
    let twopi = 2.0 * PI;
    while s_mm < total_mm - 1e-6 {
        let cm = q.c_max * (1.0 + q.tire * f_ as f64);
        let spent = f_ >= q.exhaust;
        let ct = if q.leaky { npclip(h_ * a_, -cm, cm) } else if rel_left > 0.0 { 0.0 } else { sigma * pyfloat::min(cl, cm) };
        let c = if q.c_rate > 0.0 { c_prev + npclip(ct - c_prev, -q.c_rate * lprev, q.c_rate * lprev) } else { ct };
        c_prev = c;
        let damp = if rel_left > 0.0 { q.release_damp } else { 1.0 - q.stereo * pyfloat::min(c.abs() / cm, 1.0) };
        let pick = ls[rng.integers(ls.len() as u64) as usize];
        let l = pyfloat::max(pyfloat::min(pyfloat::min(pick, q.chunk), (total_mm - s_mm) / r), 1e-3);
        let tree_n = if drawn.len() > 2 * lag { drawn.len() - lag } else { 0 };
        let coil = c.abs() / cm;
        let tgt = target(pyfloat::min(s_mm / total_mm, 1.0));
        let hv = (pyfloat::cos(head), pyfloat::sin(head));
        let mut wall = 0.0;
        for k in [1.0, 2.0, 3.0] {
            let kk = k * q.look;
            let ap = (pos.0 + kk * hv.0, pos.1 + kk * hv.1);
            if ap.0 < lo.0 || ap.1 < lo.1 || ap.0 > hi.0 || ap.1 > hi.1 {
                let to = (tgt.0 - pos.0, tgt.1 - pos.1);
                let side = if hv.0 * to.1 - hv.1 * to.0 >= 0.0 { 1.0 } else { -1.0 };
                wall = q.edge_k * side * (4.0 - k) / 3.0;
                if c * side < 0.0 {
                    wall -= c;
                }
                break;
            }
        }
        let mut best: Option<(f64, Vec<Tok>, Vec<Tok>, Vec<Pt>)> = None;
        for _ in 0..q.k {
            let mut cc = generate_tokens_fit(g, rng, l, P_FOLLOW, END_FIT);
            if cc.is_empty() {
                continue;
            }
            if let Some(tp) = &toks_prev {
                if tp[tp.len() - 1].kind.is_seg() && cc[0].kind.is_seg() {
                    let (_, first) = continuity(&tp[tp.len() - 1], cc[0], true);
                    cc[0] = first;
                }
            }
            let cb = bend(&cc, c + wall, damp);
            let p = tokens_to_points(&cb, r, pos, head, q.step);
            let hd = end_heading(&cb, head);
            let last = p[p.len() - 1];
            let ahead = (last.0 + q.look * pyfloat::cos(hd), last.1 + q.look * pyfloat::sin(hd));
            let mut outv = Vec::with_capacity(2 * (p.len() + 1));
            for z in p.iter().chain(std::iter::once(&ahead)) {
                let cl0 = |v: f64| if v > 0.0 { v } else { 0.0 };
                outv.push(cl0(lo.0 - z.0) + cl0(z.0 - hi.0));
                outv.push(cl0(lo.1 - z.1) + cl0(z.1 - hi.1));
            }
            let out = npmath::sum(&outv) / (p.len() + 1) as f64;
            let crowd = if tree_n > 0 {
                p.iter().filter(|&&z| nearest(&drawn, tree_n, z).0 < q.clear).count() as f64 / p.len() as f64
            } else {
                0.0
            };
            let pl = if spent { 0.0 } else { q.pull };
            let dn = accel::norm(&[last.0 - tgt.0, last.1 - tgt.1]);
            let sc = 4.0 * out + 2.0 * (1.0 - coil) * crowd + pl * dn / pyfloat::max(w, h) + 0.05 * rng.random();
            if best.as_ref().is_none_or(|b| sc < b.0) {
                best = Some((sc, cc, cb, p));
            }
        }
        let Some((_, cc, cb, p)) = best else { break };
        let lr = stroke_length(&cb);
        let lmm = lr * r;
        let dens = if tree_n > 0 {
            p.iter().filter(|&&z| nearest(&drawn, tree_n, z).0 < q.press_r).count() as f64 / p.len() as f64
        } else {
            0.0
        };
        let a = (-lmm / (4.0 * q.press_r)).exp();
        press = press * a + dens * (1.0 - a);
        let tr = end_heading(&cb, 0.0) / pyfloat::max(lr, 1e-6) - wall;
        let b = (-lr / q.lam).exp();
        a_ = a_ * b + tr * (1.0 - b);
        h_ = if spent { h_ * (-lr / 0.15).exp() } else { h_ + (q.h_len + q.h_use * coil) * lr };
        if !q.leaky {
            tacc += tr * lr;
            if spent {
                cl *= (-lr / 0.15).exp();
            } else if rel_left <= 0.0 {
                if sigma == 0.0 {
                    if tacc.abs() >= twopi {
                        sigma = if tacc > 0.0 { 1.0 } else { -1.0 };
                        cl = q.c0;
                        nl = 1;
                        tacc = 0.0;
                    }
                } else if sigma * tacc >= twopi {
                    nl += 1;
                    let gf = q.grow * (1.0 + q.learn * f_ as f64);
                    cl = pyfloat::min(cl + gf * cl * (1.0 - cl / cm) + 0.5 * q.c0, cm);
                    tacc -= sigma * twopi;
                } else if sigma * tacc <= -q.relapse_turn {
                    cl *= q.relapse;
                    tacc = 0.0;
                    if cl < q.c0 {
                        sigma = 0.0;
                        cl = 0.0;
                        nl = 0;
                    }
                }
            }
            h_ = nl as f64;
        }
        if tree_n > 0 && q.recall > 0.0 && q.mix > 0.0 && rel_left <= 0.0 && s_mm > first_free && s_mm - last_recall > q.recall_gap {
            let (d, j) = nearest(&drawn, tree_n, p[p.len() - 1]);
            if d < q.recall && (s_mm - st[j][3]) > q.recall_gap {
                let f = q.mix * (1.0 - 0.5 * d / q.recall);
                let [ao, ho, so, _] = st[j];
                if !q.leaky {
                    if ao.abs() > cl {
                        let sg = if ao > 0.0 { 1.0 } else { -1.0 };
                        cl = if sg == sigma { cl + f * (ao.abs() - cl) } else { f * ao.abs() };
                        sigma = sg;
                    } else {
                        cl += f * (ao.abs() - cl);
                    }
                }
                a_ += f * (ao - a_);
                h_ += f * (ho - h_);
                spin += f * (so - spin);
                last_recall = s_mm + lmm;
            }
        }
        spin *= pyfloat::pow(0.5, lmm / q.spin_half);
        rel_left = pyfloat::max(rel_left - lmm, 0.0);
        press_run = if press > q.press_on && coil > 0.6 { press_run + lmm } else { 0.0 };
        if press_run > q.press_hold && !spent {
            spin += q.transfer * c / r;
            a_ = 0.0;
            cl *= q.keep;
            tacc = 0.0;
            nl = 0;
            c_prev = 0.0;
            h_ *= q.keep;
            f_ += 1;
            rel_left = q.release / (1.0 + q.tire * (f_ - 1) as f64);
            press_run = 0.0;
        }
        toks_prev = Some(cc);
        let ad = if q.leaky { a_ } else { sigma * cl };
        // s_mm + cumsum(norms): the cumsum first, then the offset
        let mut cs = 0.0;
        for (k, w2) in p.windows(2).enumerate() {
            let (dx, dy) = (w2[1].0 - w2[0].0, w2[1].1 - w2[0].1);
            let dn = (dx * dx + dy * dy).sqrt();
            cs = if k == 0 { dn } else { cs + dn };
            st.push([ad, h_, spin, s_mm + cs]);
        }
        drawn.extend_from_slice(&p[1..]);
        head = end_heading(&cb, head);
        pos = p[p.len() - 1];
        s_mm += lmm;
        lprev = lmm;
    }
    drawn
}

/// The `accrue_walk` voice (its points, unfitted, as Python returns them).
pub fn accrue_walk(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let g = ctx.use_hand(v["hand"].as_str().unwrap())?;
    let mut rng = Rng::from_items(&[SeedItem::Int(ctx.seed as u128), SeedItem::Int(0xACC0E)]);
    let [_, _, w, h] = ctx.box_;
    let r = v["scale"].as_f64().unwrap() * 0.95 * npmath::hypot(w, h);
    let mut m = Mark::new(walk(&g, &mut rng, r, ctx.box_, &WalkParams::from_spec(v)));
    m.ch.insert("voice".into(), vec![0.0; m.points.len()]);
    m.meta.voices = Some(std::sync::Arc::new(vec![v["hand"].as_str().unwrap().to_string()]));
    Ok(vec![m])
}

/// `voices_passage.free_opening(g, box)`: the free walk 3966 at the origin, translated.
pub fn free_opening(g: &Grammar, bx: [f64; 4]) -> Result<Vec<Pt>, String> {
    let [x0, y0, w, h] = bx;
    if w < 285.0 - 1e-8 || h <= 93.0 {
        return Err("passage: opening=free needs a box at least 285 mm wide and over 93 mm high".into());
    }
    let r = 0.45 * 0.95 * npmath::hypot(285.0, 93.0);
    let mut rng = Rng::from_items(&[SeedItem::Int(3966), SeedItem::Int(0xACC0E)]);
    Ok(walk(g, &mut rng, r, [0.0, 0.0, 285.0, 93.0], &WalkParams::free_voice()).into_iter().map(|p| (p.0 + x0, p.1 + y0)).collect())
}
