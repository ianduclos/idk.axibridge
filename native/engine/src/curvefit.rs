//! Bézier curve fitting: a sampled stroke -> editable pen anchors. A port of `axibridge/curvefit.py` (Schneider's
//! algorithm with up-front corner detection, an anchor cap and the pen's JSON shape), for the Fill tool's found faces
//! and the Pen's sketch mode.
//!
//! Not bit for bit: numpy sums with pairwise summation and this sums in order, so a coefficient can differ in its last
//! bits. Fits agree far inside Ian's 0.05 mm (the fitter's own tolerance is 0.05 mm at its finest); a split decision
//! taken exactly at the tolerance could in principle land differently.
//!
//! The output is a list of anchors shaped exactly like `PenAnchor.model_dump()` (handles relative to their anchor). A
//! closed fit is a loop: no duplicate closing anchor.

use serde_json::{Value, json};

use crate::geom::Pt;

/// detail 0 -> 2.0 mm (fewest anchors), detail 1 -> 0.05 mm (closest), log-interpolated.
pub const TOL_COARSE: f64 = 2.0;
pub const TOL_FINE: f64 = 0.05;
const CORNER_ANGLE: f64 = 60.0 * std::f64::consts::PI / 180.0;
const CORNER_WINDOW_MM: f64 = 2.0;
const TANGENT_WINDOW_MM: f64 = 1.0;
/// The pen source refuses a path with more anchors than this (`pen._MAX_ANCHORS`).
pub const MAX_ANCHORS: usize = 2000;
const CAP_TARGET: f64 = 0.8;
const SMOOTH_COS: f64 = -0.9995;
const DUP_EPS: f64 = 1e-6;
const NEWTON_PASSES: usize = 4;
const REPARAM_FACTOR: f64 = 3.0;
const MAX_HANDLE_MM: f64 = 400.0;

/// Fit tolerance (mm) for a detail value in [0, 1] (`detail_tolerance`).
pub fn detail_tolerance(detail: f64) -> f64 {
    // Python's min(1, max(0, d)): NaN gives 0.
    let d = if detail > 0.0 { detail.min(1.0) } else { 0.0 };
    (TOL_COARSE.ln() + (TOL_FINE.ln() - TOL_COARSE.ln()) * d).exp()
}

/// One fitted anchor, `PenAnchor`-shaped.
#[derive(Clone, Debug, PartialEq)]
pub struct Anchor {
    pub x: f64,
    pub y: f64,
    pub in_handle: Option<Pt>,
    pub out_handle: Option<Pt>,
    pub join: Option<&'static str>,
}

impl Anchor {
    pub fn to_json(&self) -> Value {
        let h = |v: Option<Pt>| v.map_or(Value::Null, |(x, y)| json!([x, y]));
        json!({"x": self.x, "y": self.y, "in_handle": h(self.in_handle), "out_handle": h(self.out_handle), "join": self.join})
    }
}

// -- vectors ---------------------------------------------------------------------------------------------------------

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}
fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}
fn scale(a: Pt, k: f64) -> Pt {
    (a.0 * k, a.1 * k)
}
fn neg(a: Pt) -> Pt {
    (-a.0, -a.1)
}
fn hypot(a: Pt) -> f64 {
    a.0.hypot(a.1)
}

fn unit(v: Pt) -> Option<Pt> {
    let n = hypot(v);
    if !n.is_finite() || n < 1e-12 { None } else { Some((v.0 / n, v.1 / n)) }
}

/// Turn angle (0..pi) between incoming and outgoing directions (`_turn`, one element).
fn turn(back: Pt, fwd: Pt) -> f64 {
    let cross = back.0 * fwd.1 - back.1 * fwd.0;
    let dot = back.0 * fwd.0 + back.1 * fwd.1;
    if hypot(back) > 1e-9 && hypot(fwd) > 1e-9 { cross.abs().atan2(dot) } else { 0.0 }
}

