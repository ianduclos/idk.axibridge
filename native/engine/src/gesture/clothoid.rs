//! The clothoid fitting the hands redraw charts through (`kit/_research/clothoid.py`, research
//! commit c712045: `fit_stroke` for OPEN strokes with its default thresholds, `_tiny_fit`,
//! `reconstruct`, `_position_error`; and `curvature.py`'s `kappa_s`, `resample`, `smooth`,
//! `curvature`, `integrate_kappa`).
//!
//! Numerics as numpy and scipy compute them: scipy's `erfc` is Cephes' with fused polynomial
//! steps; `A.T @ A` is `dsyrk`, `A.T @ y` a row-major `dgemv`, `np.linalg.solve` `dgesv`
//! (`accel`); `np.einsum("ij,ij->j")` a fused fold down the rows (2+ columns) or numpy's NEON
//! output-stride-0 kernel (one column); Python's and numpy's scalar `x ** 2` libm `pow`, an
//! array's `** 2` `x * x`. The `lstsq` fallback of a singular solve is not ported (an error).

use std::collections::{BTreeSet, HashMap};
use std::f64::consts::{E, PI, TAU};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kitmeasure::mean0;
use super::kitnext::matmul_n22;
use super::npmath;
use super::regime::Knn;
use super::scipy::{gaussian_filter1d, Mode};

const MAX_CANDIDATES: f64 = 600.0;
const MAX_SAMPLES: usize = 4000;
const MAX_GRID: f64 = 80.0;
const CORNER_HALF: f64 = 2.0;
const CORNER_SUPPRESS: f64 = 3.0;
const CORNER_CONC: f64 = 0.7;
const ZONE_CORNER: f64 = 2.5;
const ZONE_END: f64 = 3.5;
const MIN_SEG: f64 = 1.5;
const FLOOR_REL_1: f64 = 0.02;
const FLOOR_ABS: f64 = 1e-4;
const FLOOR_Y: f64 = 0.02;
const PEN_C: f64 = 1.5;
const TURN_Z: f64 = 3.0;
const MAX_ITERS: usize = 60;
const VERIFY_K: f64 = 4.0;
const FLOOR_Y_VERIFY: f64 = 0.05;
const TURN_MIN_LEN: f64 = 10.0;
const CORNER_AVG: f64 = 10.0;
const KAPPA_PRIOR: f64 = 1.0;

fn turn_floor() -> f64 {
    2.0 * (PI / 180.0)
}

fn corner_angle_default() -> f64 {
    35.0 * (PI / 180.0)
}

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Segment {
    pub kind: &'static str,
    pub s0: f64,
    pub s1: f64,
    pub k0: f64,
    pub k1: f64,
}

impl Segment {
    fn slope(&self) -> f64 {
        let l = self.s1 - self.s0;
        if l > 0.0 { (self.k1 - self.k0) / l } else { 0.0 }
    }
}

#[derive(Clone, Debug)]
pub struct Fit {
    pub segments: Vec<Segment>,
    pub corners: Vec<f64>,
    pub corner_angles: Vec<f64>,
    pub sigma: f64,
    pub length: f64,
    pub step: f64,
    pub rms_position_error: f64,
}

// ---------------------------------------------------------------------------
// numpy / scipy pieces
// ---------------------------------------------------------------------------

const EP: [f64; 9] = [2.46196981473530512524E-10, 5.64189564831068821977E-1, 7.46321056442269912687E0, 4.86371970985681366614E1,
                      1.96520832956077098242E2, 5.26445194995477358631E2, 9.34528527171957607540E2, 1.02755188689515710272E3,
                      5.57535335369399327526E2];
const EQ: [f64; 8] = [1.32281951154744992508E1, 8.67072140885989742329E1, 3.54937778887819891062E2, 9.75708501743205489753E2,
                      1.82390916687909736289E3, 2.24633760818710981792E3, 1.65666309194161350182E3, 5.57535340817727675546E2];
const ER: [f64; 6] = [5.64189583547755073984E-1, 1.27536670759978104416E0, 5.01905042251180477414E0, 6.16021097993053585195E0,
                      7.40974269950448939160E0, 2.97886665372100240670E0];
const ES: [f64; 6] = [2.26052863220117276590E0, 9.39603524938001434673E0, 1.20489539808096656605E1, 1.70814450747565897222E1,
                      9.60896809063285878198E0, 3.36907645100081516050E0];
const ET: [f64; 5] = [9.60497373987051638749E0, 9.00260197203842689217E1, 2.23200534594684319226E3, 7.00332514112805075473E3,
                      5.55923013010394962768E4];
const EU: [f64; 5] = [3.35617141647503099647E1, 5.21357949780152679795E2, 4.59432382970980127987E3, 2.26290000613890934246E4,
                      4.92673942608635921086E4];

fn polevl(x: f64, c: &[f64]) -> f64 {
    c[1..].iter().fold(c[0], |a, &k| a.mul_add(x, k))
}

fn p1evl(x: f64, c: &[f64]) -> f64 {
    c[1..].iter().fold(x + c[0], |a, &k| a.mul_add(x, k))
}

fn erf(x: f64) -> f64 {
    if x.abs() > 1.0 {
        return 1.0 - erfc(x);
    }
    let z = x * x;
    x * polevl(z, &ET) / p1evl(z, &EU)
}

/// `scipy.special.erfc`: Cephes', its polynomial steps FMA-contracted (60,801 of 60,801 match).
pub fn erfc(a: f64) -> f64 {
    let x = a.abs();
    if x < 1.0 {
        return 1.0 - erf(a);
    }
    let z = -a * a;
    if z < -7.09782712893383996843E2 {
        return if a < 0.0 { 2.0 } else { 0.0 };
    }
    let z = z.exp();
    let (p, q) = if x < 8.0 { (polevl(x, &EP), p1evl(x, &EQ)) } else { (polevl(x, &ER), p1evl(x, &ES)) };
    let mut y = (z * p) / q;
    if a < 0.0 {
        y = 2.0 - y;
    }
    if y != 0.0 {
        return y;
    }
    if a < 0.0 { 2.0 } else { 0.0 }
}

/// `np.einsum("ij,ij->j", H, H)` of a C-contiguous (n, m) matrix.
pub fn einsum_colsq(h: &[f64], n: usize, m: usize) -> Vec<f64> {
    if m == 1 {
        return vec![0.0 + einsum_dot1(h)];
    }
    let mut out = vec![0.0; m];
    for i in 0..n {
        for j in 0..m {
            let v = h[i * m + j];
            out[j] = v.mul_add(v, out[j]);
        }
    }
    out
}

/// numpy's `sum_of_products_contig_contig_outstride0_two` on NEON (2 lanes, blocks of 8 accumulated
/// last-pair first, then pairs with zero fill, then lane 0 + lane 1); 2,000 of 2,000 match.
fn einsum_dot1(v: &[f64]) -> f64 {
    let n = v.len();
    let mut l = [0.0f64; 2];
    let mut i = 0;
    while n - i >= 8 {
        for (lane, acc) in l.iter_mut().enumerate() {
            for blk in [3, 2, 1, 0] {
                let x = v[i + 2 * blk + lane];
                *acc = x.mul_add(x, *acc);
            }
        }
        i += 8;
    }
    while i < n {
        for (lane, acc) in l.iter_mut().enumerate() {
            let x = if i + lane < n { v[i + lane] } else { 0.0 };
            *acc = x.mul_add(x, *acc);
        }
        i += 2;
    }
    l[0] + l[1]
}

