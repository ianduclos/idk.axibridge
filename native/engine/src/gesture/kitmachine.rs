//! The machine grammars and the hand-over (`kit/voices_machine.py`, research commit c712045:
//! `resample`, `rdp`, `land`, `_dedupe`, the six grammars, `speak`, `choose_stretches`,
//! `hand_over`, the `handover` modulator) and the rest of `kit/voices_machine_diagram.py` that
//! Drawing and its measure reaches (`chart_tempo`, `draw_chart`, `shadow`, `_chart_marks`, the
//! `annotate` modulator).
//!
//! Numerics as numpy computes them: `np.linalg.norm(.., axis=1)` unfused, `np.linalg.norm` of a
//! 2-vector through `cblas_ddot` (`accel::norm`), `(n, 2) @ (2, 2)` as Accelerate's small matmul
//! (`kitnext::matmul_n22`), `dirs @ tgt` through `dgemv` (`accel::matvec`), the ruler's SVD,
//! `det` and `solve` through Accelerate (`accel::svd_thin`, `det2`, `solve2`), `np.round` half to
//! even, the codebook's squared distances as numpy's pairwise sum over 26 values.

use std::collections::BTreeSet;
use std::f64::consts::{PI, TAU};
use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ctx, Mark, Tag};
use super::kitmeasure::{self, mean0, measure, normals, rule, runs, text, text_width, Anchor, Measured, Poly};
use super::kitmods::np_pow;
use super::kitnext::matmul_n22;
use super::kitnib::{self, arclength};
use super::npmath;
use super::nprandom::Rng;
use super::scipy::{gaussian_filter1d, Mode};

pub const GRAMMARS: [&str; 6] = ["compass", "ruler", "stair", "koch", "lsys", "codebook"];

fn gi(g: &str) -> usize {
    GRAMMARS.iter().position(|x| *x == g).expect("a grammar")
}

/// The options the grammars read (`_opts`).
#[derive(Clone)]
pub struct Opts {
    pub k: i64,
    pub angle: f64,
    pub rules: String,
    pub depth: i64,
    pub overshoot: f64,
}

// ---------------------------------------------------------------------------
// geometry helpers
// ---------------------------------------------------------------------------

/// `np.linalg.norm(v, axis=1)` of one row: unfused.
fn rn(x: f64, y: f64) -> f64 {
    (x * x + y * y).sqrt()
}

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}

/// `np.linalg.norm(a - b)` of 2-vectors (`ddot`).
fn n1(a: Pt) -> f64 {
    accel::norm(&[a.0, a.1])
}

fn vmin(v: &[f64]) -> f64 {
    v.iter().copied().fold(f64::INFINITY, f64::min)
}

fn vmax(v: &[f64]) -> f64 {
    v.iter().copied().fold(f64::NEG_INFINITY, f64::max)
}

fn argmax_first(v: &[f64]) -> usize {
    let mut j = 0;
    for i in 1..v.len() {
        if v[i] > v[j] {
            j = i;
        }
    }
    j
}

fn argmin_first(v: &[f64]) -> usize {
    let mut j = 0;
    for i in 1..v.len() {
        if v[i] < v[j] {
            j = i;
        }
    }
    j
}

/// `resample(p, step)`.
pub fn resample(p: &[Pt], step: f64) -> Vec<Pt> {
    let s = arclength(p);
    let l = *s.last().unwrap_or(&0.0);
    if l <= 0.0 || p.len() < 2 {
        return p.to_vec();
    }
    let n = ((l / pyfloat::max(step, 1e-9)).ceil() as i64).max(1) as usize;
    let t = npmath::linspace(0.0, l, n + 1);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    npmath::interp(&t, &s, &xs).into_iter().zip(npmath::interp(&t, &s, &ys)).collect()
}

/// `rdp(p, tol)`: the kept vertex indices.
pub fn rdp(p: &[Pt], tol: f64) -> Vec<usize> {
    let n = p.len();
    if n < 3 {
        return (0..n).collect();
    }
    let mut keep = vec![false; n];
    keep[0] = true;
    keep[n - 1] = true;
    let mut stack = vec![(0usize, n - 1)];
    while let Some((a, b)) = stack.pop() {
        if b <= a + 1 {
            continue;
        }
        let d = sub(p[b], p[a]);
        let nd = pyfloat::hypot(d.0, d.1);
        let dist: Vec<f64> = p[a + 1..b].iter().map(|&q| {
            let sg = sub(q, p[a]);
            if nd < 1e-12 { rn(sg.0, sg.1) } else { (sg.0 * d.1 - sg.1 * d.0).abs() / nd }
        }).collect();
        let j = argmax_first(&dist);
        if dist[j] > tol {
            let k = a + 1 + j;
            keep[k] = true;
            stack.push((a, k));
            stack.push((k, b));
        }
    }
    (0..n).filter(|&i| keep[i]).collect()
}

/// `_rot(a).T` as a row-major 2 x 2 (`[[c, s], [-s, c]]`).
fn rot_t(a: f64) -> [f64; 4] {
    let (c, s) = (pyfloat::cos(a), pyfloat::sin(a));
    [c, s, -s, c]
}