/// `np.interp(x, xp, fp)` for increasing `xp`.
fn interp(x: f64, xp: &[f64], fp: impl Fn(usize) -> f64) -> f64 {
    let n = xp.len();
    if n == 1 {
        return fp(0);
    }
    if x > xp[n - 1] {
        return fp(n - 1);
    }
    if !(x >= xp[0]) {
        return fp(0);
    }
    // j: xp[j] <= x < xp[j + 1]
    let j = xp.partition_point(|&v| v <= x).saturating_sub(1);
    if j >= n - 1 {
        return fp(n - 1);
    }
    if xp[j] == x {
        return fp(j);
    }
    let slope = (fp(j + 1) - fp(j)) / (xp[j + 1] - xp[j]);
    let r = slope * (x - xp[j]) + fp(j);
    if r.is_nan() {
        let r2 = slope * (x - xp[j + 1]) + fp(j + 1);
        if r2.is_nan() && fp(j) == fp(j + 1) {
            return fp(j);
        }
        return r2;
    }
    r
}

/// Python's float `%` (the result takes the divisor's sign), as `np.mod`.
fn pymod(a: f64, b: f64) -> f64 {
    let r = a % b;
    if r != 0.0 && (r < 0.0) != (b < 0.0) { r + b } else { r }
}

// -- the working polyline --------------------------------------------------------------------------------------------

/// Points plus cumulative arc length; a closed stroke repeats its first point at index n.
struct Line {
    closed: bool,
    n: usize,
    q: Vec<Pt>,
    s: Vec<f64>,
    length: f64,
}

impl Line {
    fn new(pts: &[Pt], closed: bool) -> Line {
        let mut q = pts.to_vec();
        if closed {
            q.push(pts[0]);
        }
        let mut s = Vec::with_capacity(q.len());
        s.push(0.0);
        let mut acc = 0.0;
        for w in q.windows(2) {
            acc += hypot(sub(w[1], w[0]));
            s.push(acc);
        }
        Line { closed, n: pts.len(), length: acc, q, s }
    }

    fn at(&self, s: f64) -> Pt {
        let s = if self.closed && self.length > 0.0 { pymod(s, self.length) } else { s.clamp(0.0, self.length) };
        (interp(s, &self.s, |i| self.q[i].0), interp(s, &self.s, |i| self.q[i].1))
    }
}

fn find_corners(line: &Line) -> Vec<usize> {
    let n = line.n;
    if n < 3 || line.length <= 0.0 {
        return Vec::new();
    }
    let w = CORNER_WINDOW_MM.min(line.length / 8.0);
    let s = &line.s[..n];
    let p = &line.q[..n];
    let turn_at = |win: f64| -> Vec<f64> {
        (0..n).map(|i| turn(sub(p[i], line.at(s[i] - win)), sub(line.at(s[i] + win), p[i]))).collect()
    };
    let mut angle = turn_at(w);
    let t2 = turn_at(w / 2.0);
    let t4 = turn_at(w / 4.0);
    let q = &line.q;
    let rank: Vec<f64> = (0..n)
        .map(|i| {
            let prev = if i == 0 {
                if line.closed { q[n - 1] } else { q[0] }
            } else {
                q[i - 1]
            };
            let nxt = if line.closed || i + 1 < n { q[i + 1] } else { q[n - 1] };
            angle[i] + t2[i] + t4[i] + turn(sub(p[i], prev), sub(nxt, p[i]))
        })
        .collect();
    if !line.closed {
        for i in 0..n {
            if s[i] < w || s[i] > line.length - w {
                angle[i] = 0.0;
            }
        }
    }
    let mut cand: Vec<usize> = (0..n).filter(|&i| angle[i] > CORNER_ANGLE).collect();
    cand.sort_by(|&a, &b| (-rank[a]).partial_cmp(&-rank[b]).unwrap_or(std::cmp::Ordering::Equal));
    let mut accepted = Vec::new();
    let mut taken: Vec<f64> = Vec::new();
    for i in cand {
        let si = s[i];
        let k = taken.partition_point(|&t| t < si);
        let mut near: Vec<f64> = Vec::new();
        if k > 0 {
            near.push(taken[k - 1]);
        }
        if k < taken.len() {
            near.push(taken[k]);
        }
        if line.closed && !taken.is_empty() {
            near.push(taken[0] + line.length);
            near.push(taken[taken.len() - 1] - line.length);
        }
        if near.iter().all(|t| (si - t).abs() >= w) {
            taken.insert(k, si);
            accepted.push(i);
        }
    }
    accepted
}