/// `np.gradient(f, spacing)` (edge order 1).
fn gradient_dx(f: &[f64], dx: f64) -> Vec<f64> {
    let n = f.len();
    let mut out = vec![0.0; n];
    if n < 2 {
        return out;
    }
    for i in 1..n - 1 {
        out[i] = (f[i + 1] - f[i - 1]) / (2.0 * dx);
    }
    out[0] = (f[1] - f[0]) / dx;
    out[n - 1] = (f[n - 1] - f[n - 2]) / dx;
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

fn argmin_first(v: &[f64]) -> usize {
    let mut j = 0;
    for i in 1..v.len() {
        if v[i] < v[j] {
            j = i;
        }
    }
    j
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

fn sign(x: f64) -> f64 {
    if x > 0.0 { 1.0 } else if x < 0.0 { -1.0 } else { x }
}

fn wrap(a: f64) -> f64 {
    npmath::pymod(a + PI, TAU) - PI
}

/// `np.mean` of a 1-D array (pairwise sum / n).
fn mean(v: &[f64]) -> f64 {
    npmath::sum(v) / v.len() as f64
}

/// Python `round(x)` of a float, as an int.
fn rnd(x: f64) -> i64 {
    pyfloat::round(x)
}

fn floordiv(a: i64, b: i64) -> i64 {
    a.div_euclid(b)
}

// ---------------------------------------------------------------------------
// curvature.py
// ---------------------------------------------------------------------------

/// `curvature.arclength(points)`.
pub fn arclength(p: &[Pt]) -> Vec<f64> {
    super::kitnib::arclength(p)
}

/// `curvature.resample(points, step)` (open).
pub fn resample(p: &[Pt], step: f64) -> Vec<Pt> {
    let s = arclength(p);
    let total = *s.last().unwrap_or(&0.0);
    if total <= 0.0 || p.len() < 2 {
        return p[..p.len().min(1)].to_vec();
    }
    let n = rnd(total / step).max(2) as usize;
    let t = npmath::linspace(0.0, total, n + 1);
    zip(npmath::interp(&t, &s, &xs(p)), npmath::interp(&t, &s, &ys(p)))
}

/// `curvature.smooth(points, sigma, step)` (open).
pub fn smooth(p: &[Pt], sigma: f64, step: f64) -> Vec<Pt> {
    if sigma <= 0.0 {
        return p.to_vec();
    }
    let sd = sigma / step;
    zip(gaussian_filter1d(&xs(p), sd, Mode::Nearest), gaussian_filter1d(&ys(p), sd, Mode::Nearest))
}

/// `curvature.curvature(points, step)` (open).
fn curvature(p: &[Pt], step: f64) -> Vec<f64> {
    if p.len() < 3 {
        return vec![0.0; p.len()];
    }
    let (d1x, d1y) = (gradient_dx(&xs(p), step), gradient_dx(&ys(p), step));
    let (d2x, d2y) = (gradient_dx(&d1x, step), gradient_dx(&d1y, step));
    (0..p.len()).map(|i| {
        let num = d1x[i] * d2y[i] - d1y[i] * d2x[i];
        let e = d1x[i] * d1x[i] + d1y[i] * d1y[i];
        let den = pyfloat::pow(if e >= 1e-12 || e.is_nan() { e } else { 1e-12 }, 1.5);
        num / den
    }).collect()
}

/// `kappa_s(points, sigma, step)` (open): (kappa, smoothed points).
fn kappa_s(p: &[Pt], sigma: f64, step: f64) -> (Vec<f64>, Vec<Pt>) {
    let r = resample(p, step);
    let sm = smooth(&r, sigma, step);
    (curvature(&sm, step), sm)
}

/// `curvature.integrate_kappa(breaks, kappas, step, start, heading)`.
pub fn integrate_kappa(breaks: &[f64], kappas: &[f64], step: f64, start: Pt, heading: f64) -> Vec<Pt> {
    let total = breaks[breaks.len() - 1];
    let n = ((total / step).ceil() as i64).max(1) as usize;
    let s = npmath::linspace(0.0, total, n + 1);
    let k = npmath::interp(&s, breaks, kappas);
    let ds: Vec<f64> = s.windows(2).map(|w| w[1] - w[0]).collect();
    let inc: Vec<f64> = (0..n).map(|i| 0.5 * (k[i + 1] + k[i]) * ds[i]).collect();
    let cs = npmath::cumsum(&inc);
    let mut theta = vec![heading + 0.0];
    theta.extend(cs.iter().map(|c| heading + c));
    let mut out = vec![start];
    let (mut cx, mut cy) = (0.0, 0.0);
    for i in 0..n {
        let mid = 0.5 * (theta[i + 1] + theta[i]);
        let (sx, sy) = (pyfloat::cos(mid) * ds[i], pyfloat::sin(mid) * ds[i]);
        cx = if i == 0 { sx } else { cx + sx };
        cy = if i == 0 { sy } else { cy + sy };
        out.push((start.0 + cx, start.1 + cy));
    }
    out
}

// ---------------------------------------------------------------------------
// clothoid.py helpers
// ---------------------------------------------------------------------------

/// `_theta(sm, closed=False)`.
fn theta_of(sm: &[Pt]) -> Vec<f64> {
    let (gx, gy) = (npmath::gradient(&xs(sm)), npmath::gradient(&ys(sm)));
    npmath::unwrap(&gx.iter().zip(&gy).map(|(&x, &y)| y.atan2(x)).collect::<Vec<_>>())
}

/// `_detect_corners(theta, kappa, False, h, suppress, corner_angle, 0, edge)`.
fn detect_corners(theta: &[f64], kappa: &[f64], h: usize, suppress: usize, ca: f64, edge: usize) -> Vec<usize> {
    let n = theta.len();
    if n <= 2 * h + 1 {
        return Vec::new();
    }
    let t = |w: usize| -> Vec<f64> { (0..n).map(|i| theta[(i + w).min(n - 1)] - theta[i.saturating_sub(w)]).collect() };
    let (t1, t2) = (t(h), t(2 * h));
    let mut mag: Vec<f64> = t1.iter().map(|x| x.abs()).collect();
    let conc: Vec<bool> = (0..n).map(|i| mag[i] >= CORNER_CONC * t2[i].abs() || sign(t1[i]) != sign(t2[i])).collect();
    let e = edge.max(h);
    for v in mag.iter_mut().take(e.min(n)) {
        *v = 0.0;
    }
    for v in mag.iter_mut().skip(n.saturating_sub(e)) {
        *v = 0.0;
    }
    let mut order: Vec<usize> = (0..n).collect();
    order.sort_by(|&a, &b| (-mag[a]).partial_cmp(&-mag[b]).unwrap());
    let mut taken = BTreeSet::new();
    let mut blocked = vec![false; n];
    for k in order {
        if mag[k] < ca {
            break;
        }
        if blocked[k] {
            continue;
        }
        let (mut lo, mut hi) = (k, k);
        while hi - lo < n && mag[lo.saturating_sub(1)] >= ca && lo > 0 {
            lo -= 1;
        }
        while hi - lo < n && mag[(hi + 1).min(n - 1)] >= ca && hi < n - 1 {
            hi += 1;
        }
        let (blo, bhi) = (lo as i64 - suppress as i64, (hi + suppress) as i64);
        for b in blo.max(0)..=bhi.min(n as i64 - 1) {
            blocked[b as usize] = true;
        }
        if !conc[k] {
            continue;
        }
        let idx: Vec<usize> = (k as i64 - h as i64..=(k + h) as i64).filter(|&i| i >= 0 && i < n as i64).map(|i| i as usize).collect();
        let ak: Vec<f64> = idx.iter().map(|&i| kappa[i].abs()).collect();
        taken.insert(idx[argmax_first(&ak)]);
    }
    taken.into_iter().collect()
}

fn mad_std(v: &[f64]) -> f64 {
    if v.is_empty() {
        return 0.0;
    }
    let md = npmath::median(v);
    let dev: Vec<f64> = v.iter().map(|x| (x - md).abs()).collect();
    1.4826 * npmath::median(&dev)
}

fn comb(n: i64, k: i64) -> i64 {
    (0..k).fold(1i64, |acc, i| acc * (n - i) / (i + 1))
}

/// `_diff_noise(x, mask, lag, order)`.
fn diff_noise(x: &[f64], mask: &[bool], lag: usize, order: usize) -> f64 {
    let n = x.len();
    if n <= order * lag + 1 {
        return 0.0;
    }
    let coef: Vec<i64> = (0..=order).map(|k| if (order - k) % 2 == 0 { 1 } else { -1 } * comb(order as i64, k as i64)).collect();
    let m = n - order * lag;
    let mut d = vec![0.0; m];
    let mut ok = vec![true; m];
    for (k, &c) in coef.iter().enumerate() {
        for i in 0..m {
            d[i] += c as f64 * x[k * lag + i];
            ok[i] &= mask[k * lag + i];
        }
    }
    let nok = ok.iter().filter(|&&b| b).count();
    let v: Vec<f64> = if nok >= 8 { (0..m).filter(|&i| ok[i]).map(|i| d[i]).collect() } else { d };
    mad_std(&v) / (coef.iter().map(|c| c * c).sum::<i64>() as f64).sqrt()
}

/// `_dp_breaks(x, y, lam, stride, min_samples)`.
fn dp_breaks(x: &[f64], y: &[f64], lam: f64, stride: usize, min_samples: usize) -> Vec<usize> {
    let m = y.len();
    if m < 2 * min_samples.max(2) {
        return Vec::new();
    }
    let den = pyfloat::max(x[m - 1] - x[0], 1e-12);
    let xc: Vec<f64> = x.iter().map(|v| (v - x[0]) / den).collect();
    let pre = |v: Vec<f64>| -> Vec<f64> {
        let mut o = vec![0.0];
        o.extend(npmath::cumsum(&v));
        o
    };
    let p0: Vec<f64> = (0..=m).map(|i| i as f64).collect();
    let p1 = pre(xc.clone());
    let p2 = pre(xc.iter().map(|v| v * v).collect());
    let py = pre(y.to_vec());
    let pxy = pre(xc.iter().zip(y).map(|(a, b)| a * b).collect());
    let pyy = pre(y.iter().map(|v| v * v).collect());
    let mut cand: Vec<usize> = (0..m).step_by(stride).collect();
    cand.push(m);
    cand.dedup();
    let c = cand.len();
    let mut f = vec![f64::INFINITY; c];
    f[0] = 0.0;
    let mut back = vec![0usize; c];
    for j in 1..c {
        let cj = cand[j];
        let ok: Vec<usize> = (0..j).filter(|&i| cj - cand[i] >= min_samples).collect();
        if ok.is_empty() {
            continue;
        }
        let tot: Vec<f64> = ok.iter().map(|&i| {
            let ci = cand[i];
            let s0 = p0[cj] - p0[ci];
            let s1 = p1[cj] - p1[ci];
            let s2 = p2[cj] - p2[ci];
            let sy = py[cj] - py[ci];
            let sxy = pxy[cj] - pxy[ci];
            let syy = pyy[cj] - pyy[ci];
            let det = s0 * s2 - s1 * s1;
            let expl = if det.abs() > 1e-18 {
                (sy * sy * s2 - 2.0 * sy * s1 * sxy + s0 * sxy * sxy) / det
            } else {
                sy * sy / if s0 >= 1e-12 || s0.is_nan() { s0 } else { 1e-12 }
            };
            let r = syy - expl;
            f[i] + (if r >= 0.0 || r.is_nan() { r } else { 0.0 }) + lam
        }).collect();
        let k = argmin_first(&tot);
        f[j] = tot[k];
        back[j] = ok[k];
    }
    let mut fences = Vec::new();
    let mut j = c - 1;
    while j > 0 {
        let i = back[j];
        if i > 0 {
            fences.push(cand[i]);
        }
        j = i;
    }
    fences.sort();
    fences
}

/// `_cumtrapz(v, step)`.
fn cumtrapz(v: &[f64], step: f64) -> Vec<f64> {
    let mut out = vec![0.0; v.len()];
    let inc: Vec<f64> = v.windows(2).map(|w| 0.5 * (w[1] + w[0]) * step).collect();
    for (i, c) in npmath::cumsum(&inc).into_iter().enumerate() {
        out[i + 1] = c;
    }
    out
}

/// `_zone_weights(n, corners, False, sd)`.
fn zone_weights(n: usize, corners: &[usize], sd: f64) -> Vec<f64> {
    let mut w = vec![1.0; n];
    for &c in corners {
        for (i, wi) in w.iter_mut().enumerate() {
            if ((i as f64 - c as f64).abs()) < ZONE_CORNER * sd {
                *wi = 0.0;
            }
        }
    }
    for (i, wi) in w.iter_mut().enumerate() {
        if (i as f64) < ZONE_END * sd || (i as f64) > (n - 1) as f64 - ZONE_END * sd {
            *wi = 0.0;
        }
    }
    w
}

/// `_true_arclength_grid(...)` (open): (kappa, theta, sm, corners, step, speed ratio).
#[allow(clippy::type_complexity)]
fn true_arclength_grid(kappa: &[f64], theta: &[f64], sm: &[Pt], corners: &[usize], step: f64, sd: f64)
                       -> (Vec<f64>, Vec<f64>, Vec<Pt>, Vec<usize>, f64, f64) {
    let n = kappa.len();
    let (dx, dy) = (gradient_dx(&xs(sm), step), gradient_dx(&ys(sm), step));
    let v: Vec<f64> = dx.iter().zip(&dy).map(|(a, b)| (a * a + b * b).sqrt()).collect();
    let w = zone_weights(n, corners, sd);
    let inside: Vec<f64> = (0..n).filter(|&i| w[i] > 0.0).map(|i| v[i]).collect();
    let vmed = pyfloat::max(if inside.len() >= 4 { npmath::median(&inside) } else { npmath::median(&v) }, 1e-6);
    let v: Vec<f64> = (0..n).map(|i| if w[i] > 0.0 { v[i] } else { vmed }).collect();
    let s = cumtrapz(&v, step);
    let l = s[n - 1];
    let n2 = (rnd(l / step).max(1) as usize + 1).min(MAX_SAMPLES);
    let step2 = l / (n2 - 1) as f64;
    let g = npmath::linspace(0.0, l, n2);
    let k2 = npmath::interp(&g, &s, kappa);
    let t2 = npmath::interp(&g, &s, theta);
    let s2 = zip(npmath::interp(&g, &s, &xs(sm)), npmath::interp(&g, &s, &ys(sm)));
    let c2: BTreeSet<usize> = corners.iter().map(|&c| (rnd(s[c] / step2).min(n2 as i64 - 1)) as usize).collect();
    (k2, t2, s2, c2.into_iter().collect(), step2, vmed)
}

// ---------------------------------------------------------------------------
// the stage-2 model
// ---------------------------------------------------------------------------

type Piece = (usize, usize);
type Knots = Vec<Vec<i64>>;

struct Model {
    n: usize,
    step: f64,
    pieces: Vec<Piece>,
    prior: f64,
    d: i64,
    t: [Vec<f64>; 4],
    sw: Vec<f64>,
    yw: Vec<f64>,
    nf: usize,
    fixed_n: Vec<f64>,
    fixed_s: Vec<f64>,
    cache: HashMap<(bool, usize, bool, bool, bool, i64, i64, i64), (std::rc::Rc<Vec<f64>>, f64)>,
    sse_cache: HashMap<Knots, f64>,
    /// the fast mode's Gram memo (`clothoid_fast.rs`); unused when it is off
    fm: fast::Memo,
}

#[path = "clothoid_fast.rs"]
mod fast;

/// A constraint map P (rows: knots, columns: free parameters), 0 / 1.
struct PMap {
    rows: usize,
    cols: usize,
    p: Vec<f64>,
}

impl Model {
    fn new(kappa: &[f64], w: &[f64], pieces: Vec<Piece>, corners: &[usize], sd: f64, step: f64, prior: f64) -> Model {
        let n = kappa.len();
        let d = 5 * n as i64 + 2;
        let x: Vec<f64> = (-d..=d).map(|i| i as f64 / sd).collect();
        let s2 = 2.0f64.sqrt();
        let st = TAU.sqrt();
        let phi_c: Vec<f64> = x.iter().map(|&v| 0.5 * erfc(-v / s2)).collect();
        let phi: Vec<f64> = x.iter().map(|&v| (-0.5 * v * v).exp() / st).collect();
        let sg = sd * step;
        let c2 = pyfloat::pow(sg, 2.0) / 2.0;
        let c3 = pyfloat::pow(sg, 3.0) / 6.0;
        let t0 = phi_c.clone();
        let t1: Vec<f64> = (0..x.len()).map(|i| sg * (x[i] * phi_c[i] + phi[i])).collect();
        let t2: Vec<f64> = (0..x.len()).map(|i| c2 * ((x[i] * x[i] + 1.0) * phi_c[i] + x[i] * phi[i])).collect();
        let t3: Vec<f64> = (0..x.len()).map(|i| {
            c3 * ((pyfloat::pow(x[i], 3.0) + 3.0 * x[i]) * phi_c[i] + (x[i] * x[i] + 2.0) * phi[i])
        }).collect();
        let sw: Vec<f64> = w.iter().map(|v| v.sqrt()).collect();
        let y = cumtrapz(&cumtrapz(kappa, step), step);
        let yw: Vec<f64> = y.iter().zip(&sw).map(|(a, b)| a * b).collect();
        let sh = |t: &[f64], c: usize| -> Vec<f64> { let s = (d - c as i64) as usize; t[s..s + n].to_vec() };
        let mut cols: Vec<Vec<f64>> = vec![vec![1.0; n], (0..n).map(|i| (i as f64 - 0.5 * n as f64) * step).collect()];
        for &c in corners {
            cols.push(sh(&t1, c));
            cols.push(sh(&t0, c));
        }
        let nf = cols.len();
        let mut fw = vec![0.0; n * nf];
        for i in 0..n {
            for (j, c) in cols.iter().enumerate() {
                fw[i * nf + j] = c[i] * sw[i];
            }
        }
        let mut fs = einsum_colsq(&fw, n, nf).into_iter().map(f64::sqrt).collect::<Vec<_>>();
        for v in fs.iter_mut() {
            if *v == 0.0 {
                *v = 1.0;
            }
        }
        let fixed_n: Vec<f64> = (0..n * nf).map(|k| fw[k] / fs[k % nf]).collect();
        Model { n, step, pieces, prior, d, t: [t0, t1, t2, t3], sw, yw, nf, fixed_n, fixed_s: fs, cache: HashMap::new(),
                sse_cache: HashMap::new(), fm: Default::default() }
    }

    /// `_ramps(p, K, j)` (open pieces): (table, position, coef); table 2 = value jump, 3 = slope change.
    fn ramps(&self, p: usize, k: &[i64], j: usize) -> Vec<(usize, i64, f64)> {
        let (a, b) = self.pieces[p];
        let st = self.step;
        let l = k.len();
        if l == 1 {
            return vec![(2, a as i64, 1.0), (2, b as i64, -1.0)];
        }
        if j == 0 {
            let h = (k[1] - k[0]) as f64 * st;
            return vec![(2, k[0], 1.0), (3, k[0], -1.0 / h), (3, k[1], 1.0 / h)];
        }
        if j == l - 1 {
            let h = (k[l - 1] - k[l - 2]) as f64 * st;
            return vec![(3, k[l - 2], 1.0 / h), (3, k[l - 1], -1.0 / h), (2, k[l - 1], -1.0)];
        }
        let (hl, hr) = ((k[j] - k[j - 1]) as f64 * st, (k[j + 1] - k[j]) as f64 * st);
        vec![(3, k[j - 1], 1.0 / hl), (3, k[j], -1.0 / hl - 1.0 / hr), (3, k[j + 1], 1.0 / hr)]
    }

    /// `_col(p, K, j, domain)`: (unit column, its norm).
    fn col(&mut self, p: usize, k: &[i64], j: usize, ydom: bool) -> (std::rc::Rc<Vec<f64>>, f64) {
        let l = k.len();
        let key = (ydom, p, l == 1, j == 0, j == l - 1, k[j.saturating_sub(1)], k[j], k[(j + 1).min(l - 1)]);
        if let Some(h) = self.cache.get(&key) {
            return h.clone();
        }
        let n = self.n;
        let mut col = vec![0.0; n];
        for (kind, t, v) in self.ramps(p, k, j) {
            let tab = &self.t[if ydom { kind } else { kind - 2 }];
            let s = (self.d - t) as usize;
            for i in 0..n {
                col[i] += v * tab[s + i];
            }
        }
        if ydom {
            for i in 0..n {
                col[i] *= self.sw[i];
            }
        }
        let nrm = accel::dot(&col, &col).sqrt();
        let out = if nrm > 0.0 { (std::rc::Rc::new(col.iter().map(|c| c / nrm).collect()), nrm) } else { (std::rc::Rc::new(col), 1.0) };
        if self.cache.len() > 20000 {
            self.cache.clear();
        }
        self.cache.insert(key, out.clone());
        out
    }

    fn cols(&mut self, knots: &Knots, ydom: bool) -> Vec<(std::rc::Rc<Vec<f64>>, f64)> {
        let mut out = Vec::new();
        for (p, k) in knots.iter().enumerate() {
            for j in 0..k.len() {
                out.push(self.col(p, k, j, ydom));
            }
        }
        out
    }

    /// `solve(knots, P)`: (sse, knot values, fixed coefs).
    fn solve(&mut self, knots: &Knots, pm: Option<&PMap>) -> Result<(f64, Vec<f64>), String> {
        let (n, nf) = (self.n, self.nf);
        let cols = self.cols(knots, true);
        let (m, a_left, scale_left): (usize, Vec<f64>, Vec<f64>) = match pm {
            None => {
                let m = cols.len();
                let mut a = vec![0.0; n * m];
                for (c, (v, _)) in cols.iter().enumerate() {
                    for i in 0..n {
                        a[i * m + c] = v[i];
                    }
                }
                (m, a, cols.iter().map(|c| c.1).collect())
            }
            Some(pm) => {
                let m = pm.cols;
                let mut h = vec![0.0; n * m];
                for r in 0..pm.rows {
                    for g in 0..m {
                        let pv = pm.p[r * m + g];
                        if pv != 0.0 {
                            let (c, s) = (&cols[r].0, cols[r].1);
                            let f = s * pv;
                            for i in 0..n {
                                h[i * m + g] += c[i] * f;
                            }
                        }
                    }
                }
                let mut hs: Vec<f64> = einsum_colsq(&h, n, m).into_iter().map(f64::sqrt).collect();
                for v in hs.iter_mut() {
                    if *v == 0.0 {
                        *v = 1.0;
                    }
                }
                let a = (0..n * m).map(|k| h[k] / hs[k % m]).collect();
                (m, a, hs)
            }
        };
        let kk = m + nf;
        let mut a = vec![0.0; n * kk];
        for i in 0..n {
            a[i * kk..i * kk + m].copy_from_slice(&a_left[i * m..(i + 1) * m]);
            a[i * kk + m..(i + 1) * kk].copy_from_slice(&self.fixed_n[i * nf..(i + 1) * nf]);
        }
        let mut scale = scale_left;
        scale.extend_from_slice(&self.fixed_s);
        let mut pd = vec![0.0; kk];
        for g in 0..m {
            let mult = match pm {
                None => 1.0,
                Some(pm) => (0..pm.rows).map(|r| pm.p[r * m + g] * pm.p[r * m + g]).sum::<f64>(),
            };
            pd[g] = self.prior * mult / (scale[g] * scale[g]);
        }
        let mut gm = accel::gram(&a, n, kk);
        for i in 0..kk {
            for j in 0..kk {
                gm[i * kk + j] += if i == j { pd[i] + 1e-13 } else { 0.0 };
            }
        }
        let rhs = accel::matvec_t(&a, n, kk, &self.yw);
        let c = accel::solve_n(&gm, kk, &rhs).map_err(|e| format!("clothoid solve: {e} (lstsq fallback not ported)"))?;
        if !c.iter().all(|v| v.is_finite()) {
            return Err("clothoid solve not finite (lstsq fallback not ported)".into());
        }
        let ac = accel::matvec(&a, n, kk, &c);
        let r: Vec<f64> = self.yw.iter().zip(&ac).map(|(y, v)| y - v).collect();
        let pcc: Vec<f64> = (0..kk).map(|i| pd[i] * c[i] * c[i]).collect();
        let e = accel::dot(&r, &r) + npmath::sum(&pcc);
        let c: Vec<f64> = c.iter().zip(&scale).map(|(a, b)| a / b).collect();
        let h = &c[..m];
        let vals = match pm {
            None => h.to_vec(),
            Some(pm) => pmat_vec(&pm.p, pm.rows, m, h),
        };
        Ok((e, vals))
    }

    fn sse(&mut self, knots: &Knots) -> Result<f64, String> {
        if let Some(&e) = self.sse_cache.get(knots) {
            return Ok(e);
        }
        let fast = if super::gfast::on() { self.sse_fast(knots) } else { None };
        let e = match fast {
            Some(e) => e,
            None => self.solve(knots, None)?.0,
        };
        if self.sse_cache.len() > 200000 {
            self.sse_cache.clear();
        }
        self.sse_cache.insert(knots.clone(), e);
        Ok(e)
    }
}

/// `M @ v` for a C-contiguous (rows, m) matrix (numpy's no-BLAS inner loop when m == 1).
fn pmat_vec(p: &[f64], rows: usize, m: usize, v: &[f64]) -> Vec<f64> {
    if m == 1 {
        return (0..rows).map(|r| 0.0 + p[r] * v[0]).collect();
    }
    accel::matvec(p, rows, m, v)
}

fn segments_from(knots: &Knots, vals: &[f64], pieces: &[Piece]) -> Vec<(i64, i64, f64, f64, usize)> {
    let mut out = Vec::new();
    let mut off = 0;
    for (p, &(a, b)) in pieces.iter().enumerate() {
        let k = &knots[p];
        let v = &vals[off..off + k.len()];
        off += k.len();
        let (kx, vx): (Vec<i64>, Vec<f64>) = if k.len() == 1 { (vec![a as i64, b as i64], vec![v[0], v[0]]) } else { (k.clone(), v.to_vec()) };
        for i in 0..kx.len() - 1 {
            out.push((kx[i], kx[i + 1], vx[i], vx[i + 1], p));
        }
    }
    out
}

fn abs_mean(a: f64, b: f64) -> f64 {
    if a * b >= 0.0 {
        return 0.5 * (a.abs() + b.abs());
    }
    0.5 * (a * a + b * b) / (a.abs() + b.abs())
}

fn classify(k0: f64, k1: f64, length: f64, ttol: f64, min_len: f64) -> &'static str {
    let l = pyfloat::max(pyfloat::max(length, min_len), 1e-12);
    if abs_mean(k0, k1) * l <= ttol {
        return "line";
    }
    if (k1 - k0).abs() * l / 4.0 <= ttol { "arc" } else { "clothoid" }
}

fn resolve_conflicts(raw: &[(i64, i64, f64, f64, usize)], kinds: &[&'static str], step: f64, ttol: f64, min_len: f64) -> Vec<&'static str> {
    let mut kinds = kinds.to_vec();
    let pairs: Vec<(usize, usize)> = (0..raw.len().saturating_sub(1)).filter(|&i| raw[i].4 == raw[i + 1].4).map(|i| (i, i + 1)).collect();
    let close = |i: usize, k: f64| -> bool {
        let (a, b, k0, k1, _) = raw[i];
        abs_mean(k0 - k, k1 - k) * pyfloat::max((b - a) as f64 * step, min_len) <= ttol
    };
    let mut changed = true;
    while changed {
        changed = false;
        for &(i, j) in &pairs {
            let (ki, kj) = (kinds[i], kinds[j]);
            if (ki == "line" && kj == "arc") || (ki == "arc" && kj == "line") {
                let (li, ai) = if ki == "line" { (i, j) } else { (j, i) };
                let ka = 0.5 * (raw[ai].2 + raw[ai].3);
                kinds[li] = if close(li, ka) { "arc" } else { "clothoid" };
                changed = true;
            }
        }
    }
    kinds
}

fn constraint_map(knots: &Knots, kinds: &[&str]) -> PMap {
    let mut offs = Vec::new();
    let mut m = 0;
    for k in knots {
        offs.push(m);
        m += k.len();
    }
    let mut ends = Vec::new();
    for (p, k) in knots.iter().enumerate() {
        let l = k.len();
        if l == 1 {
            ends.push((offs[p], offs[p]));
        } else {
            ends.extend((0..l - 1).map(|i| (offs[p] + i, offs[p] + i + 1)));
        }
    }
    let mut parent: Vec<usize> = (0..m).collect();
    fn find(parent: &mut [usize], mut x: usize) -> usize {
        while parent[x] != x {
            parent[x] = parent[parent[x]];
            x = parent[x];
        }
        x
    }
    let mut zero = BTreeSet::new();
    for (&(i0, i1), kd) in ends.iter().zip(kinds) {
        if *kd == "line" {
            zero.insert(i0);
            zero.insert(i1);
        } else if *kd == "arc" {
            let r1 = find(&mut parent, i1);
            let r0 = find(&mut parent, i0);
            parent[r0] = r1;
        }
    }
    let zero_roots: BTreeSet<usize> = zero.iter().map(|&i| find(&mut parent, i)).collect();
    let all: BTreeSet<usize> = (0..m).map(|i| find(&mut parent, i)).collect();
    let roots: Vec<usize> = all.difference(&zero_roots).copied().collect();
    let cols = roots.len().max(1);
    let mut p = vec![0.0; m * cols];
    for i in 0..m {
        let r = find(&mut parent, i);
        if let Some(c) = roots.iter().position(|&x| x == r) {
            p[i * cols + c] = 1.0;
        }
    }
    PMap { rows: m, cols, p }
}

struct Ctx<'a> {
    model: &'a mut Model,
    pieces: Vec<Piece>,
    margins: Vec<(i64, i64)>,
    n: usize,
    min_k: i64,
}

impl Ctx<'_> {
    fn limits(&self, cfg: &Knots, p: usize, i: usize) -> (i64, i64) {
        let k = &cfg[p];
        let lo = k[i - 1] + if i == 1 { self.margins[p].0 } else { self.min_k };
        let hi = k[i + 1] - if i == k.len() - 2 { self.margins[p].1 } else { self.min_k };
        (lo, hi)
    }

    fn put(cfg: &Knots, p: usize, mut k: Vec<i64>) -> Knots {
        let mut out = cfg.clone();
        k.sort();
        out[p] = k;
        out
    }

    fn mv(&mut self, cfg: Knots, e0: f64, p: usize, i: usize) -> Result<(Knots, f64, bool), String> {
        let (lo, hi) = self.limits(&cfg, p, i);
        let x0 = cfg[p][i];
        if hi < lo {
            return Ok((cfg, e0, false));
        }
        let f = |s: &mut Self, x: i64| -> Result<(f64, Knots), String> {
            let mut k2 = cfg[p].clone();
            k2[i] = x;
            let tr = Self::put(&cfg, p, k2);
            Ok((s.model.sse(&tr)?, tr))
        };
        let (mut bx, mut bf, mut bt): (i64, f64, Option<Knots>) = (x0, e0, None);
        for d in [1i64, -1] {
            let mut h = 1i64;
            while lo <= bx + d * h && bx + d * h <= hi {
                let (e, tr) = f(self, bx + d * h)?;
                if e < bf {
                    bx += d * h;
                    bf = e;
                    bt = Some(tr);
                    h *= 2;
                } else {
                    break;
                }
            }
            if bt.is_some() {
                break;
            }
        }
        if bt.is_none() {
            return Ok((cfg, e0, false));
        }
        let mut improved = true;
        while improved {
            improved = false;
            for d in [1i64, -1] {
                if lo <= bx + d && bx + d <= hi {
                    let (e, tr) = f(self, bx + d)?;
                    if e < bf {
                        bx += d;
                        bf = e;
                        bt = Some(tr);
                        improved = true;
                    }
                }
            }
        }
        Ok((bt.unwrap(), bf, true))
    }

    fn sweep(&mut self, mut cfg: Knots, mut e0: f64, max_sweeps: usize, only: Option<&[(usize, i64)]>) -> Result<(Knots, f64), String> {
        for _ in 0..max_sweeps {
            let mut moved = false;
            for p in 0..self.pieces.len() {
                let l = cfg[p].len();
                for i in 1..l.saturating_sub(1) {
                    if let Some(o) = only {
                        if !o.contains(&(p, i as i64)) {
                            continue;
                        }
                    }
                    if i < cfg[p].len() {
                        let (c, e, m) = self.mv(cfg, e0, p, i)?;
                        cfg = c;
                        e0 = e;
                        moved |= m;
                    }
                }
            }
            if !moved {
                break;
            }
        }
        Ok((cfg, e0))
    }

    fn greedy(&mut self, knots: Knots, lam: f64, gstride: usize, valid: &[bool]) -> Result<(Knots, f64), String> {
        let n = self.n;
        let cur = self.model.sse(&knots)?;
        let (mut knots, mut cur) = self.sweep(knots, cur, 8, None)?;
        for _ in 0..MAX_ITERS {
            let mut best: (f64, Option<Knots>) = (f64::INFINITY, None);
            for p in 0..self.pieces.len() {
                for i in 1..knots[p].len().saturating_sub(1) {
                    let mut k = knots[p].clone();
                    k.remove(i);
                    let mut tr = Self::put(&knots, p, k);
                    let mut e = self.model.sse(&tr)?;
                    if e - cur < 4.0 * lam {
                        let nb = [(p, i as i64 - 1), (p, i as i64)];
                        let r = self.sweep(tr, e, 2, Some(&nb))?;
                        tr = r.0;
                        e = r.1;
                    }
                    if e < best.0 {
                        best = (e, Some(tr));
                    }
                }
            }
            if let (e, Some(tr)) = &best {
                if e - cur < lam {
                    let r = self.sweep(tr.clone(), *e, 2, None)?;
                    knots = r.0;
                    cur = r.1;
                    continue;
                }
            }
            let mut best: (f64, Option<Knots>) = (cur, None);
            let mut x = gstride / 2;
            while x < n {
                if valid[x] {
                    let np_ = self.pieces.len();
                    let p = (0..np_).find(|&q| {
                        let (a, b) = self.pieces[q];
                        (a <= x && x < b) || (q == np_ - 1 && x <= b)
                    }).expect("a piece holds every sample");
                    let (a, b) = self.pieces[p];
                    let k = &knots[p];
                    let skip = (x as i64 - a as i64) < self.margins[p].0 || (b as i64 - x as i64) < self.margins[p].1;
                    if !skip {
                        let dmin = k.iter().map(|&v| (v - x as i64).abs()).min().unwrap();
                        if dmin >= self.min_k {
                            let mut k2 = k.clone();
                            k2.push(x as i64);
                            let tr = Self::put(&knots, p, k2);
                            let e = self.model.sse(&tr)?;
                            if e < best.0 {
                                best = (e, Some(tr));
                            }
                        }
                    }
                }
                x += gstride;
            }
            if let (e, Some(tr)) = best {
                if cur - e > lam {
                    let r = self.sweep(tr, e, 3, None)?;
                    knots = r.0;
                    cur = r.1;
                    continue;
                }
            }
            break;
        }
        Ok((knots, cur))
    }

    fn polish(&mut self, knots: &Knots, pm: &PMap) -> Result<(Knots, f64), String> {
        let mut knots = knots.clone();
        let mut e0 = self.model.solve(&knots, Some(pm))?.0;
        for _ in 0..2 {
            let mut moved = false;
            for p in 0..self.pieces.len() {
                let mut k = knots[p].clone();
                for i in 1..k.len().saturating_sub(1) {
                    let lo = k[i - 1] + if i == 1 { self.margins[p].0 } else { self.min_k };
                    let hi = k[i + 1] - if i == k.len() - 2 { self.margins[p].1 } else { self.min_k };
                    for d in [1i64, -1] {
                        while lo <= k[i] + d && k[i] + d <= hi {
                            let mut k2 = k.clone();
                            k2[i] += d;
                            let mut trial = knots.clone();
                            trial[p] = k2.clone();
                            let e = self.model.solve(&trial, Some(pm))?.0;
                            if e < e0 {
                                knots = trial;
                                e0 = e;
                                k = k2;
                                moved = true;
                            } else {
                                break;
                            }
                        }
                    }
                }
            }
            if !moved {
                break;
            }
        }
        Ok((knots, e0))
    }

    #[allow(clippy::type_complexity)]
    fn verify_labels(&mut self, knots: Knots, kinds: Vec<&'static str>, sse_free: f64, lam: f64)
                     -> Result<(Knots, Vec<&'static str>, Vec<f64>), String> {
        let mut knots = knots;
        let mut kinds = kinds;
        let m: usize = knots.iter().map(|k| k.len()).sum();
        let bad = |e: f64, removed: i64| removed > 0 && e - sse_free > removed as f64 * lam * VERIFY_K;
        let mut pm = constraint_map(&knots, &kinds);
        let mut e = self.model.solve(&knots, Some(&pm))?.0;
        let mut removed = m as i64 - pm.cols as i64;
        if bad(e, removed) {
            let r = self.polish(&knots, &pm)?;
            knots = r.0;
            e = r.1;
            let mut relaxed = false;
            while bad(e, removed) {
                let mut best: Option<(f64, i64, PMap, Vec<&'static str>)> = None;
                for i in 0..kinds.len() {
                    if kinds[i] == "clothoid" {
                        continue;
                    }
                    let mut trial = kinds.clone();
                    trial[i] = "clothoid";
                    let p2 = constraint_map(&knots, &trial);
                    let e2 = self.model.solve(&knots, Some(&p2))?.0;
                    let r2 = m as i64 - p2.cols as i64;
                    if best.as_ref().is_none_or(|b| e2 < b.0) {
                        best = Some((e2, r2, p2, trial));
                    }
                }
                let Some(b) = best else { break };
                e = b.0;
                removed = b.1;
                pm = b.2;
                kinds = b.3;
                relaxed = true;
            }
            if relaxed {
                let r = self.polish(&knots, &pm)?;
                knots = r.0;
            }
        }
        let v = self.model.solve(&knots, Some(&pm))?.1;
        Ok((knots, kinds, v))
    }
}

// ---------------------------------------------------------------------------
// fit_stroke
// ---------------------------------------------------------------------------

/// `_tiny_fit(pts, sm, sigma, step, T, False)`.
fn tiny_fit(pts: &[Pt], sm: &[Pt], sigma: f64, step: f64, t: f64) -> Result<Fit, String> {
    let el: Vec<f64> = pts.windows(2).map(|w| (w[1].0 - w[0].0).hypot(w[1].1 - w[0].1)).collect();
    let tot = npmath::sum(&el);
    let mut t = t;
    if tot > 0.0 {
        t = tot;
    }
    let t = pyfloat::max(t, 0.0);
    let turn = if sm.len() >= 3 {
        let th = theta_of(sm);
        th[th.len() - 1] - th[0]
    } else {
        0.0
    };
    let k = if t > 0.0 { turn / t } else { 0.0 };
    let kd = if turn.abs() <= turn_floor() { "line" } else { "arc" };
    let kv = if kd == "arc" { k } else { 0.0 };
    let mut fit = Fit { segments: vec![Segment { kind: kd, s0: 0.0, s1: t, k0: kv, k1: kv }], corners: vec![], corner_angles: vec![],
                        sigma, length: t, step, rms_position_error: 0.0 };
    if sm.len() >= 2 && t > 0.0 {
        fit.rms_position_error = position_error(&fit, sm, step)?;
    }
    Ok(fit)
}

fn integrate_segments(segments: &[Segment], lo: f64, hi: f64) -> f64 {
    let mut tot = 0.0;
    for g in segments {
        let (a, b) = (pyfloat::max(g.s0, lo), pyfloat::min(g.s1, hi));
        if b <= a {
            continue;
        }
        let ka = g.k0 + g.slope() * (a - g.s0 - 0.0);
        let kb = g.k0 + g.slope() * (b - g.s0 - 0.0);
        tot += 0.5 * (ka + kb) * (b - a);
    }
    tot
}

type MemoKey = Vec<u64>;

/// `fit_stroke`'s per-process memo (`_FIT_MEMO`, 4,096 fits, least recently used out): speed only, a
/// fit is deterministic, so a hit is what a refit returns. A chart redrawn through another hand, or
/// with another `amount`, refits the very same polylines.
static FIT_MEMO: std::sync::OnceLock<std::sync::Mutex<(HashMap<MemoKey, (Fit, u64)>, u64)>> = std::sync::OnceLock::new();

/// `fit_stroke(points, sigma=)` for an open stroke, every other argument at its default (memoised).
pub fn fit_stroke(points: &[Pt], sigma: f64) -> Result<Fit, String> {
    let mut key: MemoKey = points.iter().flat_map(|p| [p.0.to_bits(), p.1.to_bits()]).collect();
    key.push(sigma.to_bits());
    let memo = FIT_MEMO.get_or_init(Default::default);
    {
        let mut g = memo.lock().unwrap();
        g.1 += 1;
        let tick = g.1;
        if let Some(e) = g.0.get_mut(&key) {
            e.1 = tick;
            return Ok(e.0.clone());
        }
    }
    let fit = fit_stroke_uncached(points, sigma)?;
    let mut g = memo.lock().unwrap();
    g.1 += 1;
    let tick = g.1;
    g.0.insert(key, (fit.clone(), tick));
    if g.0.len() > 4096 {
        let old = g.0.iter().min_by_key(|(_, v)| v.1).map(|(k, _)| k.clone()).unwrap();
        g.0.remove(&old);
    }
    Ok(fit)
}

fn fit_stroke_uncached(points: &[Pt], sigma: f64) -> Result<Fit, String> {
    if sigma <= 0.0 {
        return Err("sigma must be > 0".into());
    }
    let step0 = pyfloat::max(sigma / 4.0, 1e-6);
    let pts = points.to_vec();
    let (kappa0, sm0) = kappa_s(&pts, sigma, step0);
    let n0 = kappa0.len();
    let sd0 = sigma / step0;
    if n0 < 8 || (n0 as f64) < 2.0 * ZONE_END * sd0 + 8.0 {
        let t0 = (n0.max(1) - 1) as f64 * step0;
        return tiny_fit(&pts, &sm0, sigma, step0, t0);
    }
    let theta0 = theta_of(&sm0);
    let ns0 = |x: f64| rnd(x * sd0).max(1) as usize;
    let cidx0 = detect_corners(&theta0, &kappa0, ns0(CORNER_HALF), ns0(CORNER_SUPPRESS), corner_angle_default(), ns0(ZONE_CORNER + 0.5));
    let (kappa, theta, sm, cu, step2, ratio) = true_arclength_grid(&kappa0, &theta0, &sm0, &cidx0, step0, sd0);
    let mut step = step2;
    let mut sig = sigma * ratio;
    let n = kappa.len();
    let mut t = (n - 1) as f64 * step;
    let sd = sig / step;
    let ns = |x: f64| rnd(x * sd).max(1) as i64;
    let mut bnd = vec![0usize];
    bnd.extend_from_slice(&cu);
    bnd.push(n - 1);
    let pieces: Vec<Piece> = (0..bnd.len() - 1).filter(|&i| bnd[i + 1] > bnd[i]).map(|i| (bnd[i], bnd[i + 1])).collect();
    let (m_end, m_cor) = (ns(ZONE_END + 1.0), ns(ZONE_CORNER + 1.0));
    let margins: Vec<(i64, i64)> = pieces.iter().map(|&(a, b)| (if a == 0 { m_end } else { m_cor }, if b == n - 1 { m_end } else { m_cor })).collect();
    let w = zone_weights(n, &cu, sd);
    let wsum = npmath::sum(&w);
    if wsum < 8.0 {
        return tiny_fit(&pts, &sm0, sigma, step, t);
    }
    let valid: Vec<bool> = w.iter().map(|&v| v > 0.0).collect();
    let n_eff = pyfloat::max(wsum / sd, E);
    let mut kap_u = kappa.clone();
    let sigma_t = diff_noise(&cumtrapz(&kap_u, step), &valid, ns(3.0) as usize, 3);
    let infl = 1.0 + 0.5 * pyfloat::pow(sigma_t, 2.0);
    step /= infl;
    sig /= infl;
    t /= infl;
    for v in kap_u.iter_mut() {
        *v *= infl;
    }
    let theta_m = cumtrapz(&kap_u, step);
    let y_m = cumtrapz(&theta_m, step);
    let sigma_y = diff_noise(&y_m, &valid, ns(3.0) as usize, 4);
    let s_y = pyfloat::max(sigma_y, FLOOR_Y * sig);
    let lam = PEN_C * 2.0 * pyfloat::pow(s_y, 2.0) * sd * n_eff.ln();
    let ttol = pyfloat::max(TURN_Z * sigma_t, turn_floor());
    let min_k = ns(MIN_SEG);

    // stage 1
    let abs_floor = FLOOR_ABS / sig;
    let (mut kk, mut stot, mut sn1, mut ks1, mut mult) = (Vec::new(), 0.0, 0.0, 0.0, 0.0);
    for m in [0.0, 0.5, 1.0, 2.0, 4.0] {
        mult = m;
        kk = if m > 0.0 { gaussian_filter1d(&kap_u, m * sd, Mode::Nearest) } else { kap_u.clone() };
        stot = 1.0f64.hypot(m);
        sn1 = diff_noise(&kk, &valid, ns(2.0 * stot) as usize, 2);
        let akv: Vec<f64> = (0..n).filter(|&i| valid[i]).map(|i| kk[i].abs()).collect();
        ks1 = npmath::percentile(&akv, 90.0);
        if sn1 <= 0.1 * ks1 || sn1 <= abs_floor {
            break;
        }
    }
    let s_eff1 = pyfloat::max(pyfloat::max(sn1, FLOOR_REL_1 * ks1), abs_floor);
    let lam1 = 2.0 * pyfloat::pow(s_eff1, 2.0) * sd * stot * n_eff.ln();
    let stride0 = rnd(0.5 * sd).max(1) as usize;
    let mut knots: Knots = Vec::new();
    for (&(a, b), &(ma, mb)) in pieces.iter().zip(&margins) {
        let idx: Vec<usize> = (0..n).filter(|&i| i >= a && i <= b && valid[i]).collect();
        let mut interior: Vec<i64> = Vec::new();
        if idx.len() as i64 >= 2 * min_k {
            let stride = stride0.max((idx.len() as f64 / MAX_CANDIDATES).ceil() as usize);
            let xi: Vec<f64> = idx.iter().map(|&i| i as f64 * step).collect();
            let yi: Vec<f64> = idx.iter().map(|&i| kk[i]).collect();
            let f = dp_breaks(&xi, &yi, lam1, stride, min_k.max(ns(mult)) as usize);
            interior = f.into_iter().map(|k| idx[k] as i64).collect();
        }
        let mut k = vec![a as i64];
        k.extend(interior.into_iter().filter(|&x| a as i64 + ma <= x && x <= b as i64 - mb));
        k.push(b as i64);
        knots.push(k);
    }

    // stage 2
    let prior = pyfloat::pow(s_y, 2.0) * pyfloat::pow(sig / KAPPA_PRIOR, 2.0);
    let mut model = Model::new(&kap_u, &w, pieces.clone(), &cu, sd, step, prior);
    let gstride = (ns(1.0) as usize).max((n as f64 / MAX_GRID).ceil() as usize);
    let mut cx = Ctx { model: &mut model, pieces: pieces.clone(), margins, n, min_k };
    let (knots, _cur) = cx.greedy(knots, lam, gstride, &valid)?;

    // classify, constrain, refit
    let (_, vals) = cx.model.solve(&knots, None)?;
    let raw = segments_from(&knots, &vals, &pieces);
    let mut kinds = Vec::new();
    for &(a, b, k0, k1, _) in &raw {
        let good: Vec<i64> = (a..=b).filter(|&i| valid[(i as usize) % n]).map(|i| i - a).collect();
        if good.len() >= 2 && b > a {
            let (fa, fb) = (good[0] as f64 / (b - a) as f64, good[good.len() - 1] as f64 / (b - a) as f64);
            let (k0c, k1c) = (k0 + (k1 - k0) * fa, k0 + (k1 - k0) * fb);
            kinds.push(classify(k0c, k1c, (good[good.len() - 1] - good[0]) as f64 * step, ttol, TURN_MIN_LEN * sig));
        } else {
            kinds.push(classify(k0, k1, (b - a) as f64 * step, ttol, TURN_MIN_LEN * sig));
        }
    }
    let kinds = resolve_conflicts(&raw, &kinds, step, ttol, TURN_MIN_LEN * sig);
    let s_v = pyfloat::max(sigma_y, FLOOR_Y_VERIFY * sig);
    let lam_v = PEN_C * 2.0 * pyfloat::pow(s_v, 2.0) * sd * n_eff.ln();
    let sse_free = cx.model.sse(&knots)?;
    let (knots, kinds, vals_c) = cx.verify_labels(knots, kinds, sse_free, lam_v)?;
    let raw_c = segments_from(&knots, &vals_c, &pieces);

    let mut merged: Vec<(i64, i64, f64, f64, usize, &'static str)> = Vec::new();
    for (&(a, b, k0, k1, p), &kd) in raw_c.iter().zip(&kinds) {
        let (k0, k1) = match kd {
            "line" => (0.0, 0.0),
            "arc" => {
                let v = 0.5 * (k0 + k1);
                (v, v)
            }
            _ => (k0, k1),
        };
        if let Some(last) = merged.last_mut() {
            if last.4 == p && last.5 == kd && kd != "clothoid" && (last.3 - k0).abs() <= 1e-12 + 1e-9 * k0.abs() {
                last.1 = b;
                continue;
            }
        }
        merged.push((a, b, k0, k1, p, kd));
    }
    let segments: Vec<Segment> = merged.iter().map(|&(a, b, k0, k1, _, kd)| Segment { kind: kd, s0: a as f64 * step, s1: b as f64 * step, k0, k1 })
        .collect();

    // corner angles
    let corners_s: Vec<f64> = cu.iter().map(|&c| c as f64 * step).collect();
    let mut kfit = vec![0.0; n];
    for &(a, b, k0, k1, _, _) in &merged {
        let den = (b - a).max(1) as f64;
        for ii in a..b {
            kfit[ii as usize] = k0 + (k1 - k0) * (ii - a) as f64 / den;
        }
    }
    kfit[n - 1] = merged[merged.len() - 1].3;
    let big_theta = cumtrapz(&kfit, step);
    let resid: Vec<f64> = theta.iter().zip(&big_theta).map(|(a, b)| a - b).collect();
    let (ww, hw) = (ns(CORNER_AVG), ns(4.0));
    let ni = n as i64;
    let mut angles = Vec::new();
    for (j, &c) in cu.iter().enumerate() {
        let c = c as i64;
        let pc = if j > 0 { cu[j - 1] as i64 } else { c - 2 * ww - 2 };
        let nc = if j + 1 < cu.len() { cu[j + 1] as i64 } else { c + 2 * ww + 2 };
        let (lo_lim, hi_lim) = (floordiv(pc + c, 2), floordiv(c + nc + 1, 2));
        let bi: Vec<i64> = ((c - ww).max(lo_lim + 1)..c).filter(|&i| i >= 0).collect();
        let ai: Vec<i64> = (c + 1..=(c + ww).min(hi_lim - 1)).filter(|&i| i < ni).collect();
        let rb: Vec<f64> = bi.iter().filter(|&&i| valid[i as usize]).map(|&i| resid[i as usize] + 0.0).collect();
        let ra: Vec<f64> = ai.iter().filter(|&&i| valid[i as usize]).map(|&i| resid[i as usize]).collect();
        let ang = if rb.len() >= 2 && ra.len() >= 2 {
            mean(&ra) - mean(&rb)
        } else {
            let (lo, hi) = ((c - hw).max(lo_lim).max(0), (c + hw).min(hi_lim).min(ni - 1));
            let ft = integrate_segments(&segments, lo as f64 * step, hi as f64 * step);
            theta[hi.clamp(0, ni - 1) as usize] - theta[lo.clamp(0, ni - 1) as usize] - ft
        };
        angles.push(-wrap(-ang));
    }
    let mut fit = Fit { segments, corners: corners_s, corner_angles: angles, sigma, length: t, step, rms_position_error: 0.0 };
    fit.rms_position_error = position_error(&fit, &sm, step)?;
    Ok(fit)
}

// ---------------------------------------------------------------------------
// reconstruct
// ---------------------------------------------------------------------------

/// `_runs(fit)`: corner-free runs, each with the corner angle applied before it.
fn runs(fit: &Fit) -> Vec<(Vec<Segment>, f64)> {
    let tol = pyfloat::max(fit.step, 1e-9) * 0.5;
    let at_corner = |x: f64| fit.corners.iter().position(|&c| (x - c).abs() <= tol);
    let mut out = Vec::new();
    let mut cur: Vec<Segment> = Vec::new();
    let mut turn = 0.0;
    for (i, g) in fit.segments.iter().enumerate() {
        let j = if i > 0 { at_corner(g.s0) } else { None };
        if let Some(j) = j {
            if !cur.is_empty() {
                out.push((std::mem::take(&mut cur), turn));
                turn = fit.corner_angles.get(j).copied().unwrap_or(0.0);
            }
        }
        cur.push(*g);
    }
    if !cur.is_empty() {
        out.push((cur, turn));
    }
    out
}

/// `reconstruct(fit, start, heading, step)`.
pub fn reconstruct(fit: &Fit, start: Pt, heading: f64, step: f64) -> Vec<Pt> {
    let mut pos = start;
    let mut h = heading;
    let mut out = vec![pos];
    for (run, turn) in runs(fit) {
        h += turn;
        let mut b = vec![run[0].s0];
        let mut k = vec![run[0].k0];
        for g in &run {
            b.push(g.s1);
            k.push(g.k1);
        }
        let b0 = b[0];
        let b: Vec<f64> = b.iter().map(|x| x - b0).collect();
        if b[b.len() - 1] <= 0.0 {
            continue;
        }
        let pts = integrate_kappa(&b, &k, step, pos, h);
        out.extend_from_slice(&pts[1..]);
        pos = pts[pts.len() - 1];
        let terms: Vec<f64> = (0..k.len() - 1).map(|i| 0.5 * (k[i + 1] + k[i]) * (b[i + 1] - b[i])).collect();
        h += npmath::sum(&terms);
    }
    out
}

/// 2 x 2 @ 2 x 2 as Accelerate computes it (rule 46).
fn mm22(a: [f64; 4], b: [f64; 4]) -> [f64; 4] {
    let r = matmul_n22(&[(a[0], a[1]), (a[2], a[3])], b);
    [r[0].0, r[0].1, r[1].0, r[1].1]
}

fn t22(a: [f64; 4]) -> [f64; 4] {
    [a[0], a[2], a[1], a[3]]
}

/// `_kabsch(src, dst)` -> (ms, Rm.T, md): the map `(p - ms) @ Rm.T + md`. `or_one`: grammar's
/// `np.sign(det) or 1.0` (`_position_error` keeps a sign of 0).
fn kabsch(src: &[Pt], dst: &[Pt], or_one: bool) -> Result<(Pt, [f64; 4], Pt), String> {
    let (ms, md) = (mean0(src), mean0(dst));
    let a: Vec<f64> = src.iter().flat_map(|p| [p.0 - ms.0, p.1 - ms.1]).collect();
    let b: Vec<f64> = dst.iter().flat_map(|p| [p.0 - md.0, p.1 - md.1]).collect();
    let hm = accel::gemm_tn2(&a, &b);
    let (u, _, vt) = accel::svd2_full(hm)?;
    let mut d = sign(accel::det2(mm22(t22(vt), t22(u))));
    if or_one && d == 0.0 {
        d = 1.0;
    }
    let rm = mm22(mm22(t22(vt), [1.0, 0.0, 0.0, d]), t22(u));
    Ok((ms, t22(rm), md))
}

fn apply(p: &[Pt], (ms, rt, md): (Pt, [f64; 4], Pt)) -> Vec<Pt> {
    let z: Vec<Pt> = p.iter().map(|q| (q.0 - ms.0, q.1 - ms.1)).collect();
    matmul_n22(&z, rt).into_iter().map(|q| (q.0 + md.0, q.1 + md.1)).collect()
}

/// `_position_error(fit, sm, step)`.
fn position_error(fit: &Fit, sm: &[Pt], step: f64) -> Result<f64, String> {
    let rec = reconstruct(fit, (0.0, 0.0), 0.0, step);
    if rec.len() < 2 || sm.len() < 2 {
        return Ok(0.0);
    }
    let srec = arclength(&rec);
    let last = srec[srec.len() - 1];
    let u: Vec<f64> = (0..sm.len()).map(|i| {
        let v = i as f64 * step;
        if v < 0.0 { 0.0 } else if v > last { last } else { v }
    }).collect();
    let corr = zip(npmath::interp(&u, &srec, &xs(&rec)), npmath::interp(&u, &srec, &ys(&rec)));
    let (mc, ms) = (mean0(&corr), mean0(sm));
    let a: Vec<f64> = corr.iter().flat_map(|p| [p.0 - mc.0, p.1 - mc.1]).collect();
    let b: Vec<f64> = sm.iter().flat_map(|p| [p.0 - ms.0, p.1 - ms.1]).collect();
    let h = accel::gemm_tn2(&a, &b);
    let (uu, _, vt) = accel::svd2_full(h)?;
    let d = sign(accel::det2(mm22(t22(vt), t22(uu))));
    let r = mm22(mm22(t22(vt), [1.0, 0.0, 0.0, d]), t22(uu));
    let rec_al = apply(&rec, (mc, t22(r), ms));
    let dense_n = ((last / (step / 4.0)).ceil() as i64).max(2) as usize;
    let t = npmath::linspace(0.0, last, dense_n + 1);
    let dense = zip(npmath::interp(&t, &srec, &xs(&rec_al)), npmath::interp(&t, &srec, &ys(&rec_al)));
    let tree = Knn::new(dense, 0.0);
    let d2: Vec<f64> = sm.iter().map(|&q| {
        let d = tree.query(q, 1)[0].0;
        d * d
    }).collect();
    Ok(mean(&d2).sqrt())
}

// ---------------------------------------------------------------------------
// grammar.restyle's base path
// ---------------------------------------------------------------------------

/// restyle's `sc = max(coarse_frac * L, 1e-6)`, L the polyline's length (`np.sum` of the norms).
pub fn restyle_sigma(pts: &[Pt], coarse_frac: f64) -> f64 {
    let d: Vec<f64> = pts.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect();
    pyfloat::max(coarse_frac * npmath::sum(&d), 1e-6)
}

/// The base path of `grammar.restyle(points, ..., coarse_frac=, step=)`: the fit re-integrated and
/// aligned onto the resampled input when plausible, else the smoothed input; resampled at step.
pub fn restyle_base(pts: &[Pt], coarse_frac: f64, step: f64) -> Result<Vec<Pt>, String> {
    let sc = restyle_sigma(pts, coarse_frac);
    let fit = fit_stroke(pts, sc)?;
    let rin = resample(pts, step);
    let ok = fit.corner_angles.iter().all(|a| a.abs() <= PI) && fit.rms_position_error.is_finite() && fit.rms_position_error <= sc;
    let base = if ok {
        let base = reconstruct(&fit, (0.0, 0.0), 0.0, step);
        let n = base.len().min(rin.len());
        let ub: Vec<Pt> = npmath::linspace(0.0, (base.len() - 1) as f64, n).iter().map(|&v| base[v as usize]).collect();
        let ui: Vec<Pt> = npmath::linspace(0.0, (rin.len() - 1) as f64, n).iter().map(|&v| rin[v as usize]).collect();
        apply(&base, kabsch(&ub, &ui, true)?)
    } else {
        smooth(&rin, sc, step)
    };
    Ok(resample(&base, step))
}