/// `land(q, A, B, unit)`.
pub fn land(q: &[Pt], a: Pt, b: Pt, unit: f64) -> Vec<Pt> {
    if q.len() < 2 {
        return vec![a, b];
    }
    let q0 = q[0];
    let q: Vec<Pt> = q.iter().map(|&p| add(sub(p, q0), a)).collect();
    let last = *q.last().unwrap();
    let err = sub(b, last);
    let (cq, cp) = (sub(last, q[0]), sub(b, a));
    let (nq, np_) = (pyfloat::hypot(cq.0, cq.1), pyfloat::hypot(cp.0, cp.1));
    let ratio = np_ / pyfloat::max(nq, 1e-9);
    if pyfloat::hypot(err.0, err.1) <= 0.5 * unit || nq < 1e-9 || !(0.4 <= ratio && ratio <= 2.5) {
        let s = arclength(&q);
        let den = pyfloat::max(*s.last().unwrap(), 1e-12);
        return q.iter().zip(&s).map(|(&p, &si)| {
            let w = si / den;
            (p.0 + w * err.0, p.1 + w * err.1)
        }).collect();
    }
    let ang = cp.1.atan2(cp.0) - cq.1.atan2(cq.0);
    let z: Vec<Pt> = q.iter().map(|&p| sub(p, q[0])).collect();
    let k = np_ / nq;
    matmul_n22(&z, rot_t(ang)).into_iter().map(|p| (p.0 * k + a.0, p.1 * k + a.1)).collect()
}

/// `_dedupe(q, eps)`.
pub fn dedupe(q: &[Pt]) -> Vec<Pt> {
    if q.len() < 2 {
        return q.to_vec();
    }
    let mut out = vec![q[0]];
    for w in q.windows(2) {
        if rn(w[1].0 - w[0].0, w[1].1 - w[0].1) > 1e-9 {
            out.push(w[1]);
        }
    }
    out
}

// ---------------------------------------------------------------------------
// the grammars
// ---------------------------------------------------------------------------

fn g_compass(p: &[Pt], rng: &mut Rng, unit: f64, o: &Opts) -> Vec<Pt> {
    let k = o.k as usize;
    let off = rng.uniform(0.0, 2.0 * PI / k as f64);
    let dirs: Vec<f64> = (0..k).flat_map(|i| {
        let h = off + 2.0 * PI * i as f64 / k as f64;
        [pyfloat::cos(h), pyfloat::sin(h)]
    }).collect();
    let d = unit / 10.0;
    let t = resample(p, d);
    let n = t.len();
    let look = pyfloat::round(unit / d).max(2) as usize;
    let e = 0.5 * unit;
    let mut pos = t[0];
    let mut out = vec![pos];
    let mut i = 0usize;
    let best = |i: usize, pos: Pt, excl: Option<usize>| -> usize {
        let tgt = sub(t[(i + look).min(n - 1)], pos);
        let mut sc = accel::matvec(&dirs, k, 2, &[tgt.0, tgt.1]);
        if let Some(x) = excl {
            sc[x] = f64::NEG_INFINITY;
        }
        argmax_first(&sc)
    };
    let mut h = best(i, pos, None);
    let mut run = 0;
    for _ in 0..40 * n {
        pos = (pos.0 + d * dirs[2 * h], pos.1 + d * dirs[2 * h + 1]);
        run += 1;
        let (lo, hi) = (i, (i + 4 * look).min(n));
        let dist: Vec<f64> = t[lo..hi].iter().map(|&q| rn(q.0 - pos.0, q.1 - pos.1)).collect();
        let j = lo + argmin_first(&dist);
        i = i.max(j);
        let err = n1(sub(t[i], pos));
        if i >= n - 1 && err < e {
            break;
        }
        if err > e && run >= 3 {
            out.push(pos);
            h = best(i, pos, Some(h));
            run = 0;
        }
    }
    out.push(pos);
    dedupe(&out)
}

fn g_ruler(p: &[Pt], unit: f64, o: &Opts) -> Result<Vec<Pt>, String> {
    let over = o.overshoot * unit;
    let v = rdp(p, 0.3 * unit);
    let s = arclength(p);
    let mut keep = vec![v[0]];
    for &j in &v[1..v.len() - 1] {
        if s[j] - s[*keep.last().unwrap()] >= 0.5 * unit {
            keep.push(j);
        }
    }
    if s[*v.last().unwrap()] - s[*keep.last().unwrap()] < 0.5 * unit && keep.len() > 1 {
        keep.pop();
    }
    keep.push(*v.last().unwrap());
    let mut lines: Vec<(Pt, Pt)> = Vec::new();
    for w in keep.windows(2) {
        let (a, b) = (w[0], w[1]);
        let seg = &p[a..=b];
        let c = mean0(seg);
        let flat: Vec<f64> = seg.iter().flat_map(|&q| [q.0 - c.0, q.1 - c.1]).collect();
        let (_, _, vt) = accel::svd_thin(&flat, seg.len(), 2)?;
        let mut dv = (vt[0], vt[1]);
        let pab = sub(p[b], p[a]);
        if accel::dot(&[pab.0, pab.1], &[dv.0, dv.1]) < 0.0 {
            dv = (-dv.0, -dv.1);
        }
        lines.push((c, dv));
    }
    let mut verts = vec![p[0]];
    for w in lines.windows(2) {
        let ((c1, d1), (c2, d2)) = (w[0], w[1]);
        let m = [d1.0, -d2.0, d1.1, -d2.1];
        let x = if accel::det2(m).abs() < 1e-6 {
            (0.5 * (c1.0 + c2.0), 0.5 * (c1.1 + c2.1))
        } else {
            let t = accel::solve2(m, [c2.0 - c1.0, c2.1 - c1.1])?;
            (c1.0 + t[0] * d1.0, c1.1 + t[0] * d1.1)
        };
        verts.push(x);
    }
    verts.push(*p.last().unwrap());
    for i in 1..verts.len() - 1 {
        if n1(sub(verts[i], p[keep[i]])) > 1.5 * unit {
            verts[i] = p[keep[i]];
        }
    }
    let mut out = vec![verts[0]];
    for i in 1..verts.len() {
        out.push(verts[i]);
        if over > 0.0 && i < verts.len() - 1 {
            let dv = sub(verts[i], verts[i - 1]);
            let nv = n1(dv);
            if nv > 1e-9 {
                out.push((verts[i].0 + over * dv.0 / nv, verts[i].1 + over * dv.1 / nv));
                out.push(verts[i]);
            }
        }
    }
    Ok(out)
}