// -- Schneider -------------------------------------------------------------------------------------------------------

type Cubic = [Pt; 4];

fn basis(u: f64) -> [f64; 4] {
    let mu = 1.0 - u;
    [mu.powf(3.0), 3.0 * u * (mu * mu), 3.0 * (u * u) * mu, u.powf(3.0)]
}

fn bez(c: &Cubic, u: f64) -> Pt {
    let b = basis(u);
    (
        b[0] * c[0].0 + b[1] * c[1].0 + b[2] * c[2].0 + b[3] * c[3].0,
        b[0] * c[0].1 + b[1] * c[1].1 + b[2] * c[2].1 + b[3] * c[3].1,
    )
}

fn bez_d1(c: &Cubic, u: f64) -> Pt {
    let d = [scale(sub(c[1], c[0]), 3.0), scale(sub(c[2], c[1]), 3.0), scale(sub(c[3], c[2]), 3.0)];
    let mu = 1.0 - u;
    let b = [mu * mu, 2.0 * u * mu, u * u];
    (b[0] * d[0].0 + b[1] * d[1].0 + b[2] * d[2].0, b[0] * d[0].1 + b[1] * d[1].1 + b[2] * d[2].1)
}

fn bez_d2(c: &Cubic, u: f64) -> Pt {
    let d1 = [sub(c[1], c[0]), sub(c[2], c[1]), sub(c[3], c[2])];
    let d = [scale(sub(d1[1], d1[0]), 6.0), scale(sub(d1[2], d1[1]), 6.0)];
    let b = [1.0 - u, u];
    (b[0] * d[0].0 + b[1] * d[1].0, b[0] * d[0].1 + b[1] * d[1].1)
}

fn generate(pts: &[Pt], u: &[f64], t1: Pt, t2: Pt, arclen: f64) -> Cubic {
    let (p0, p3) = (pts[0], pts[pts.len() - 1]);
    let (mut c00, mut c01, mut c11, mut x0, mut x1) = (0.0, 0.0, 0.0, 0.0, 0.0);
    for (i, &p) in pts.iter().enumerate() {
        let b = basis(u[i]);
        let a1 = scale(t1, b[1]);
        let a2 = scale(t2, b[2]);
        c00 += a1.0 * a1.0 + a1.1 * a1.1;
        c01 += a1.0 * a2.0 + a1.1 * a2.1;
        c11 += a2.0 * a2.0 + a2.1 * a2.1;
        let tmp = sub(p, add(scale(p0, b[0] + b[1]), scale(p3, b[2] + b[3])));
        x0 += a1.0 * tmp.0 + a1.1 * tmp.1;
        x1 += a2.0 * tmp.0 + a2.1 * tmp.1;
    }
    let det = c00 * c11 - c01 * c01;
    let chord = hypot(sub(p3, p0));
    let eps = 1e-6 * chord.max(arclen);
    let (mut al, mut ar) = (f64::NAN, f64::NAN);
    if det.abs() > 1e-12 {
        al = (x0 * c11 - x1 * c01) / det;
        ar = (c00 * x1 - c01 * x0) / det;
    }
    if !(al.is_finite() && ar.is_finite()) || al < eps || ar < eps {
        let v = (if chord > 1e-3 * arclen { chord } else { arclen }) / 3.0;
        al = v;
        ar = v;
    }
    let cap = arclen.max(1e-9).min(MAX_HANDLE_MM);
    let (al, ar) = (al.min(cap), ar.min(cap));
    [p0, add(p0, scale(t1, al)), add(p3, scale(t2, ar)), p3]
}

