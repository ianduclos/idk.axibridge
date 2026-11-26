//! `grammar` <- axibridge/sources/grammar.py
//!
//! A shape grammar of cubic-Bezier motifs placed by affine frames, a seeded
//! budget of violations at salient sites, then adaptive de Casteljau
//! flattening. The Python mixes ints and floats in frames and motif points
//! (`_trs(0, 0, ang)`, `(-1, 0, 0, 1, 0, 0)`); doubles reproduce every value
//! exactly (small ints are exact and int*float converts first). The only
//! possible divergence would be the sign of a zero, and every coordinate is
//! finally `x * s + ox` with `ox >= 2`, so no zero sign reaches the output.
//! `sorted(..., reverse=True)` is stable, like Rust's `sort_by`.

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{self, cos, dist, hypot, sin};
use crate::pyrandom::PyRandom;
use crate::registry::SourceModule;
use std::f64::consts::TAU;

/// (a, b, c, d, e, f): (x, y) -> (a x + c y + e, b x + d y + f)
type Frame = [f64; 6];
type Cubic = [Pt; 4];
type Motif = Vec<Vec<Cubic>>;

const MAX_EMISSIONS: usize = 1400;

fn compose(m: Frame, n: Frame) -> Frame {
    let [a1, b1, c1, d1, e1, f1] = m;
    let [a2, b2, c2, d2, e2, f2] = n;
    [a1 * a2 + c1 * b2, b1 * a2 + d1 * b2, a1 * c2 + c1 * d2, b1 * c2 + d1 * d2,
     a1 * e2 + c1 * f2 + e1, b1 * e2 + d1 * f2 + f1]
}

fn apply(m: Frame, p: Pt) -> Pt {
    let [a, b, c, d, e, f] = m;
    (a * p.0 + c * p.1 + e, b * p.0 + d * p.1 + f)
}

fn trs(tx: f64, ty: f64, rot: f64, s: f64) -> Frame {
    let (cs, sn) = (s * cos(rot), s * sin(rot));
    [cs, sn, -sn, cs, tx, ty]
}

const MIRROR_X: Frame = [-1.0, 0.0, 0.0, 1.0, 0.0, 0.0];

/// `_flatten`: adaptive de Casteljau into `out`
fn flatten(c: Cubic, tol: f64, out: &mut Vec<Pt>) {
    let [p0, p1, p2, p3] = c;
    let (dx, dy) = (p3.0 - p0.0, p3.1 - p0.1);
    let n = hypot(dx, dy);
    let d = if n < 1e-12 {
        pyfloat::max(dist(p1, p0), dist(p2, p0))
    } else {
        pyfloat::max(((p1.0 - p0.0) * dy - (p1.1 - p0.1) * dx).abs(),
                     ((p2.0 - p0.0) * dy - (p2.1 - p0.1) * dx).abs()) / n
    };
    if d <= tol {
        out.push(p3);
        return;
    }
    let mid = |a: Pt, b: Pt| ((a.0 + b.0) / 2.0, (a.1 + b.1) / 2.0);
    let (ab, bc, cd) = (mid(p0, p1), mid(p1, p2), mid(p2, p3));
    let (abc, bcd) = (mid(ab, bc), mid(bc, cd));
    let abcd = mid(abc, bcd);
    flatten([p0, ab, abc, abcd], tol, out);
    flatten([abcd, bcd, cd, p3], tol, out);
}

fn stem() -> Motif {
    vec![vec![[(0.0, 0.0), (0.10, -0.35), (-0.08, -0.68), (0.0, -1.0)]]]
}

fn petal() -> Motif {
    vec![vec![[(0.0, 0.0), (0.22, -0.30), (0.18, -0.75), (0.0, -1.0)],
              [(0.0, -1.0), (-0.18, -0.75), (-0.22, -0.30), (0.0, 0.0)]]]
}

fn tile() -> Motif {
    vec![vec![[(0.0, 0.5), (0.30, 0.05), (0.70, 0.95), (1.0, 0.5)]],
         vec![[(0.5, 0.5), (0.62, 0.68), (0.55, 0.82), (0.42, 0.72)],
              [(0.42, 0.72), (0.33, 0.65), (0.40, 0.56), (0.48, 0.58)]]]
}

fn curl() -> Motif {
    vec![vec![[(0.0, 0.0), (0.30, -0.45), (0.42, -0.60), (0.18, -0.72)],
              [(0.18, -0.72), (-0.06, -0.84), (-0.10, -0.55), (0.06, -0.50)]]]
}

/// `_shift`: a motif moved by `_trs(dx, dy)`
fn shift(m: Motif, dx: f64, dy: f64) -> Motif {
    let t = trs(dx, dy, 0.0, 1.0);
    m.into_iter().map(|sub| sub.into_iter().map(|seg| seg.map(|q| apply(t, q))).collect()).collect()
}

/// `_Emission`: one placed motif (indices into a motif table)
struct Emission {
    frame: Frame,
    motif: usize, // 0 = the grammar's own word, 1 = the alien
    anchor: Pt,
}