fn g_stair(p: &[Pt], rng: &mut Rng, unit: f64) -> Vec<Pt> {
    let a = rng.uniform(0.0, PI / 2.0);
    let g = 0.6 * unit;
    let (c, s) = (pyfloat::cos(-a), pyfloat::sin(-a));
    let r = [c, -s, s, c];
    let rt = [c, s, -s, c];
    let z: Vec<Pt> = p.iter().map(|&q| sub(q, p[0])).collect();
    let q = matmul_n22(&z, rt);
    let t = resample(&q, g / 6.0);
    let cells: Vec<(i64, i64)> = t.iter().map(|&q| ((q.0 / g).round_ties_even() as i64, (q.1 / g).round_ties_even() as i64)).collect();
    let mut out: Vec<Pt> = vec![(0.0, 0.0)];
    let mut cur = (0i64, 0i64);
    for &cc in &cells[1..] {
        if cc == cur {
            continue;
        }
        let (dx, dy) = (cc.0 - cur.0, cc.1 - cur.1);
        if dx.abs() >= dy.abs() {
            out.push((cc.0 as f64 * g, cur.1 as f64 * g));
        } else {
            out.push((cur.0 as f64 * g, cc.1 as f64 * g));
        }
        out.push((cc.0 as f64 * g, cc.1 as f64 * g));
        cur = cc;
    }
    let mut q2 = dedupe(&out);
    if q2.len() > 2 {
        let d: Vec<Pt> = q2.windows(2).map(|w| sub(w[1], w[0])).collect();
        let mut m = vec![q2[0]];
        for i in 0..d.len() - 1 {
            let cr = d[i].0 * d[i + 1].1 - d[i].1 * d[i + 1].0;
            if cr.abs() > 1e-9 {
                m.push(q2[i + 1]);
            }
        }
        m.push(*q2.last().unwrap());
        q2 = m;
    }
    matmul_n22(&q2, r).into_iter().map(|q| add(q, p[0])).collect()
}

fn motif(rng: &mut Rng) -> Vec<Pt> {
    let n = 3;
    let mut xs: Vec<f64> = (0..n).map(|_| rng.uniform(0.15, 0.85)).collect();
    xs.sort_by(|a, b| a.partial_cmp(b).unwrap());
    let mut ys: Vec<f64> = (0..n).map(|_| rng.uniform(-0.38, 0.38)).collect();
    let ay: Vec<f64> = ys.iter().map(|y| y.abs()).collect();
    let j = argmax_first(&ay);
    ys[j] = 0.38f64.copysign(ys[j]);
    let mut out = vec![(0.0, 0.0)];
    out.extend(xs.into_iter().zip(ys));
    out.push((1.0, 0.0));
    out
}

fn g_koch(p: &[Pt], rng: &mut Rng, unit: f64, o: &Opts) -> Vec<Pt> {
    let depth = o.depth;
    let mot = motif(rng);
    let poly: Vec<Pt> = rdp(p, 0.4 * unit).into_iter().map(|i| p[i]).collect();
    fn rec(a: Pt, b: Pt, dep: i64, sign: f64, mot: &[Pt], unit: f64, out: &mut Vec<Pt>) {
        let d = sub(b, a);
        let l = pyfloat::hypot(d.0, d.1);
        if dep == 0 || l < 0.35 * unit {
            out.push(b);
            return;
        }
        let nrm = (-d.1, d.0);
        let pts: Vec<Pt> = mot.iter().map(|m| {
            let k = sign * m.1;
            (a.0 + m.0 * d.0 + k * nrm.0, a.1 + m.0 * d.1 + k * nrm.1)
        }).collect();
        for i in 0..pts.len() - 1 {
            rec(pts[i], pts[i + 1], dep - 1, sign, mot, unit, out);
        }
    }
    let mut out = vec![poly[0]];
    for i in 0..poly.len() - 1 {
        rec(poly[i], poly[i + 1], depth, if i % 2 == 0 { 1.0 } else { -1.0 }, &mot, unit, &mut out);
    }
    out
}

fn symbols(p: &[Pt], unit: f64) -> String {
    let q: Vec<Pt> = rdp(p, 0.25 * unit).into_iter().map(|i| p[i]).collect();
    if q.len() < 3 {
        return "S".into();
    }
    let h: Vec<f64> = q.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect();
    let t = pyfloat::radians(15.0);
    h.windows(2).map(|w| {
        let x = npmath::pymod(w[1] - w[0] + PI, TAU) - PI;
        if x > t { 'L' } else if x < -t { 'R' } else { 'S' }
    }).collect()
}