fn max_error(pts: &[Pt], c: &Cubic, u: &[f64]) -> (f64, usize) {
    let last = pts.len() - 1;
    let mut best = (f64::NEG_INFINITY, 0);
    for (i, &p) in pts.iter().enumerate() {
        let d = if i == 0 || i == last { 0.0 } else { hypot(sub(bez(c, u[i]), p)) };
        // np.argmax: the first maximum
        if d > best.0 {
            best = (d, i);
        }
    }
    best
}

fn newton(pts: &[Pt], c: &Cubic, u: &[f64]) -> Vec<f64> {
    let last = u.len() - 1;
    u.iter()
        .enumerate()
        .map(|(i, &ui)| {
            if i == 0 {
                return 0.0;
            }
            if i == last {
                return 1.0;
            }
            let diff = sub(bez(c, ui), pts[i]);
            let d1 = bez_d1(c, ui);
            let d2 = bez_d2(c, ui);
            let num = diff.0 * d1.0 + diff.1 * d1.1;
            let den = (d1.0 * d1.0 + d1.1 * d1.1) + (diff.0 * d2.0 + diff.1 * d2.1);
            let step = if den.abs() > 1e-12 { num / den } else { 0.0 };
            (ui - step).clamp(0.0, 1.0)
        })
        .collect()
}

fn center_tangent(line: &Line, i: usize, lo: usize, hi: usize) -> Option<Pt> {
    let s = &line.s;
    let d = TANGENT_WINDOW_MM.min(s[i] - s[lo]).min(s[hi] - s[i]);
    if d > 1e-9 {
        if let Some(t) = unit(sub(line.at(s[i] - d), line.at(s[i] + d))) {
            return Some(t);
        }
    }
    unit(sub(line.q[lo.max(i.saturating_sub(1))], line.q[hi.min(i + 1)]))
}

fn loop_tangent(line: &Line, i: usize) -> Option<Pt> {
    if i == 0 || i == line.n {
        let d = TANGENT_WINDOW_MM.min(line.length / 4.0);
        return unit(sub(line.at(line.s[i] - d), line.at(line.s[i] + d)));
    }
    center_tangent(line, i, 0, line.n)
}

fn one_sided_tangent(line: &Line, i: usize, toward: usize) -> Option<Pt> {
    let s = &line.s;
    let step: f64 = if toward > i { 1.0 } else { -1.0 };
    let d = TANGENT_WINDOW_MM.min((s[toward] - s[i]).abs() / 3.0);
    let t = if d > 1e-9 { unit(sub(line.at(s[i] + step * d), line.q[i])) } else { None };
    t.or_else(|| {
        let j = if toward > i { i + 1 } else { i - 1 };
        unit(sub(line.q[j], line.q[i]))
    })
}

