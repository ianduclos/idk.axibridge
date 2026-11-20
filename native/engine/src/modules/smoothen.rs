//! `smoothen` <- axibridge/effects/smoothen.py
//!
//! Catmull-Rom (Barry-Goldman pyramidal form) through each path's own points,
//! after an optional `[1,2,1]/4` relax. `** alpha` is libm `pow` in both.

use rayon::prelude::*;
use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{dist, max, min, pow};
use crate::registry::EffectModule;

/// Per-path ceiling on generated points.
const MAX_POINTS: i64 = 20_000;

pub struct SmoothenParams {
    pub resolution: f64,
    pub relax: f64,
    pub alpha: f64,
    pub relax_passes: i64,
}

impl FromParams for SmoothenParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(SmoothenParams {
            resolution: r.float("resolution", 0.5, ge_le(0.1, 5.0))?,
            relax: r.float("relax", 0.0, ge_le(0.0, 1.0))?,
            alpha: r.float("alpha", 0.5, ge_le(0.0, 1.0))?,
            relax_passes: r.int("relax_passes", 1, ge_le(1.0, 4.0))?,
        })
    }
}

/// `_dedupe`: drop consecutive duplicates
fn dedupe(points: &[Pt]) -> Vec<Pt> {
    let mut out = vec![points[0]];
    for &p in &points[1..] {
        if p != out[out.len() - 1] {
            out.push(p);
        }
    }
    out
}

/// `_relax`: the `[1,2,1]/4` pass, blended by `amount`; open ends pinned, rings wrap
fn relax(mut points: Vec<Pt>, amount: f64, passes: i64, closed: bool) -> Vec<Pt> {
    for _ in 0..passes {
        if points.len() < 3 {
            return points;
        }
        let n = points.len();
        let mut nxt = Vec::with_capacity(n);
        for i in 0..n {
            if !closed && (i == 0 || i == n - 1) {
                nxt.push(points[i]);
                continue;
            }
            let a = points[(i + n - 1) % n];
            let b = points[i];
            let c = points[(i + 1) % n];
            let sx = (a.0 + 2.0 * b.0 + c.0) / 4.0;
            let sy = (a.1 + 2.0 * b.1 + c.1) / 4.0;
            nxt.push((b.0 + (sx - b.0) * amount, b.1 + (sy - b.1) * amount));
        }
        points = nxt;
    }
    points
}

/// `_knots`
fn knots(p0: Pt, p1: Pt, p2: Pt, p3: Pt, alpha: f64) -> (f64, f64, f64, f64) {
    let t0 = 0.0;
    let t1 = t0 + pow(max(dist(p0, p1), 1e-9), alpha);
    let t2 = t1 + pow(max(dist(p1, p2), 1e-9), alpha);
    let t3 = t2 + pow(max(dist(p2, p3), 1e-9), alpha);
    (t0, t1, t2, t3)
}

/// `_span`: sample p1 -> p2, excluding p2
fn span(out: &mut Vec<Pt>, p0: Pt, p1: Pt, p2: Pt, p3: Pt, alpha: f64, segs: i64) {
    let (t0, t1, t2, t3) = knots(p0, p1, p2, p3, alpha);
    for i in 0..segs {
        let t = t1 + (t2 - t1) * (i as f64 / segs as f64);
        let lerp = |a: Pt, b: Pt, ta: f64, tb: f64| -> Pt {
            let f = (t - ta) / (tb - ta);
            (a.0 + (b.0 - a.0) * f, a.1 + (b.1 - a.1) * f)
        };
        let a1 = lerp(p0, p1, t0, t1);
        let a2 = lerp(p1, p2, t1, t2);
        let a3 = lerp(p2, p3, t2, t3);
        let b1 = lerp(a1, a2, t0, t2);
        let b2 = lerp(a2, a3, t1, t3);
        out.push(lerp(b1, b2, t1, t2));
    }
}

/// `_catmull_rom`
fn catmull_rom(points: &[Pt], resolution: f64, alpha: f64, closed: bool) -> Vec<Pt> {
    let n = points.len();
    let (ctrl, spans) = if closed {
        let mut c = Vec::with_capacity(n + 3);
        c.push(points[n - 1]);
        c.extend_from_slice(points);
        c.push(points[0]);
        c.push(points[1]);
        (c, n)
    } else {
        let head = (2.0 * points[0].0 - points[1].0, 2.0 * points[0].1 - points[1].1);
        let tail = (2.0 * points[n - 1].0 - points[n - 2].0, 2.0 * points[n - 1].1 - points[n - 2].1);
        let mut c = Vec::with_capacity(n + 2);
        c.push(head);
        c.extend_from_slice(points);
        c.push(tail);
        (c, n - 1)
    };
    // total is a sum of Python ints: exact
    let total: i64 = (0..spans)
        .map(|i| std::cmp::max(1, (dist(ctrl[i + 1], ctrl[i + 2]) / resolution).ceil() as i64))
        .sum();
    // MAX_POINTS / total: int / int true division, exact operands -> one rounding
    let scale = if total > MAX_POINTS { min(1.0, MAX_POINTS as f64 / total as f64) } else { 1.0 };

    let mut out = Vec::with_capacity(total as usize + 1);
    for i in 0..spans {
        let (p0, p1, p2, p3) = (ctrl[i], ctrl[i + 1], ctrl[i + 2], ctrl[i + 3]);
        // int(math.ceil(d / res) * scale): the int ceil converts back to float exactly
        let segs = std::cmp::max(1, ((dist(p1, p2) / resolution).ceil() * scale).trunc() as i64);
        span(&mut out, p0, p1, p2, p3, alpha, segs);
    }
    out.push(if closed { points[0] } else { points[n - 1] });
    out[0] = points[0];
    out
}

pub struct Smoothen;

impl EffectModule for Smoothen {
    type P = SmoothenParams;
    const ID: &'static str = "smoothen";

    fn apply(paths: &[Path], p: &SmoothenParams, _ctx: &EffectContext) -> Vec<Path> {
        // per path, no randomness: paths in parallel, in input order
        paths
            .par_iter()
            .map(|path| {
                let closed = path.is_closed();
                let mut pts: &[Pt] = &path.points;
                if closed {
                    pts = &pts[..pts.len() - 1];
                }
                let mut pts = dedupe(pts);
                if closed && pts.len() > 1 && pts[pts.len() - 1] == pts[0] {
                    pts.pop();
                }
                if pts.len() < 3 {
                    return Path::new(path.points.clone(), path.filled);
                }
                if p.relax > 0.0 {
                    pts = relax(pts, p.relax, p.relax_passes, closed);
                }
                let mut curve = catmull_rom(&pts, p.resolution, p.alpha, closed);
                if closed {
                    let n = curve.len();
                    curve[n - 1] = curve[0];
                }
                Path::new(curve, path.filled)
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn interpolates_through_control_points() {
        let pts = vec![(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)];
        let c = catmull_rom(&pts, 1.0, 0.5, false);
        assert_eq!(c[0], pts[0]);
        assert_eq!(*c.last().unwrap(), pts[3]);
        assert_eq!(c.len(), 10 + 10 + 10 + 1);
    }

    #[test]
    fn dedupe_and_relax() {
        assert_eq!(dedupe(&[(1.0, 1.0), (1.0, 1.0), (2.0, 2.0)]), vec![(1.0, 1.0), (2.0, 2.0)]);
        let r = relax(vec![(0.0, 0.0), (1.0, 4.0), (2.0, 0.0)], 1.0, 1, false);
        assert_eq!(r, vec![(0.0, 0.0), (1.0, 2.0), (2.0, 0.0)]);
    }
}