/// `_rules(text)`.
fn parse_rules(txt: &str) -> std::collections::HashMap<char, String> {
    let mut out = std::collections::HashMap::new();
    for part in txt.replace(' ', "").split(',') {
        if let Some((k, v)) = part.split_once('=') {
            if ["L", "R", "S"].contains(&k) && v.chars().all(|c| "LRS".contains(c)) {
                out.insert(k.chars().next().unwrap(), v.to_string());
            }
        }
    }
    out
}

fn g_lsys(p: &[Pt], unit: f64, o: &Opts) -> Vec<Pt> {
    let rules = parse_rules(&o.rules);
    let mut s: String = symbols(p, unit).chars().take(60).collect();
    if s.is_empty() {
        s = "S".into();
    }
    for _ in 0..o.depth {
        s = s.chars().map(|c| rules.get(&c).cloned().unwrap_or_else(|| c.to_string())).collect();
        if s.len() > 900 {
            s.truncate(900);
            break;
        }
    }
    let a = pyfloat::radians(o.angle);
    let step = 0.5 * unit;
    let (mut pos, mut h) = ((0.0, 0.0), 0.0f64);
    let mut out = vec![pos];
    for c in s.chars() {
        if c == 'L' {
            h -= a;
        } else if c == 'R' {
            h += a;
        }
        pos = (pos.0 + step * pyfloat::cos(h), pos.1 + step * pyfloat::sin(h));
        out.push(pos);
    }
    out
}

fn g_codebook(p: &[Pt], rng: &mut Rng, unit: f64, o: &Opts) -> Result<Vec<Pt>, String> {
    const M: usize = 12;
    let t = resample(p, unit / M as f64);
    let n_tok = (t.len() - 1) / M;
    if n_tok < 2 {
        return Ok(t);
    }
    let mut x: Vec<Vec<f64>> = Vec::with_capacity(n_tok);
    let mut heads = Vec::with_capacity(n_tok);
    for i in 0..n_tok {
        let seg = &t[i * M..(i + 1) * M + 1];
        let d: Vec<Pt> = seg.iter().map(|&q| sub(q, seg[0])).collect();
        let h0 = (seg[1].1 - seg[0].1).atan2(seg[1].0 - seg[0].0);
        x.push(matmul_n22(&d, rot_t(-h0)).into_iter().flat_map(|q| [q.0, q.1]).collect());
        heads.push(h0);
    }
    let kk = (o.k as usize).min(n_tok);
    let mut c: Vec<Vec<f64>> = rng.choice_noreplace(n_tok, kk)?.into_iter().map(|i| x[i].clone()).collect();
    let labels = |c: &[Vec<f64>]| -> Vec<usize> {
        x.iter().map(|xi| {
            let d: Vec<f64> = c.iter().map(|ck| {
                let sq: Vec<f64> = xi.iter().zip(ck).map(|(a, b)| (a - b) * (a - b)).collect();
                npmath::sum(&sq)
            }).collect();
            argmin_first(&d)
        }).collect()
    };
    for _ in 0..25 {
        let lab = labels(&c);
        for (k, ck) in c.iter_mut().enumerate() {
            let rows: Vec<&Vec<f64>> = (0..n_tok).filter(|&i| lab[i] == k).map(|i| &x[i]).collect();
            if rows.is_empty() {
                continue;
            }
            let mut acc = rows[0].clone();
            for r in &rows[1..] {
                for (a, b) in acc.iter_mut().zip(r.iter()) {
                    *a += b;
                }
            }
            let n = rows.len() as f64;
            *ck = acc.into_iter().map(|a| a / n).collect();
        }
    }
    let lab = labels(&c);
    let mut pos = t[0];
    let mut out = vec![pos];
    for i in 0..n_tok {
        let pts: Vec<Pt> = c[lab[i]].chunks(2).map(|w| (w[0], w[1])).collect();
        let shape = matmul_n22(&pts, rot_t(heads[i]));
        out.extend(shape[1..].iter().map(|&q| add(q, pos)));
        pos = *out.last().unwrap();
    }
    if t.len() - 1 > n_tok * M {
        let base = t[n_tok * M];
        out.extend(t[n_tok * M + 1..].iter().map(|&q| add(sub(q, base), pos)));
    }
    Ok(out)
}

/// `speak(grammar, points, rng, unit, opts, land_end)`.
pub fn speak(grammar: &str, points: &[Pt], rng: &mut Rng, unit: f64, o: &Opts, land_end: bool) -> Result<Vec<Pt>, String> {
    let p = dedupe(points);
    if p.len() < 3 || *arclength(&p).last().unwrap() < 1e-9 {
        return Ok(p);
    }
    let q = match grammar {
        "compass" => g_compass(&p, rng, unit, o),
        "ruler" => g_ruler(&p, unit, o)?,
        "stair" => g_stair(&p, rng, unit),
        "koch" => g_koch(&p, rng, unit, o),
        "lsys" => g_lsys(&p, unit, o),
        "codebook" => g_codebook(&p, rng, unit, o)?,
        g => return Err(format!("unknown grammar {g:?}")),
    };
    let mut q = dedupe(&q);
    if q.len() < 2 {
        q = vec![p[0], *p.last().unwrap()];
    }
    let (a, b) = (p[0], *p.last().unwrap());
    Ok(if land_end { land(&q, a, b, unit) } else { q.iter().map(|&x| add(sub(x, q[0]), a)).collect() })
}