/// Fits q[i0..=i1]; `Err(end of the last fitted cubic)` as soon as more than `limit` are needed.
fn fit_range(line: &Line, i0: usize, i1: usize, t1: Pt, t2: Pt, tol: f64, limit: usize) -> Result<Vec<Cubic>, usize> {
    let mut out: Vec<Cubic> = Vec::new();
    let mut stack = vec![(i0, i1, t1, t2)];
    let (q, s) = (&line.q, &line.s);
    while let Some((a, b, ta, tb)) = stack.pop() {
        let pts = &q[a..=b];
        let arclen = s[b] - s[a];
        if pts.len() == 2 {
            out.push(generate(pts, &[0.0, 1.0], ta, tb, arclen));
            if out.len() > limit {
                return Err(b);
            }
            continue;
        }
        let mut u: Vec<f64> = if arclen > 0.0 {
            s[a..=b].iter().map(|&v| (v - s[a]) / arclen).collect()
        } else {
            let k = pts.len();
            let step = 1.0 / (k - 1) as f64;
            (0..k).map(|i| if i == k - 1 { 1.0 } else { i as f64 * step }).collect()
        };
        let mut ctrl = generate(pts, &u, ta, tb, arclen);
        let (mut err, mut split) = max_error(pts, &ctrl, &u);
        if err > tol && err <= tol * REPARAM_FACTOR {
            for _ in 0..NEWTON_PASSES {
                u = newton(pts, &ctrl, &u);
                let cand = generate(pts, &u, ta, tb, arclen);
                let (cerr, csplit) = max_error(pts, &cand, &u);
                if cerr < err {
                    ctrl = cand;
                    err = cerr;
                    split = csplit;
                }
                if err <= tol {
                    break;
                }
            }
        }
        if err <= tol {
            out.push(ctrl);
            if out.len() > limit {
                return Err(b);
            }
            continue;
        }
        let k = a + split.max(1).min(pts.len() - 2);
        let tc = center_tangent(line, k, a, b).or_else(|| unit(sub(q[a], q[b]))).unwrap_or((-1.0, 0.0));
        stack.push((k, b, neg(tc), tb));
        stack.push((a, k, ta, tc));
    }
    Ok(out)
}

fn finite(v: Pt) -> Result<Pt, String> {
    if v.0.is_finite() && v.1.is_finite() {
        Ok(v)
    } else {
        Err(format!("curve fit produced a non-finite value: ({}, {})", v.0, v.1))
    }
}

fn anchor(p: Pt, in_h: Option<Pt>, out_h: Option<Pt>, join: Option<&'static str>) -> Result<Anchor, String> {
    let (x, y) = finite(p)?;
    let in_h = in_h.map(finite).transpose()?;
    let out_h = out_h.map(finite).transpose()?;
    let mut join = join;
    if let (Some("smooth"), Some(i), Some(o)) = (join, in_h, out_h) {
        let (li, lo) = (hypot(i), hypot(o));
        if li > 0.0 && lo > 0.0 && (i.0 * o.0 + i.1 * o.1) / (li * lo) > SMOOTH_COS {
            join = Some("corner");
        }
    }
    Ok(Anchor { x, y, in_handle: in_h, out_handle: out_h, join })
}

fn clean(points: &[Pt], closed: bool) -> Result<Vec<Pt>, String> {
    if points.is_empty() {
        return Err("points must be a non-empty list of [x, y] pairs".into());
    }
    if points.iter().any(|p| !p.0.is_finite() || !p.1.is_finite()) {
        return Err("points must be finite".into());
    }
    let mut out = vec![points[0]];
    for &p in &points[1..] {
        let k = out[out.len() - 1];
        if (p.0 - k.0).hypot(p.1 - k.1) > DUP_EPS {
            out.push(p);
        }
    }
    let first = out[0];
    if closed && out.len() > 1 && hypot(sub(out[out.len() - 1], first)) <= DUP_EPS {
        out.truncate(out.len() - 1);
    }
    Ok(out)
}

type Span = (usize, usize, bool, Pt, Pt);

fn fit_all(line: &Line, spans: &[Span], budget: usize, tol: f64) -> Result<(Vec<Cubic>, Vec<&'static str>), f64> {
    let mut cubics = Vec::new();
    let mut joins = Vec::new();
    for &(a, b, ca, t_out, t_in) in spans {
        match fit_range(line, a, b, t_out, t_in, tol, budget - cubics.len()) {
            Err(reached) => {
                let covered = line.s[reached].max(1e-9);
                return Err((budget + 1) as f64 * (line.length / covered).max(1.0));
            }
            Ok(segs) => {
                for (j, c) in segs.into_iter().enumerate() {
                    cubics.push(c);
                    joins.push(if j == 0 && ca { "corner" } else { "smooth" });
                }
            }
        }
    }
    Ok((cubics, joins))
}