impl Emission {
    fn new(frame: Frame, anchor: Pt) -> Self {
        Emission { frame, motif: 0, anchor: apply(frame, anchor) }
    }
}

fn grow_branching(iterations: i64) -> Vec<Emission> {
    let mut out = Vec::new();
    let mut sites: Vec<Frame> = vec![trs(0.0, 0.0, 0.0, 1.0)];
    for _ in 0..iterations {
        let mut nxt = Vec::new();
        for &f in &sites {
            out.push(Emission::new(f, (0.0, -0.5)));
            if out.len() >= MAX_EMISSIONS {
                return out;
            }
            let tip = trs(0.0, -1.0, 0.0, 1.0);
            for ang in [0.55, -0.55] {
                nxt.push(compose(f, compose(tip, trs(0.0, 0.0, ang, 0.72))));
            }
        }
        sites = nxt;
    }
    out
}

fn grow_band(iterations: i64) -> Vec<Emission> {
    let mut out = Vec::new();
    let tiles = std::cmp::min(iterations * 4, 48);
    for row in 0..2 {
        for k in 0..tiles {
            let mut f = if row == 0 {
                trs(k as f64, 0.0, 0.0, 1.0)
            } else {
                compose(trs(k as f64, 2.0, 0.0, 1.0), [1.0, 0.0, 0.0, -1.0, 0.0, 0.0])
            };
            if k % 2 == 1 {
                f = compose(f, compose(trs(1.0, 0.0, 0.0, 1.0), MIRROR_X));
            }
            out.push(Emission::new(f, (0.5, 0.5)));
            if out.len() >= MAX_EMISSIONS {
                return out;
            }
        }
    }
    out
}

fn grow_radial(iterations: i64) -> Vec<Emission> {
    let mut out = Vec::new();
    let n = 11i64;
    let (mut radius, mut scale) = (1.6f64, 1.0f64);
    for ring in 0..iterations {
        for k in 0..n {
            let theta = TAU * k as f64 / n as f64 + (TAU / n as f64 / 2.0) * (ring % 2) as f64;
            let f = compose(trs(0.0, 0.0, theta, 1.0),
                            compose(trs(0.0, -radius, 0.0, 1.0), trs(0.0, 0.0, 0.0, scale)));
            out.push(Emission::new(f, (0.0, -0.5)));
            if out.len() >= MAX_EMISSIONS {
                return out;
            }
        }
        radius *= 0.62;
        scale *= 0.62;
    }
    out
}

pub struct GrammarParams {
    pub grammar: String,
    pub iterations: i64,
    pub size: f64,
    pub budget: i64,
    pub violation: f64,
    pub salience_bias: f64,
    pub flatten_tol: f64,
    pub seed: i64,
}