// ---------------------------------------------------------------------------
// handover
// ---------------------------------------------------------------------------

/// `_kappa(p, step)`.
fn kappa(p: &[Pt], step: f64) -> Vec<f64> {
    let th: Vec<f64> = p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect();
    let th = npmath::unwrap(&th);
    let mut k: Vec<f64> = npmath::gradient(&th).into_iter().map(|x| x / step).collect();
    k.push(*k.last().unwrap());
    k
}

/// `choose_stretches(mark, rng, share=, stretch=, at=)`.
pub fn choose_stretches(m: &Mark, rng: &mut Rng, share: f64, stretch: f64, at: &str) -> Vec<(f64, f64)> {
    let s = arclength(&m.points);
    let l = *s.last().unwrap();
    if l <= 0.0 || share <= 0.0 {
        return Vec::new();
    }
    let ln = pyfloat::min(stretch, 0.45 * l);
    let n = pyfloat::round(share * l / ln).max(1) as usize;
    let mut cands: Vec<f64> = Vec::new();
    if at == "seams" && m.ch.contains_key("voice") {
        let v = &m.ch["voice"];
        cands = (0..v.len().saturating_sub(1)).filter(|&i| v[i + 1] - v[i] != 0.0).map(|i| s[i]).collect();
    } else if at == "straight" {
        let step = 0.5;
        let q = kitnib::resampled(m, step);
        let kq: Vec<f64> = kappa(&q.points, step).into_iter().map(f64::abs).collect();
        let ks = gaussian_filter1d(&kq, ln / step / 3.0, Mode::Nearest);
        let sq = arclength(&q.points);
        let mut order: Vec<usize> = (0..ks.len()).collect();
        order.sort_by(|&a, &b| ks[a].partial_cmp(&ks[b]).unwrap_or(std::cmp::Ordering::Equal));
        cands = order.into_iter().map(|i| sq[i]).collect();
    } else if at == "random" {
        let mut c: Vec<f64> = (0..4 * n).map(|_| rng.uniform(0.5 * ln, l - 0.5 * ln)).collect();
        c.sort_by(|a, b| a.partial_cmp(b).unwrap());
        rng.shuffle(&mut c);
        cands = c;
    }
    if at == "seams" && cands.len() < n {
        let ls = npmath::linspace(0.0, l, n + 2);
        cands.extend_from_slice(&ls[1..ls.len() - 1]);
    }
    if at == "even" || cands.is_empty() {
        let ls = npmath::linspace(0.0, l, n + 2);
        cands = ls[1..ls.len() - 1].to_vec();
    }
    let mut chosen: Vec<(f64, f64)> = Vec::new();
    for c in cands {
        let (a, b) = (pyfloat::max(c - ln / 2.0, 0.0), pyfloat::min(c + ln / 2.0, l));
        if b - a < 0.3 * ln {
            continue;
        }
        if chosen.iter().any(|&(x0, x1)| !(b + 0.4 * ln < x0 || a - 0.4 * ln > x1)) {
            continue;
        }
        chosen.push((a, b));
        if chosen.len() >= n {
            break;
        }
    }
    chosen.sort_by(|x, y| x.partial_cmp(y).unwrap());
    chosen
}

/// `hand_over(mark, intervals, grammars, rng, unit, opts)`.
pub fn hand_over(m: &Mark, iv: &[(f64, f64)], grammars: &[&str], rng: &mut Rng, unit: f64, o: &Opts) -> Result<Mark, String> {
    if iv.is_empty() {
        let mut out = m.clone();
        out.ch.insert("machine".into(), vec![0.0; m.points.len()]);
        return Ok(out);
    }
    let s = arclength(&m.points);
    let mut voices: Vec<String> = match &m.meta.voices {
        Some(v) => (**v).clone(),
        None => vec!["hand".into()],
    };
    let mut vidx = std::collections::HashMap::new();
    for g in grammars {
        let name = format!("machine:{g}");
        if !voices.contains(&name) {
            voices.push(name.clone());
        }
        vidx.insert(*g, voices.iter().position(|v| *v == name).unwrap() as f64);
    }
    let base_v = m.ch.get("voice").cloned().unwrap_or_else(|| vec![0.0; m.points.len()]);
    let xs: Vec<f64> = m.points.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = m.points.iter().map(|q| q.1).collect();
    let (mut pts, mut s_src, mut mach, mut vo): (Vec<Pt>, Vec<f64>, Vec<f64>, Vec<f64>) = (vec![], vec![], vec![], vec![]);
    let take = |sel: &dyn Fn(f64) -> bool, pts: &mut Vec<Pt>, s_src: &mut Vec<f64>, mach: &mut Vec<f64>, vo: &mut Vec<f64>| {
        for i in 0..s.len() {
            if sel(s[i]) {
                pts.push(m.points[i]);
                s_src.push(s[i]);
                mach.push(0.0);
                vo.push(base_v[i]);
            }
        }
    };
    let mut cur = 0.0;
    for (j, &(a, b)) in iv.iter().enumerate() {
        let g = grammars[j % grammars.len()];
        take(&|x| x >= cur && x < a, &mut pts, &mut s_src, &mut mach, &mut vo);
        let at = |v: f64| (npmath::interp(&[v], &s, &xs)[0], npmath::interp(&[v], &s, &ys)[0]);
        let mut seg = vec![at(a)];
        seg.extend((0..s.len()).filter(|&i| s[i] > a && s[i] < b).map(|i| m.points[i]));
        seg.push(at(b));
        let q = speak(g, &seg, rng, unit, o, true)?;
        let sq = arclength(&q);
        let den = pyfloat::max(*sq.last().unwrap(), 1e-12);
        s_src.extend(sq.iter().map(|&x| a + (b - a) * x / den));
        mach.extend(std::iter::repeat((gi(g) + 1) as f64).take(q.len()));
        vo.extend(std::iter::repeat(vidx[g]).take(q.len()));
        pts.extend(q);
        cur = b;
    }
    take(&|x| x > cur, &mut pts, &mut s_src, &mut mach, &mut vo);
    let mut keep = vec![true];
    keep.extend(pts.windows(2).map(|w| rn(w[1].0 - w[0].0, w[1].1 - w[0].1) > 1e-9));
    let pick = |v: &[f64]| -> Vec<f64> { v.iter().zip(&keep).filter(|(_, &k)| k).map(|(&x, _)| x).collect() };
    let s_new = pick(&s_src);
    let mut out = kitnib::remap(m, &s_new);
    out.points = pts.iter().zip(&keep).filter(|(_, &k)| k).map(|(&p, _)| p).collect();
    out.ch.insert("machine".into(), pick(&mach));
    out.ch.insert("voice".into(), pick(&vo));
    let mut machines: BTreeSet<usize> = m.meta.machines.iter().map(|g| gi(g)).collect();
    machines.extend(grammars.iter().map(|g| gi(g)));
    out.meta.machines = machines.into_iter().map(|i| GRAMMARS[i].to_string()).collect();
    out.meta.voices = Some(Arc::new(voices));
    Ok(out)
}