/// `fit_bezier(points, closed, detail)`: pen anchors for a sampled stroke, never more than [`MAX_ANCHORS`].
pub fn fit_bezier(points: &[Pt], closed: bool, detail: f64) -> Result<Vec<Anchor>, String> {
    let mut tol = detail_tolerance(detail);
    let mut pts = clean(points, closed)?;
    if pts.len() == 1 {
        let p = pts[0];
        return Ok(vec![anchor(p, None, None, None)?, anchor(p, None, None, None)?]);
    }
    let mut line = Line::new(&pts, closed);
    let n = line.n;
    let mut corners: Vec<usize> = find_corners(&line);
    corners.truncate(MAX_ANCHORS - if closed { 0 } else { 2 });
    corners.sort_unstable();
    if closed && !corners.is_empty() && corners[0] != 0 {
        let c0 = corners[0];
        pts.rotate_left(c0);
        corners = corners.iter().map(|&c| (c + n - c0) % n).collect();
        line = Line::new(&pts, closed);
    }
    let mut breaks: Vec<(usize, bool)>;
    if closed {
        breaks = corners.iter().map(|&c| (c, true)).collect();
        if breaks.first().is_none_or(|b| b.0 != 0) {
            breaks.insert(0, (0, false));
        }
        if breaks.len() < 2 {
            let mid = line.s.partition_point(|&v| v < line.length / 2.0);
            breaks.push((mid.clamp(1, n - 1), false));
        }
        breaks.push((n, breaks[0].1));
    } else {
        breaks = vec![(0, false)];
        breaks.extend(corners.iter().map(|&c| (c, true)));
        breaks.push((n - 1, false));
    }
    let mut spans: Vec<Span> = Vec::new();
    for w in breaks.windows(2) {
        let ((a, ca), (b, cb)) = (w[0], w[1]);
        let mut t_out = if closed && !ca { loop_tangent(&line, a).map(neg) } else { None };
        let mut t_in = if closed && !cb { loop_tangent(&line, b) } else { None };
        t_out = t_out.or_else(|| one_sided_tangent(&line, a, b));
        t_in = t_in.or_else(|| one_sided_tangent(&line, b, a));
        let (t_out, t_in) = match (t_out, t_in) {
            (Some(o), Some(i)) => (o, i),
            _ => ((1.0, 0.0), (-1.0, 0.0)),
        };
        spans.push((a, b, ca, t_out, t_in));
    }
    let budget = MAX_ANCHORS - if closed { 0 } else { 1 };
    let mut fit = fit_all(&line, &spans, budget, tol);
    for _ in 0..2 {
        let Err(f) = fit else { break };
        if spans.len() >= budget {
            break;
        }
        tol *= (f / (CAP_TARGET * budget as f64)).powi(2).max(1.5);
        fit = fit_all(&line, &spans, budget, tol);
    }
    if fit.is_err() {
        fit = fit_all(&line, &spans, budget, f64::INFINITY);
    }
    let (cubics, joins) = fit.map_err(|_| "curve fit cannot meet the anchor cap".to_string())?;
    let mut anchors = Vec::with_capacity(cubics.len() + 1);
    if !closed {
        anchors.push(anchor(cubics[0][0], None, Some(sub(cubics[0][1], cubics[0][0])), None)?);
        for k in 1..cubics.len() {
            let (prev, cur) = (&cubics[k - 1], &cubics[k]);
            anchors.push(anchor(cur[0], Some(sub(prev[2], cur[0])), Some(sub(cur[1], cur[0])), Some(joins[k]))?);
        }
        let last = &cubics[cubics.len() - 1];
        anchors.push(anchor(last[3], Some(sub(last[2], last[3])), None, None)?);
    } else {
        for k in 0..cubics.len() {
            let cur = &cubics[k];
            let prev = &cubics[(k + cubics.len() - 1) % cubics.len()];
            anchors.push(anchor(cur[0], Some(sub(prev[2], cur[0])), Some(sub(cur[1], cur[0])), Some(joins[k]))?);
        }
    }
    Ok(anchors)
}