impl FromParams for GrammarParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(GrammarParams {
            grammar: r.choice("grammar", "branching", &["branching", "band", "radial"])?,
            iterations: r.int("iterations", 5, ge_le(1.0, 8.0))?,
            size: r.float("size", 120.0, ge_le(10.0, 280.0))?,
            budget: r.int("budget", 2, ge_le(0.0, 16.0))?,
            violation: r.float("violation", 0.2, ge_le(0.0, 1.0))?,
            salience_bias: r.float("salience_bias", 0.7, ge_le(0.0, 1.0))?,
            flatten_tol: r.float("flatten_tol", 0.05, ge_le(0.05, 1.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

fn list_min(v: &[f64]) -> f64 {
    v[1..].iter().fold(v[0], |a, &b| pyfloat::min(a, b))
}
fn list_max(v: &[f64]) -> f64 {
    v[1..].iter().fold(v[0], |a, &b| pyfloat::max(a, b))
}

/// `Grammar._transgress`
fn transgress(em: &mut [Emission], p: &GrammarParams) {
    if p.budget == 0 || em.is_empty() {
        return;
    }
    let mut rng = PyRandom::new((p.seed * 31 + 7) as i128);
    let xs: Vec<f64> = em.iter().map(|e| e.anchor.0).collect();
    let ys: Vec<f64> = em.iter().map(|e| e.anchor.1).collect();
    let (cx, cy) = ((list_min(&xs) + list_max(&xs)) / 2.0, (list_min(&ys) + list_max(&ys)) / 2.0);
    let span = pyfloat::max(pyfloat::max(list_max(&xs) - list_min(&xs), list_max(&ys) - list_min(&ys)), 1e-9);
    let scales: Vec<f64> = em.iter().map(|e| (e.frame[0] * e.frame[3] - e.frame[1] * e.frame[2]).abs().sqrt()).collect();
    let ms = list_max(&scales);
    let max_scale = if ms != 0.0 { ms } else { 1.0 }; // `max(...) or 1.0`
    let salience = |i: usize| {
        let e = &em[i];
        let dc = dist(e.anchor, (cx, cy)) / span;
        let da = pyfloat::min((e.anchor.0 - cx).abs(), (e.anchor.1 - cy).abs()) / span;
        let positional = 0.6 * (1.0 - pyfloat::min(dc * 2.0, 1.0)) + 0.4 * (1.0 - pyfloat::min(da * 4.0, 1.0));
        positional * (0.35 + 0.65 * scales[i] / max_scale)
    };
    // keys are computed once each, in list order (that is when rng.random() is drawn)
    let keys: Vec<f64> = (0..em.len())
        .map(|i| p.salience_bias * salience(i) + (1.0 - p.salience_bias) * rng.random())
        .collect();
    let mut order: Vec<usize> = (0..em.len()).collect();
    order.sort_by(|&a, &b| keys[b].partial_cmp(&keys[a]).unwrap()); // stable, descending
    for &i in order.iter().take(p.budget as usize) {
        let kind = rng.random();
        let (ax, ay) = em[i].anchor;
        if kind < 0.45 {
            let sign = if rng.random() < 0.5 { 1.0 } else { -1.0 };
            let ang = (0.08 + 0.45 * p.violation) * sign;
            let delta = compose(trs(ax, ay, ang, 1.0), trs(-ax, -ay, 0.0, 1.0));
            em[i].frame = compose(delta, em[i].frame);
        } else if kind < 0.80 {
            let sign = if rng.random() < 0.5 { 1.0 } else { -1.0 };
            let f = 1.0 + (0.12 + 0.50 * p.violation) * sign;
            let delta = compose(trs(ax, ay, 0.0, f), trs(-ax, -ay, 0.0, 1.0));
            em[i].frame = compose(delta, em[i].frame);
        } else {
            em[i].motif = 1;
        }
    }
}

pub struct Grammar;

impl SourceModule for Grammar {
    type P = GrammarParams;
    const ID: &'static str = "grammar";

    fn generate(p: &GrammarParams) -> PathDocument {
        let (mut em, motifs): (Vec<Emission>, [Motif; 2]) = match p.grammar.as_str() {
            "band" => (grow_band(p.iterations), [tile(), shift(petal(), 0.5, 1.0)]),
            "radial" => (grow_radial(p.iterations), [petal(), stem()]),
            _ => (grow_branching(p.iterations), [stem(), curl()]),
        };
        transgress(&mut em, p);

        let mut subpaths: Vec<Vec<Cubic>> = Vec::new();
        for e in &em {
            for sub in &motifs[e.motif] {
                subpaths.push(sub.iter().map(|seg| seg.map(|q| apply(e.frame, q))).collect());
            }
        }
        let xs: Vec<f64> = subpaths.iter().flatten().flat_map(|seg| seg.iter().map(|q| q.0)).collect();
        let ys: Vec<f64> = subpaths.iter().flatten().flat_map(|seg| seg.iter().map(|q| q.1)).collect();
        let (w, h) = (list_max(&xs) - list_min(&xs), list_max(&ys) - list_min(&ys));
        let s = p.size / pyfloat::max(pyfloat::max(w, h), 1e-9);
        let (ox, oy) = (-list_min(&xs) * s + 2.0, -list_min(&ys) * s + 2.0);
        let mut paths = Vec::with_capacity(subpaths.len());
        for sub in &subpaths {
            let mut poly = vec![sub[0][0]];
            for &seg in sub {
                flatten(seg, p.flatten_tol / s, &mut poly);
            }
            let mut pts: Vec<Pt> = poly.iter().map(|&(x, y)| (x * s + ox, y * s + oy)).collect();
            if dist(pts[0], pts[pts.len() - 1]) < 1e-6 {
                let n = pts.len();
                pts[n - 1] = pts[0];
            }
            paths.push(Path::open(pts));
        }
        PathDocument {
            layers: vec![Layer::new(1, "grammar", "#26241f", paths)],
            width: Some(w * s + 4.0),
            height: Some(h * s + 4.0),
            source: format!("grammar {}", p.grammar),
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn frames_compose_like_matrices() {
        let a = trs(1.0, 2.0, 0.0, 2.0);
        let b = trs(3.0, 0.0, 0.0, 1.0);
        assert_eq!(apply(compose(a, b), (1.0, 1.0)), apply(a, apply(b, (1.0, 1.0))));
        assert_eq!(apply(MIRROR_X, (2.0, 3.0)), (-2.0, 3.0));
    }

    #[test]
    fn emission_counts() {
        assert_eq!(grow_branching(3).len(), 1 + 2 + 4);
        assert_eq!(grow_band(2).len(), 16);
        assert_eq!(grow_radial(2).len(), 22);
        assert_eq!(grow_branching(20).len(), MAX_EMISSIONS);
    }

    #[test]
    fn straight_cubic_flattens_to_its_end() {
        let mut out = vec![];
        flatten([(0.0, 0.0), (1.0, 0.0), (2.0, 0.0), (3.0, 0.0)], 0.1, &mut out);
        assert_eq!(out, vec![(3.0, 0.0)]);
    }
}