fn opts_of(sp: &Map<String, Value>) -> Opts {
    Opts {
        k: sp["k"].as_i64().unwrap(),
        angle: sp["angle"].as_f64().unwrap(),
        rules: sp["rules"].as_str().unwrap().to_string(),
        depth: sp["depth"].as_i64().unwrap(),
        overshoot: sp["overshoot"].as_f64().unwrap(),
    }
}

/// The `handover` modulator.
pub fn handover(ctx: &Ctx, sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    let (a, b) = (sp["a"].as_str().unwrap(), sp["b"].as_str().unwrap());
    let grammars: Vec<&str> = if b == "none" { vec![a] } else { vec![a, b] };
    let o = opts_of(sp);
    let f = |k: &str| sp[k].as_f64().unwrap();
    let mut out = Vec::with_capacity(marks.len());
    for (i, m) in marks.into_iter().enumerate() {
        if m.points.len() < 3 || kitnib::length(&m.points) <= 0.0 {
            let mut m = m;
            m.ch.insert("machine".into(), vec![0.0; m.points.len()]);
            out.push(m);
            continue;
        }
        let mut rng = ctx.rng(&[Tag::Str("handover"), Tag::Int(i as u64)]);
        let iv = choose_stretches(&m, &mut rng, f("share"), f("stretch"), sp["at"].as_str().unwrap());
        out.push(hand_over(&m, &iv, &grammars, &mut rng, f("unit"), &o)?);
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// annotate
// ---------------------------------------------------------------------------

/// `chart_tempo(M, box, label_h=)`.
pub fn chart_tempo(m: &Measured, bx: [f64; 4], label_h: f64) -> Vec<Poly> {
    let [x0, y0, w, h] = bx;
    let (s, l, r) = (&m.s, m.l, m.rr);
    let ak: Vec<f64> = m.kappa.iter().map(|x| x.abs()).collect();
    let ks = gaussian_filter1d(&ak, pyfloat::max(0.006 * r / m.h, 1.0), Mode::Nearest);
    let mut lanes: Vec<(&str, Vec<f64>)> = vec![("V 2/3", ks.iter().map(|&k| np_pow(k * r + 1.0, -1.0 / 3.0)).collect())];
    if m.dance_t.iter().any(|x| x.is_finite()) {
        lanes.push(("T", m.dance_t.iter().map(|&x| if x.is_nan() { 0.0 } else if x == f64::INFINITY { f64::MAX }
                                              else if x == f64::NEG_INFINITY { f64::MIN } else { x }).collect()));
    }
    if kitmeasure::ptp(m.r.iter().copied()) > 1e-9 {
        lanes.push(("R", m.r.clone()));
    }
    let gut = lanes.iter().map(|(nm, _)| text_width(nm, label_h)).fold(f64::NEG_INFINITY, pyfloat::max) + 2.0;
    let (xa, wa) = (x0 + gut, w - gut);
    let lh = h / lanes.len() as f64;
    let mut out = Vec::new();
    for (j, (nm, v)) in lanes.iter().enumerate() {
        let yb = y0 + (j as f64 + 0.9) * lh;
        let v = gaussian_filter1d(v, 2.0, Mode::Nearest);
        let (lo, hi) = (vmin(&v), vmax(&v));
        let den = pyfloat::max(hi - lo, 1e-9);
        out.push(s.iter().zip(&v).map(|(&si, &vi)| (xa + si / l * wa, yb - (vi - lo) / den * 0.78 * lh)).collect());
        out.push(rule(xa, yb, xa + wa, yb));
        out.extend(text(nm, xa - 1.5, yb - 0.4 * lh - label_h / 2.0, label_h, Anchor::Right));
        out.extend(text(&kitmeasure::num(hi, 2), xa + wa, yb - 0.78 * lh - label_h - 0.5, 0.7 * label_h, Anchor::Right));
    }
    out
}

/// `draw_chart(kind, marks, box, rows=, label_h=)`.
pub fn draw_chart(kind: &str, marks: &[&Mark], bx: [f64; 4], rows: i64, label_h: f64) -> Vec<Poly> {
    let Some(m) = measure(marks, None) else { return Vec::new() };
    if m.l <= 0.0 {
        return Vec::new();
    }
    let polys = match kind {
        "kappa" => kitmeasure::chart_kappa(&m, bx, rows, label_h),
        "route" => kitmeasure::chart_route(&m, bx, label_h),
        "tempo" => chart_tempo(&m, bx, label_h),
        "phase" => kitmeasure::chart_phase(&m, bx, label_h),
        "atlas" => kitmeasure::chart_atlas(&m, bx, label_h, 40),
        _ => kitmeasure::chart_ledger(&m, bx, label_h),
    };
    polys.into_iter().filter(|p| p.len() >= 2).collect()
}

/// `shadow(marks, measure_of=, gap=, gain=)` (voices_machine_diagram's).
pub fn shadow(marks: &[&Mark], measure_of: &str, gap: f64, gain: f64) -> Vec<Poly> {
    let Some(m) = measure(marks, None) else { return Vec::new() };
    if m.l <= 0.0 {
        return Vec::new();
    }
    let v: Vec<f64> = match measure_of {
        "tempo" => m.kappa.iter().map(|&k| np_pow(k.abs() * m.rr + 0.5, -1.0 / 3.0)).collect(),
        "route" => m.voice.clone(),
        _ => m.kappa.iter().map(|k| k.abs()).collect(),
    };
    let v = gaussian_filter1d(&v, 3.0, Mode::Nearest);
    let lo = vmin(&v);
    let den = pyfloat::max(kitmeasure::ptp(v.iter().copied()), 1e-9);
    let v: Vec<f64> = v.iter().map(|&x| (x - lo) / den).collect();
    let mut out = Vec::new();
    for (i0, i1, _) in runs(&m.mark) {
        let p = &m.p[i0..i1];
        if p.len() < 3 {
            continue;
        }
        let nr = normals(p);
        out.push((0..p.len()).map(|j| {
            let o = gap + gain * v[i0 + j];
            (p[j].0 + nr[j].0 * o, p[j].1 + nr[j].1 * o)
        }).collect());
    }
    out
}

/// `_chart_marks(polys, template, kind, drawn_by)` + annotate's meta (part, voice_id "annotate").
fn chart_marks(polys: Vec<Poly>, tmpl: &[String], kind: &str, part: usize) -> Vec<Mark> {
    polys.into_iter().map(|p| {
        let n = p.len();
        let mut m = Mark::new(p);
        for c in tmpl {
            if !["phi", "W", "M"].contains(&c.as_str()) {
                m.ch.insert(c.clone(), vec![0.0; n]);
            }
        }
        for c in ["r", "voice", "machine"] {
            m.ch.insert(c.into(), vec![0.0; n]);
        }
        m.part = part;
        m.meta.voices = Some(Arc::new(vec![format!("diagram:{kind}")]));
        m.meta.vrole = Some("chart");
        m
    }).collect()
}

/// The `annotate` modulator (`drawn_by` null; see `unported_params`).
pub fn annotate(ctx: &Ctx, sp: &Map<String, Value>, marks: Vec<Mark>) -> Result<Vec<Mark>, String> {
    if !marks.iter().any(|m| m.points.len() >= 2) {
        return Ok(marks);
    }
    let f = |k: &str| sp[k].as_f64().unwrap();
    let (chart, layout) = (sp["chart"].as_str().unwrap(), sp["layout"].as_str().unwrap());
    let (rows, label_h, split) = (sp["rows"].as_i64().unwrap(), f("label_h"), f("split"));
    let mut tmpl = marks[0].channel_names();
    for m in &marks[1..] {
        let n = m.channel_names();
        tmpl.retain(|c| n.contains(c));
    }
    let [x0, y0, w, h] = ctx.box_;
    let (drawing, polys) = if layout == "shadow" {
        let refs: Vec<&Mark> = marks.iter().collect();
        let of = if chart == "tempo" || chart == "route" { chart } else { "kappa" };
        let polys = shadow(&refs, of, f("gap"), f("gain"));
        (marks.clone(), polys)
    } else {
        let pad = 0.04 * if layout == "below" { h } else { w };
        let (dbox, cbox) = if layout == "below" {
            ([x0, y0, w, h * (1.0 - split) - pad / 2.0], [x0, y0 + h * (1.0 - split) + pad / 2.0, w, h * split - pad / 2.0])
        } else {
            ([x0, y0, w * (1.0 - split) - pad / 2.0, h], [x0 + w * (1.0 - split) + pad / 2.0, y0, w * split - pad / 2.0, h])
        };
        let drawing = kitmeasure::refit(&marks, dbox);
        let refs: Vec<&Mark> = drawing.iter().collect();
        let polys = draw_chart(chart, &refs, cbox, rows, label_h);
        (drawing, polys)
    };
    let polys = super::kitdrawn::drawn_by(ctx, sp, polys, label_h, false)?;
    let kind = if layout == "shadow" { format!("shadow:{chart}") } else { chart.to_string() };
    let part = marks[0].part;
    let mut out = drawing;
    out.extend(chart_marks(polys, &tmpl, &kind, part));
    Ok(out)
}

/// The `machine` voice: a learned hand's line re-spoken by one machine rule.
pub fn machine(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let grammar = v["grammar"].as_str().unwrap();
    let hand = v["hand"].as_str().unwrap();
    let seed = match v.get("source_part").and_then(Value::as_i64) {
        Some(o) => ctx.sheet_seed + o,
        None => ctx.seed,
    };
    let gctx = Ctx { frame: ctx.frame, sheet_seed: ctx.sheet_seed, box_: ctx.box_, seed, stage: ctx.stage.clone(),
                     module: ctx.module.clone(), lib: ctx.lib };
    let pts = super::kitmods::raw_drift(&gctx, &[hand], v["length"].as_f64().unwrap(), false)?.points;
    let (mut lo, mut hi) = (pts[0], pts[0]);
    for &(x, y) in &pts {
        lo = (lo.0.min(x), lo.1.min(y));
        hi = (hi.0.max(x), hi.1.max(y));
    }
    let diag = super::npmath::hypot(hi.0 - lo.0, hi.1 - lo.1);
    let u = v["unit"].as_f64().unwrap() * diag * if grammar == "codebook" { 3.0 } else { 1.0 };
    let mut rng = gctx.rng(&[Tag::Str("speak"), Tag::Str(grammar)]);
    let q = speak(grammar, &pts, &mut rng, u, &opts_of(v), grammar != "lsys")?;
    let gi = ["compass", "ruler", "stair", "koch", "lsys", "codebook"].iter().position(|g| *g == grammar).unwrap() + 1;
    let n = q.len();
    let mut ms = super::kit::fitted(vec![(q, None, None)], ctx.box_);
    for m in &mut ms {
        m.ch.insert("voice".into(), vec![0.0; n]);
        m.ch.insert("machine".into(), vec![gi as f64; n]);
        m.meta.voices = Some(Arc::new(vec![format!("machine:{grammar}")]));
        m.meta.machines = vec![grammar.to_string()];
    }
    Ok(ms)
}

/// The `diagram` voice: the measurement of a drift line (optionally handed over to machines), drawn
/// as a chart in the part's box (or an `aspect` box centred in it), optionally by a hand.
pub fn diagram(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| v[k].as_f64().unwrap();
    let hands: Vec<&str> = v["hands"].as_array().unwrap().iter().map(|h| h.as_str().unwrap()).collect();
    let gseed = match v.get("of_part").and_then(Value::as_i64) {
        Some(o) => ctx.sheet_seed + o,
        None => ctx.seed,
    };
    let gctx = Ctx { frame: ctx.frame, sheet_seed: ctx.sheet_seed, box_: ctx.box_, seed: gseed, stage: ctx.stage.clone(),
                     module: ctx.module.clone(), lib: ctx.lib };
    let mut m = super::kitmods::raw_drift(&gctx, &hands, f("length"), v["joins"].as_str() == Some("chain"))?;
    let grammars: Vec<&str> = ["machine_a", "machine_b"].iter().map(|k| v[*k].as_str().unwrap()).filter(|g| *g != "none").collect();
    if !grammars.is_empty() && f("share") > 0.0 {
        let p = &m.points;
        let diag = kitmeasure::ptp(p.iter().map(|q| q.0)).hypot(kitmeasure::ptp(p.iter().map(|q| q.1)));
        let mut rng = ctx.rng(&[Tag::Str("handover")]);
        let iv = choose_stretches(&m, &mut rng, f("share"), 0.06 * kitnib::length(&m.points), "seams");
        let o = Opts { k: 5, angle: 72.0, rules: "L=LSR,R=RRS,S=SL".into(), depth: 2, overshoot: 0.25 };
        m = hand_over(&m, &iv, &grammars, &mut rng, 0.02 * diag, &o)?;
    }
    let mut bx = ctx.box_;
    if let Some(aspect) = v.get("aspect").and_then(Value::as_f64) {
        let [x0, y0, w, h] = bx;
        let (w2, h2) = if w / h < aspect { (w, w / aspect) } else { (h * aspect, h) };
        bx = [x0 + (w - w2) / 2.0, y0 + (h - h2) / 2.0, w2, h2];
    }
    let chart = v["chart"].as_str().unwrap();
    let polys = draw_chart(chart, &[&m], bx, v["rows"].as_i64().unwrap(), f("label_h"));
    let polys = super::kitdrawn::drawn_by(ctx, v, polys, f("label_h"), false)?;
    let mut out = chart_marks(polys, &[], chart, 0);
    for mk in &mut out {
        mk.meta.vrole = None;
    }
    Ok(out)
}

/// A machine-family spec this file does not run.
pub fn unported_params(_id: &str, _spec: &Map<String, Value>) -> Option<String> {
    None
}

/// `annotate`'s reach.
pub fn annotate_reach(p: &Map<String, Value>) -> f64 {
    if p["layout"].as_str() == Some("shadow") { p["gap"].as_f64().unwrap() + p["gain"].as_f64().unwrap() } else { 0.0 }
}