/// The fit as `PenAnchor` JSON objects.
pub fn anchors_json(anchors: &[Anchor]) -> Vec<Value> {
    anchors.iter().map(Anchor::to_json).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn trace(anchors: &[Anchor], closed: bool) -> Vec<Pt> {
        let mut pts = Vec::new();
        let n = anchors.len();
        let segs = if closed { n } else { n - 1 };
        for k in 0..segs {
            let (a, b) = (&anchors[k], &anchors[(k + 1) % n]);
            let p0 = (a.x, a.y);
            let p1 = add(p0, a.out_handle.unwrap_or((0.0, 0.0)));
            let p3 = (b.x, b.y);
            let p2 = add(p3, b.in_handle.unwrap_or((0.0, 0.0)));
            for i in 0..20 {
                pts.push(bez(&[p0, p1, p2, p3], i as f64 / 20.0));
            }
        }
        pts
    }

    #[test]
    fn a_square_stays_square_with_four_corners() {
        let mut pts = Vec::new();
        for i in 0..40 {
            pts.push((i as f64 * 0.5, 0.0));
        }
        for i in 0..40 {
            pts.push((20.0, i as f64 * 0.5));
        }
        for i in 0..40 {
            pts.push((20.0 - i as f64 * 0.5, 20.0));
        }
        for i in 0..40 {
            pts.push((0.0, 20.0 - i as f64 * 0.5));
        }
        let a = fit_bezier(&pts, true, 1.0).unwrap();
        assert_eq!(a.len(), 4, "{a:?}");
        assert!(a.iter().all(|k| k.join == Some("corner")));
        let corners: Vec<Pt> = a.iter().map(|k| (k.x, k.y)).collect();
        assert!(corners.contains(&(0.0, 0.0)) && corners.contains(&(20.0, 20.0)));
    }

    #[test]
    fn a_circle_fits_within_tolerance_and_smooth() {
        let pts: Vec<Pt> = (0..400)
            .map(|i| {
                let t = i as f64 / 400.0 * std::f64::consts::TAU;
                (50.0 + 30.0 * t.cos(), 50.0 + 30.0 * t.sin())
            })
            .collect();
        for detail in [0.0, 0.5, 1.0] {
            let a = fit_bezier(&pts, true, detail).unwrap();
            assert!(a.len() >= 2 && a.iter().all(|k| k.join == Some("smooth")), "{detail}: {a:?}");
            let tol = detail_tolerance(detail) + 1e-6;
            for p in trace(&a, true) {
                let r = ((p.0 - 50.0).hypot(p.1 - 50.0) - 30.0).abs();
                assert!(r <= tol * 1.5, "detail {detail}: off by {r}");
            }
        }
    }

    #[test]
    fn an_open_stroke_has_bare_ends_and_a_dot_two_anchors() {
        let pts: Vec<Pt> = (0..100).map(|i| (i as f64, (i as f64 / 10.0).sin() * 5.0)).collect();
        let a = fit_bezier(&pts, false, 0.7).unwrap();
        assert!(a[0].in_handle.is_none() && a[0].join.is_none());
        assert!(a[a.len() - 1].out_handle.is_none());
        assert_eq!((a[0].x, a[0].y), pts[0]);
        assert_eq!(fit_bezier(&[(1.0, 2.0), (1.0, 2.0)], false, 1.0).unwrap().len(), 2);
        assert!(fit_bezier(&[(f64::NAN, 0.0)], false, 1.0).is_err());
    }

    #[test]
    fn detail_tolerance_ends() {
        assert!((detail_tolerance(0.0) - 2.0).abs() < 1e-12);
        assert!((detail_tolerance(1.0) - 0.05).abs() < 1e-12);
        assert_eq!(detail_tolerance(f64::NAN), detail_tolerance(0.0));
    }
}
