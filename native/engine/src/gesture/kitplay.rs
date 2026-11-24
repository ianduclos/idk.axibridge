//! `arrangers_found_play.py` (the `found_play` arranger, as ccolour's `act_core` calls it), with the
//! pieces of `arrangers_rules.py` (R1 weight, R2 exit motif / become, R3 entry, R5 cover, `_emit`)
//! and `arrangers_contagion.py` (`contagion_walk`, `river_grammar` with its calibration,
//! `gen_meander`, `bends`) it reaches, and found_play's `hand_gen` (a caught hand).
//!
//! Scope: found matter that is river (`oehlen_found_river`) or printed (anything else but a chart).
//! A chart (`diagram`) found part needs the plate grammar and the needles, which no ported study
//! reaches (arch converts every chart); it answers an error naming it.
//!
//! Numbers as Python computes them:
//! - `Generator.multivariate_normal(mean, cov)`: two standard normals z, `u, s = svd(cov)` (numpy's
//!   full `dgesdd`), `x = z @ (u * sqrt(s)).T + mean`, the product plain (20,000 of 20,000).
//! - `np.round(x, 4)` is `rint(x * 1e4) / 1e4`; Python `round(x, n)` is `pyfloat::round_ndigits`.
//! - `x.mean(axis=0)` of points is a left fold per column; `np.linalg.norm` of one vector `ddot`.
//! - cKDTree: `query_ball_point` in the tree's order (`Ground.near`); `query(r)[1]` (the emit's tags
//!   under a cut cover) the nearest index, the lowest on an exact tie.

use std::collections::BTreeMap;
use std::sync::Arc;

use serde_json::{Map, Value};

use crate::geom::poly::{Buffer, Geom, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::handdrift::{generate_tokens_fit, stroke_length, Grammar, Kind, Tok};
use super::kit::{Ctx, Mark, Part, Tag};
use super::kitfound::{arclen, bridge, clip_rect, cover_polygon, resample, tangents, Covers, Ground};
use super::kitmeasure::mean0;
use super::kitrzoom::rotate;
use super::nprandom::Rng;
use super::{npmath, scipy};

const PI: f64 = std::f64::consts::PI;
const OWN: f64 = 0.0;
const RIDE_RIVER: f64 = 1.0;
const RIVER: f64 = 3.0;
const HAND_RIDE: f64 = 6.0;
const RIDE_PLATE: f64 = 2.0;
const RULE: f64 = 4.0;
const TICK: f64 = 5.0;
const HAND_CODE: f64 = 9.0;

fn sub(a: Pt, b: Pt) -> Pt {
    (a.0 - b.0, a.1 - b.1)
}

fn add(a: Pt, b: Pt) -> Pt {
    (a.0 + b.0, a.1 + b.1)
}

fn norm(v: Pt) -> f64 {
    accel::norm(&[v.0, v.1])
}

fn dot(a: Pt, b: Pt) -> f64 {
    accel::dot(&[a.0, a.1], &[b.0, b.1])
}

fn total(p: &[Pt]) -> f64 {
    *arclen(p).last().unwrap_or(&0.0)
}

fn searchsorted(s: &[f64], v: f64) -> usize {
    s.partition_point(|&x| x < v)
}

fn bounds_of(p: &[Pt]) -> (Pt, Pt) {
    let (mut lo, mut hi) = (p[0], p[0]);
    for &(x, y) in &p[1..] {
        lo = (lo.0.min(x), lo.1.min(y));
        hi = (hi.0.max(x), hi.1.max(y));
    }
    (lo, hi)
}

/// `np.sign`.
fn sign(x: f64) -> f64 {
    if x > 0.0 { 1.0 } else if x < 0.0 { -1.0 } else { x * 0.0 }
}

fn zero_crossings(v: &[f64]) -> Vec<usize> {
    (0..v.len().saturating_sub(1)).filter(|&i| sign(v[i + 1]) - sign(v[i]) != 0.0).collect()
}

fn headings(p: &[Pt]) -> Vec<f64> {
    npmath::unwrap(&p.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>())
}

/// `ctx.rng(*tags)` of a part-less stage context.
fn lognorm(rng: &mut Rng, mean: f64, sd: f64) -> f64 {
    let z = rng.normal(0.0, sd);
    mean * (z - pyfloat::pow(sd, 2.0) / 2.0).exp()
}

// ---------------------------------------------------------------------------
// contagion: the river grammar and its fresh rivers
// ---------------------------------------------------------------------------

/// `river_grammar(...)` (the numbers gen_meander reads).
#[derive(Clone, Debug)]
pub struct RiverG {
    mu: [f64; 2],
    cov: [f64; 4],
    profile: Vec<f64>,
    axis_mm: f64,
    om50: f64,
    hb50: f64,
}

/// `Generator.multivariate_normal(mean, cov)` of a 2-vector.
fn multivariate_normal(rng: &mut Rng, mu: [f64; 2], cov: [f64; 4]) -> Result<[f64; 2], String> {
    let (u, s, _) = accel::svd2_full(cov)?;
    let (r0, r1) = (s[0].sqrt(), s[1].sqrt());
    let g = [u[0] * r0, u[1] * r1, u[2] * r0, u[3] * r1];
    let (z0, z1) = (rng.standard_normal(), rng.standard_normal());
    Ok([(z0 * g[0] + z1 * g[1]) + mu[0], (z0 * g[2] + z1 * g[3]) + mu[1]])
}

fn river_measure(lines: &[Vec<Pt>], step: f64, axis_mm: f64, smooth_mm: f64)
                 -> Result<(Vec<f64>, Vec<f64>, Vec<Vec<f64>>), String> {
    let (mut om, mut ln, mut prof) = (Vec::new(), Vec::new(), Vec::new());
    let u17 = npmath::linspace(0.0, 1.0, 17);
    for l in lines {
        let p = resample(l, step);
        if (p.len() as f64) < 4.0 * axis_mm / step {
            continue;
        }
        let th = headings(&p);
        let sm = scipy::gaussian_filter1d(&th, axis_mm / step, scipy::Mode::Nearest);
        let d: Vec<f64> = th.iter().zip(&sm).map(|(a, b)| a - b).collect();
        let r = scipy::gaussian_filter1d(&d, smooth_mm / step, scipy::Mode::Reflect);
        let zc = zero_crossings(&r);
        let ext: Vec<usize> = zc.windows(2).map(|w| {
            let (a, b) = (w[0], w[1]);
            let mut k = a;
            for i in a..=b {
                if r[i].abs() > r[k].abs() {
                    k = i;
                }
            }
            k
        }).collect();
        for w in ext.windows(2) {
            let (k0, k1) = (w[0], w[1]);
            om.push(r[k0].abs());
            ln.push((k1 - k0) as f64 * step);
            let seg = &r[k0..=k1];
            if seg.len() >= 5 {
                let den = seg[seg.len() - 1] - seg[0];
                let y: Vec<f64> = seg.iter().map(|v| (v - seg[0]) / den).collect();
                prof.push(npmath::interp(&u17, &npmath::linspace(0.0, 1.0, seg.len()), &y));
            }
        }
    }
    if om.len() < 8 {
        return Err("contagion: the found river is too short to measure its bends".into());
    }
    Ok((om, ln, prof))
}

fn river_grammar_raw(lines: &[Vec<Pt>], step: f64, axis_mm: f64, smooth_mm: f64) -> Result<RiverG, String> {
    let (om, ln, prof) = river_measure(lines, step, axis_mm, smooth_mm)?;
    let x: Vec<Pt> = om.iter().zip(&ln).map(|(&a, &b)| (a.ln(), b.ln())).collect();
    let m = mean0(&x);
    let cov = accel::cov2(&x);
    let mut profile = vec![0.0; 17];
    if !prof.is_empty() {
        for c in 0..17 {
            let mut acc = 0.0;
            for (i, p) in prof.iter().enumerate() {
                acc = if i == 0 { p[c] } else { acc + p[c] };
            }
            profile[c] = ((acc / prof.len() as f64) * 10000.0).round_ties_even() / 10000.0;
        }
    } else {
        profile = vec![f64::NAN];
    }
    Ok(RiverG { mu: [m.0, m.1], cov, profile, axis_mm, om50: pyfloat::round_ndigits(pyfloat::degrees(npmath::median(&om)), 1),
                hb50: pyfloat::round_ndigits(npmath::median(&ln), 2) })
}

/// `river_grammar(lines, axis_mm=, omega_max=)` (step 0.2, smooth 0.6, calibrated).
pub(crate) fn river_grammar(lines: &[Vec<Pt>], axis_mm: f64, omega_max: f64) -> Result<RiverG, String> {
    let (step, smooth) = (0.2, 0.6);
    let mut g = river_grammar_raw(lines, step, axis_mm, smooth)?;
    let mut mu = g.mu;
    for _ in 0..3 {
        let mut gg = g.clone();
        gg.mu = mu;
        let xy = gen_meander(&mut Rng::from_int(0), &gg, 1500.0, omega_max)?;
        let m = river_grammar_raw(&[xy], step, axis_mm, smooth)?;
        mu = [mu[0] + (g.om50 / pyfloat::max(m.om50, 1e-6)).ln(), mu[1] + (g.hb50 / pyfloat::max(m.hb50, 1e-6)).ln()];
    }
    g.mu = mu;
    Ok(g)
}

/// `gen_meander(rng, g, length_x, step=0.2, omega_max=)`.
fn gen_meander(rng: &mut Rng, g: &RiverG, length_x: f64, omega_max: f64) -> Result<Vec<Pt>, String> {
    let step = 0.2;
    let u17 = npmath::linspace(0.0, 1.0, 17);
    let mut th: Vec<f64> = vec![0.0];
    let mut prev = 0.0;
    let mut sgn = if rng.random() < 0.5 { 1.0 } else { -1.0 };
    let (mut x_est, lim) = (0.0, length_x * 4.0 + 60.0);
    let (r8, rmax) = (pyfloat::radians(8.0), pyfloat::radians(omega_max));
    while x_est < lim {
        let [lo, ll] = multivariate_normal(rng, g.mu, g.cov)?;
        let w = pyfloat::min(pyfloat::max(lo.exp(), r8), rmax) * sgn;
        let l = pyfloat::min(pyfloat::max(ll.exp(), 4.0 * step), 30.0);
        let m = pyfloat::round(l / step).max(2) as usize;
        let u: Vec<f64> = (1..=m).map(|i| i as f64 / m as f64).collect();
        for v in npmath::interp(&u, &u17, &g.profile) {
            th.push(prev + (w - prev) * v);
        }
        prev = w;
        sgn = -sgn;
        x_est += l;
    }
    let mut xy: Vec<Pt> = Vec::with_capacity(th.len() + 1);
    xy.push((0.0, 0.0));
    let (mut cx, mut cy) = (0.0, 0.0);
    for (i, &t) in th.iter().enumerate() {
        let (dx, dy) = (pyfloat::cos(t) * step, pyfloat::sin(t) * step);
        cx = if i == 0 { dx } else { cx + dx };
        cy = if i == 0 { dy } else { cy + dy };
        xy.push((cx, cy));
    }
    Ok(detrend_cut(xy, 3.0 * g.axis_mm / step, length_x, 2))
}

/// The tail shared by `gen_meander` and `hand_gen`: y detrended about a Gaussian axis, cut to start at
/// an axis crossing (the `which`-th, or the last there is), x from 0, cut at length_x.
fn detrend_cut(mut xy: Vec<Pt>, sigma: f64, length_x: f64, which: usize) -> Vec<Pt> {
    let ys: Vec<f64> = xy.iter().map(|p| p.1).collect();
    let sm = scipy::gaussian_filter1d(&ys, sigma, scipy::Mode::Nearest);
    for (p, s) in xy.iter_mut().zip(&sm) {
        p.1 -= s;
    }
    finish_cut(xy, length_x, which)
}

fn finish_cut(xy: Vec<Pt>, length_x: f64, which: usize) -> Vec<Pt> {
    let ys: Vec<f64> = xy.iter().map(|p| p.1).collect();
    let zc = zero_crossings(&ys);
    let a = if zc.is_empty() { 0 } else { zc[which.min(zc.len() - 1)] + 1 };
    let x0 = xy[a].0;
    let mut out: Vec<Pt> = xy[a..].iter().map(|p| (p.0 - x0, p.1 - 0.0)).collect();
    out[0].1 = 0.0;
    match out.iter().position(|p| p.0 >= length_x) {
        Some(k) => out[..=k].to_vec(),
        None => out,
    }
}

fn bends(xy: &[Pt]) -> Vec<(usize, usize)> {
    let ys: Vec<f64> = xy.iter().map(|p| p.1).collect();
    let mut cuts = vec![0usize];
    cuts.extend(zero_crossings(&ys).into_iter().map(|z| z + 1));
    cuts.push(xy.len() - 1);
    let mut out = Vec::new();
    let mut a = 0;
    for &c in &cuts[1..] {
        if c as i64 - a as i64 >= 3 {
            out.push((a, c));
            a = c;
        }
    }
    out
}

/// found_play's `hand_gen`: a caught hand, `gen(rng, length_mm)` -> valley-frame xy.
#[derive(Clone)]
pub struct HandGen {
    pub(crate) g: Arc<Grammar>,
    pub(crate) r_mm: f64,
    pub(crate) step: f64,
    pub(crate) pull: f64,
    pub(crate) axis_mm: f64,
    pub(crate) amp_max: f64,
}

impl HandGen {
    fn gen(&self, rng: &mut Rng, length_mm: f64) -> Vec<Pt> {
        let mut toks: Vec<Tok> = Vec::new();
        let need = (length_mm * 2.5 + 40.0) / pyfloat::max(self.r_mm, 1e-6);
        let mut guard = 0;
        let ls: Vec<f64> = if self.g.stroke_lengths.is_empty() { vec![0.1] } else { self.g.stroke_lengths.clone() };
        while stroke_length(&toks) < need && guard < 200 {
            guard += 1;
            let l = pyfloat::max(ls[rng.integers(ls.len() as u64) as usize], 1e-3);
            let mut t = generate_tokens_fit(&self.g, rng, l, 0.9, 0.5);
            if !toks.is_empty() && !t.is_empty() && t[0].kind == Kind::Corner {
                t.remove(0);
            }
            toks.extend(t);
        }
        let (mut th, mut x, mut y) = (0.0, 0.0, 0.0);
        let mut pts = vec![(0.0, 0.0)];
        for t in &toks {
            if t.kind == Kind::Corner {
                th += t.a;
                continue;
            }
            let lmm = t.a * self.r_mm;
            let n = ((lmm / self.step).ceil() as i64).max(1);
            let h = lmm / n as f64;
            for i in 0..n {
                let f = (i as f64 + 0.5) / n as f64;
                let k = (t.k0 + (t.k1 - t.k0) * f) / self.r_mm;
                th += h * (k - self.pull * pyfloat::sin(th));
                x += h * pyfloat::cos(th);
                y += h * pyfloat::sin(th);
                pts.push((x, y));
            }
        }
        let ys: Vec<f64> = pts.iter().map(|p| p.1).collect();
        let sm = scipy::gaussian_filter1d(&ys, 3.0 * self.axis_mm / self.step, scipy::Mode::Nearest);
        for (p, s) in pts.iter_mut().zip(&sm) {
            p.1 -= s;
        }
        let amp = pts.iter().fold(f64::NEG_INFINITY, |a, p| if p.1.abs() > a { p.1.abs() } else { a });
        if amp > self.amp_max {
            let f = self.amp_max / amp;
            for p in pts.iter_mut() {
                p.1 *= f;
            }
        }
        finish_cut(pts, length_mm, 0)
    }
}

// ---------------------------------------------------------------------------
// contagion: the walk
// ---------------------------------------------------------------------------

pub(crate) enum Gram {
    River(RiverG),
    Hand(HandGen),
    /// the chart's ruling (`chart_grammar`): ruled runs and ticks, never whole bends
    Plate(PlateG),
}

impl Gram {
    fn code(&self) -> f64 {
        match self { Gram::River(_) => RIVER, Gram::Hand(_) => HAND_CODE, Gram::Plate(_) => RULE }
    }

    fn ride_code(&self) -> f64 {
        match self { Gram::River(_) => RIDE_RIVER, Gram::Hand(_) => HAND_RIDE, Gram::Plate(_) => RIDE_PLATE }
    }
}

/// `contagion.plate_grammar` + `found_play.chart_grammar` (the keys the walk and the needles read).
#[derive(Clone, Debug)]
pub(crate) struct PlateG {
    pub(crate) angle_deg: f64,
    pub(crate) rule_mm: f64,
    pub(crate) tick_mm: f64,
    pub(crate) needle_mm: Option<Vec<f64>>,
    pub(crate) needle_base_mm: Option<f64>,
    pub(crate) pitch_mm: f64,
}

/// Python's float `%`.
fn pymod(a: f64, b: f64) -> f64 {
    pyfloat::divmod(a, b).1
}

fn clipf(x: f64, lo: f64, hi: f64) -> f64 {
    if x < lo { lo } else if x > hi { hi } else { x }
}

/// `chart_grammar(rows, step=0.2)` (its `plate_grammar(rows)` without labels).
pub(crate) fn chart_grammar(rows: &[Vec<Pt>]) -> Result<PlateG, String> {
    let (mut ang, mut lens) = (Vec::new(), Vec::new());
    for l in rows {
        let d = sub(l[l.len() - 1], l[0]);
        let ll = norm(d);
        if ll > 3.0 {
            ang.push(pymod(pyfloat::degrees(d.1.atan2(d.0)), 180.0));
            lens.push(ll);
        }
    }
    if ang.is_empty() {
        return Err("contagion: no plate rules to measure".into());
    }
    let a = npmath::median(&ang.iter().map(|&x| pymod(x + 90.0, 180.0) - 90.0).collect::<Vec<_>>());
    let angle_deg = pyfloat::round_ndigits(a, 2);
    let rule_mm = pyfloat::round_ndigits(npmath::median(&lens), 1);
    let mut g = PlateG { angle_deg, rule_mm, tick_mm: 1.7, needle_mm: None, needle_base_mm: None, pitch_mm: 12.0 };
    let ar = pyfloat::radians(angle_deg);
    let (mut hs, mut widths, mut gaps): (Vec<f64>, Vec<f64>, Vec<f64>) = (Vec::new(), Vec::new(), Vec::new());
    for l in rows {
        let q = rotate(&resample(l, 0.2), (0.0, 0.0), -pyfloat::degrees(ar));
        let med = npmath::median(&q.iter().map(|z| z.1).collect::<Vec<_>>());
        let dev: Vec<f64> = q.iter().map(|z| z.1 - med).collect();
        let big: Vec<bool> = dev.iter().map(|d| d.abs() > 1.0).collect();
        let mut xs: Vec<f64> = Vec::new();
        let mut a0 = 0;
        for t in 1..=q.len() {
            if t == q.len() || big[t] != big[t - 1] {
                if t > a0 && big[a0] {
                    let mut k = a0;
                    for u in a0 + 1..t {
                        if dev[u].abs() > dev[k].abs() {
                            k = u;
                        }
                    }
                    hs.push(dev[k]);
                    widths.push((q[t - 1].0 - q[a0].0).abs());
                    xs.push(q[k].0);
                }
                a0 = t;
            }
        }
        xs.sort_by(f64::total_cmp);
        gaps.extend(xs.windows(2).map(|w| w[1] - w[0]));
    }
    if !hs.is_empty() {
        g.tick_mm = pyfloat::round_ndigits(clipf(npmath::median(&hs.iter().map(|h| h.abs()).collect::<Vec<_>>()), 1.5, 9.0), 2);
        let mut nm = Vec::new();
        for side in [-1.0, 1.0] {
            let sel: Vec<f64> = hs.iter().filter(|&&h| h * side > 0.0).map(|h| h.abs()).collect();
            if !sel.is_empty() {
                nm.push(pyfloat::round_ndigits(clipf(npmath::median(&sel), 1.5, 9.0) * side, 2));
            }
        }
        g.needle_mm = Some(nm);
        g.needle_base_mm = Some(pyfloat::round_ndigits(clipf(npmath::median(&widths), 0.3, 1.0), 2));
    }
    if !gaps.is_empty() {
        g.pitch_mm = pyfloat::round_ndigits(clipf(npmath::median(&gaps), 4.0, 60.0), 2);
    }
    Ok(g)
}

/// `chart_needles(points, codes, g)`: the walk's out-and-back ticks as narrow, signed needles.
pub(crate) fn chart_needles(points: &[Pt], codes: &[f64], g: &PlateG) -> Vec<Pt> {
    let mut p = points.to_vec();
    let sides = g.needle_mm.clone().unwrap_or_else(|| vec![-g.tick_mm, g.tick_mm]);
    let starts: Vec<usize> = (1..codes.len()).filter(|&i| codes[i] == TICK && codes[i - 1] != TICK).collect();
    for (n, &i) in starts.iter().enumerate() {
        if i < 2 || i + 2 >= p.len() || codes[i + 1] != TICK {
            continue;
        }
        let base = ((p[i - 1].0 + p[i + 1].0) / 2.0, (p[i - 1].1 + p[i + 1].1) / 2.0);
        if norm(sub(p[i - 1], p[i + 1])) > 1e-6 {
            continue;
        }
        let mut t = sub(p[i + 2], p[i - 2]);
        let tl = pyfloat::max(norm(t), 1e-9);
        t = (t.0 / tl, t.1 / tl);
        let half = pyfloat::min(pyfloat::min(g.needle_base_mm.unwrap_or(0.6) / 2.0, 0.8 * norm(sub(base, p[i - 2]))),
                                0.8 * norm(sub(p[i + 2], base)));
        p[i - 1] = (base.0 - t.0 * half, base.1 - t.1 * half);
        p[i + 1] = (base.0 + t.0 * half, base.1 + t.1 * half);
        let sd = sides[n % sides.len()];
        p[i] = (base.0 + sd * -t.1, base.1 + sd * t.0);
    }
    p
}

pub(crate) struct Regime<'a> {
    pub(crate) name: String,
    pub(crate) ground: &'a Ground,
    pub(crate) gram: &'a Gram,
    pub(crate) full: f64,
    pub(crate) decay: f64,
    /// per ground line, `turning(l, step, listen_win)`
    pub(crate) kf: &'a [Vec<f64>],
}

struct Infection {
    reg: usize,
    linger: f64,
    on: f64,
    full: f64,
    decay: f64,
    step: f64,
    xy: Option<Vec<Pt>>,
    bends: Vec<(usize, usize)>,
    /// meta "contact": `np.round(p, 2)` where the carrier met the regime (catch's event `at`)
    contact: Pt,
}

fn smooth01(u: f64) -> f64 {
    let u = pyfloat::min(pyfloat::max(u, 0.0), 1.0);
    u * u * (3.0 - 2.0 * u)
}

impl Infection {
    fn strength(&self, i: f64) -> f64 {
        self.strength_tail(i, 1.0)
    }

    fn strength_tail(&self, i: f64, tail: f64) -> f64 {
        let s = (i - self.on) * self.step;
        if s < 0.0 {
            return 0.0;
        }
        if s < self.full {
            return 1.0;
        }
        1.0 - smooth01((s - self.full) / pyfloat::max(self.decay * tail, 1e-6))
    }

    fn end(&self) -> f64 {
        self.on + (self.full + self.decay * pyfloat::max(self.linger, 1.0)) / self.step
    }
}

struct Carrier {
    p: Vec<Pt>,
    t: Vec<Pt>,
    n: Vec<Pt>,
    step: f64,
}

impl Carrier {
    fn new(p: Vec<Pt>, step: f64) -> Carrier {
        let t = tangents(&p, (pyfloat::round(3.0 / step)).max(2) as usize);
        let n = t.iter().map(|q| (-q.1, q.0)).collect();
        Carrier { p, t, n, step }
    }

    fn at(&self, fi: f64) -> (Pt, Pt) {
        let last = (self.p.len() - 1) as f64;
        let fi = if fi > 0.0 { fi } else { 0.0 };
        let fi = if fi < last { fi } else { last };
        let i0 = fi.floor() as usize;
        let i1 = (i0 + 1).min(self.p.len() - 1);
        let w = fi - i0 as f64;
        let pp = (self.p[i0].0 * (1.0 - w) + self.p[i1].0 * w, self.p[i0].1 * (1.0 - w) + self.p[i1].1 * w);
        let nn = (self.n[i0].0 * (1.0 - w) + self.n[i1].0 * w, self.n[i0].1 * (1.0 - w) + self.n[i1].1 * w);
        let l = (nn.0 * nn.0 + nn.1 * nn.1).sqrt();
        let l = if l > 1e-9 || l.is_nan() { l } else { 1e-9 };
        (pp, (nn.0 / l, nn.1 / l))
    }

    fn map(&self, i0: f64, xy: &[Pt]) -> Vec<Pt> {
        xy.iter().map(|q| {
            let (pp, nn) = self.at(i0 + q.0 / self.step);
            (pp.0 + nn.0 * q.1, pp.1 + nn.1 * q.1)
        }).collect()
    }
}

/// contagion's `_cat`: pieces end to end, a repeated junction point dropped.
fn cat(pieces: Vec<(Vec<Pt>, Vec<f64>)>) -> (Vec<Pt>, Vec<f64>) {
    let (mut p_out, mut c_out): (Vec<Pt>, Vec<f64>) = (Vec::new(), Vec::new());
    let mut any = false;
    for (mut p, mut c) in pieces {
        if p.is_empty() {
            continue;
        }
        if any && norm(sub(*p_out.last().unwrap(), p[0])) < 1e-9 {
            p.remove(0);
            c.remove(0);
        }
        if !p.is_empty() {
            p_out.extend(p);
            c_out.extend(c);
            any = true;
        }
    }
    (p_out, c_out)
}

/// contagion's `_join`: found ground's tangent join carrying per-point codes.
fn join_codes(pieces: Vec<(Vec<Pt>, Vec<f64>)>, ramp: f64, step: f64) -> (Vec<Pt>, Vec<f64>) {
    let pieces: Vec<(Vec<Pt>, Vec<f64>)> = pieces.into_iter().filter(|(p, _)| p.len() >= 2).collect();
    if pieces.is_empty() {
        return (Vec::new(), Vec::new());
    }
    let k = pyfloat::round(ramp / step).max(0) as usize;
    let np_ = pieces.len();
    let mut tr: Vec<(Vec<Pt>, Vec<f64>)> = Vec::new();
    for (i, (p, c)) in pieces.into_iter().enumerate() {
        let mut a = if i > 0 { k as i64 } else { 0 };
        let mut b = p.len() as i64 - if i < np_ - 1 { k as i64 } else { 0 };
        if b - a < 2 {
            let m = (p.len() / 2) as i64;
            a = (m - 1).max(0);
            b = (m + 1).min(p.len() as i64);
        }
        let (a, b) = (a.clamp(0, p.len() as i64) as usize, b.clamp(0, p.len() as i64) as usize);
        let b = b.max(a);
        tr.push((p[a..b].to_vec(), c[a..b].to_vec()));
    }
    let (mut pts, mut cs) = (tr[0].0.clone(), tr[0].1.clone());
    for w in 0..tr.len() - 1 {
        let (pa, pb) = (&tr[w].0, &tr[w + 1].0);
        let br = bridge(pa[pa.len() - 1], *tangents(pa, 3).last().unwrap(), pb[0], tangents(pb, 3)[0], step);
        cs.extend(std::iter::repeat_n(OWN, br.len()));
        pts.extend(br);
        pts.extend(pb.iter().copied());
        cs.extend(tr[w + 1].1.iter().copied());
    }
    (pts, cs)
}

pub(crate) struct WalkQ {
    pub(crate) step: f64,
    pub(crate) capture: f64,
    pub(crate) align: f64,
    pub(crate) ride: f64,
    pub(crate) ride_sd: f64,
    pub(crate) min_ride: f64,
    pub(crate) ride_gap: f64,
    pub(crate) return_mm: f64,
    pub(crate) ramp: f64,
    pub(crate) max_offset: f64,
    pub(crate) catches: i64,
    pub(crate) own_mm: f64,
    pub(crate) immune_mm: f64,
    pub(crate) omega_max: f64,
    pub(crate) tick_linger: f64,
    pub(crate) rule_tol: f64,
    pub(crate) snap: f64,
    pub(crate) tick_pitch: f64,
    pub(crate) rule_shared: f64,
}

/// An infection as found_play's log keeps it (`play["infections"]`).
pub struct Caught {
    pub line: usize,
    pub caught: String,
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn contagion_walk(m_in: &[Pt], regs: &[Regime], rng: &mut Rng, q: &WalkQ,
                  gate: &dyn Fn(usize, usize, usize, usize, f64) -> bool) -> Result<(Vec<Pt>, Vec<f64>, Vec<(usize, Pt)>), String> {
    let step = q.step;
    let m = resample(m_in, step);
    let tm = tangents(&m, ((2.0 / step) as i64).max(2) as usize);
    let n = m.len();
    // listening windows (listen 1e6, ignore 0)
    let s_tot = (n as f64 - 1.0) * step;
    let mut windows: Vec<(f64, f64, bool)> = Vec::new();
    let mut s = 0.0;
    let mut listen_mode = rng.random() >= 0.5;
    while s < s_tot {
        let l = pyfloat::max(lognorm(rng, if listen_mode { 1e6 } else { 0.0 }, q.ride_sd), step);
        windows.push((s, s + l, listen_mode));
        s += l;
        listen_mode = !listen_mode;
    }
    let listening = |ii: usize| -> bool {
        let si = ii as f64 * step;
        windows.iter().any(|&(a, b, lm)| a <= si && si < b && lm)
    };
    let mut dd = vec![(0.0, 0.0); n];
    let mut visited = vec![false; n];
    // (index where the carrier stops, index where it resumes, seg, regime)
    let mut rides: Vec<(usize, usize, Vec<Pt>, usize)> = Vec::new();
    let mut infections: Vec<Infection> = Vec::new();
    let (mut d0, mut i_leave) = ((0.0, 0.0), 0usize);
    let (mut i, mut cool, mut n_contacts) = (0usize, 0i64, 0i64);
    let mut last_end: Vec<f64> = vec![-1e9; regs.len()];
    let disp = |ii: usize, d0: Pt, i_leave: usize| -> Pt {
        if d0.0 == 0.0 && d0.1 == 0.0 {
            return (0.0, 0.0);
        }
        let u = (ii as f64 - i_leave as f64) * step / pyfloat::max(q.return_mm, 1e-6);
        if u >= 1.0 {
            (0.0, 0.0)
        } else {
            let f = 1.0 - (3.0 * u * u - 2.0 * pyfloat::pow(u, 3.0));
            (d0.0 * f, d0.1 * f)
        }
    };
    while i < n {
        dd[i] = disp(i, d0, i_leave);
        visited[i] = true;
        let p = add(m[i], dd[i]);
        if cool > 0 {
            cool -= 1;
        } else if n_contacts < q.catches && listening(i) {
            let mut best: Option<(f64, usize, usize, usize, i64)> = None;
            for (ri, rg) in regs.iter().enumerate() {
                if rg.ground.is_empty() {
                    continue;
                }
                let act = infections.iter().any(|f| f.reg == ri && f.end() > i as f64);
                if act || (i as f64 - last_end[ri]) * step < q.immune_mm {
                    continue;
                }
                for k in rg.ground.near(p, q.capture) {
                    let (j, ii) = rg.ground.ids[k];
                    let c = dot(rg.ground.tan[j][ii], tm[i]);
                    if c.abs() < q.align {
                        continue;
                    }
                    if !gate(i, ri, j, ii, c) {
                        continue;
                    }
                    let dist = norm(sub(rg.ground.pts[k], p));
                    let sc = dist - 2.0 * c.abs();
                    if best.as_ref().is_none_or(|b| sc < b.0) {
                        best = Some((sc, ri, j, ii, if c > 0.0 { 1 } else { -1 }));
                    }
                }
            }
            if let Some((_, ri, j, i0, direc)) = best {
                let g = regs[ri].ground;
                let avail = if direc > 0 { g.lines[j].len() - 1 - i0 } else { i0 };
                let l = pyfloat::min(lognorm(rng, q.ride, q.ride_sd), avail as f64 * step);
                let mut seg: Option<Vec<Pt>> = if l >= q.min_ride {
                    let line = &g.lines[j];
                    let nn = pyfloat::round(l / step).max(0) as usize;
                    Some(if direc > 0 { line[i0..(i0 + nn + 1).min(line.len())].to_vec() }
                         else { line[i0.saturating_sub(nn)..=i0].iter().rev().copied().collect() })
                } else {
                    None
                };
                if let Some(sg) = &seg {
                    if sg.len() >= 3 {
                        let ok: Vec<usize> = (0..sg.len()).filter(|&t| {
                            let mj = m[(i + t).min(n - 1)];
                            let (dx, dy) = (sg[t].0 - mj.0, sg[t].1 - mj.1);
                            (dx * dx + dy * dy).sqrt() <= q.max_offset
                        }).collect();
                        seg = Some(match ok.last() { Some(&e) => sg[..=e].to_vec(), None => Vec::new() });
                    }
                }
                if let Some(mut sg) = seg {
                    if sg.len() >= ((q.min_ride / step) as i64).max(3) as usize {
                        if q.ride_gap > 0.0 {
                            let t = tangents(&sg, 3);
                            let side = if dot(sub(p, sg[0]), (-t[0].1, t[0].0)) >= 0.0 { 1.0 } else { -1.0 };
                            let gp = side * q.ride_gap;
                            sg = sg.iter().zip(&t).map(|(z, tt)| (z.0 + gp * -tt.1, z.1 + gp * tt.0)).collect();
                        }
                        let i_new = (i + sg.len()).min(n - 1);
                        d0 = sub(sg[sg.len() - 1], m[i_new]);
                        i_leave = i_new;
                        rides.push((i, i_new, sg, ri));
                        let fl = lognorm(rng, regs[ri].full, q.ride_sd);
                        let dc = lognorm(rng, regs[ri].decay, q.ride_sd);
                        let linger = if matches!(regs[ri].gram, Gram::Plate(_)) { q.tick_linger } else { 1.0 };
                        let r2 = |x: f64| (x * 100.0).round_ties_even() / 100.0;
                        let f = Infection { reg: ri, linger, on: i_new as f64, full: fl, decay: dc, step, xy: None, bends: Vec::new(),
                                            contact: (r2(p.0), r2(p.1)) };
                        n_contacts += 1;
                        last_end[ri] = f.end();
                        infections.push(f);
                        i = i_new;
                        cool = pyfloat::round(pyfloat::max(2.0 * q.ramp, 4.0) / step);
                        continue;
                    }
                }
            }
        }
        i += 1;
    }
    let c = Carrier::new(m.iter().zip(&dd).map(|(a, b)| add(*a, *b)).collect(), step);
    for f in infections.iter_mut() {
        let len = (f.end() - f.on) * step + 5.0;
        let xy = match regs[f.reg].gram {
            Gram::River(g) => gen_meander(rng, g, len, q.omega_max)?,
            Gram::Hand(h) => h.gen(rng, len),
            Gram::Plate(_) => continue,
        };
        f.bends = bends(&xy);
        f.xy = Some(xy);
    }
    // phase B: the carrier segments between rides, element by element
    let pl: Option<&PlateG> = regs.iter().find_map(|r| match r.gram { Gram::Plate(g) if r.name == "plate" => Some(g), _ => None });
    let a_pl = pyfloat::radians(pl.map(|g| g.angle_deg).unwrap_or(0.0));
    let axes: Vec<Pt> = (0..4).map(|k| {
        let t = a_pl + k as f64 * PI / 2.0;
        (pyfloat::cos(t), pyfloat::sin(t))
    }).collect();
    let tick_mm = pl.map(|g| g.tick_mm).unwrap_or(1.7);
    let rule_mm = pl.map(|g| g.rule_mm).unwrap_or(28.0);
    let tick_pitch = q.tick_pitch;
    let own_piece = |rng: &mut Rng, i0: f64, i1: f64, tick_w: f64| -> (Vec<Pt>, Vec<f64>) {
        let i1 = pyfloat::min(i1, (c.p.len() - 1) as f64);
        let mut qv = vec![c.at(i0).0];
        let (a, b) = (i0.floor() as i64 + 1, i1.ceil() as i64);
        for k in a..b {
            qv.push(c.p[k as usize]);
        }
        qv.push(c.at(i1).0);
        let nq = qv.len();
        if tick_w <= 1e-3 || nq < 3 {
            return (qv, vec![OWN; nq]);
        }
        let i0 = i0 as usize;
        let pitch = tick_pitch / pyfloat::max(tick_w, 0.15);
        let (mut out, mut oc) = (vec![qv[0]], vec![OWN]);
        let mut acc = rng.uniform(0.0, pitch);
        for k in 1..nq {
            acc += norm(sub(qv[k], qv[k - 1]));
            out.push(qv[k]);
            oc.push(OWN);
            if acc >= pitch && rng.random() < tick_w {
                acc = 0.0;
                let nn = c.n[(i0 + k).min(c.n.len() - 1)];
                out.push((qv[k].0 + nn.0 * tick_mm, qv[k].1 + nn.1 * tick_mm));
                out.push(qv[k]);
                oc.push(TICK);
                oc.push(TICK);
            } else if acc >= pitch {
                acc = 0.0;
            }
        }
        (out, oc)
    };
    let rule_piece = |rng: &mut Rng, i0: f64, i1: f64, tick_w: f64| -> (Vec<Pt>, Vec<f64>) {
        let (a, b) = (c.at(i0).0, c.at(i1).0);
        let d = sub(b, a);
        let l = norm(d);
        let u = (d.0 / pyfloat::max(l, 1e-9), d.1 / pyfloat::max(l, 1e-9));
        let mut best = 0;
        for k in 1..4 {
            if dot(axes[k], u) > dot(axes[best], u) {
                best = k;
            }
        }
        let ax = axes[best];
        let dv = pyfloat::degrees(pyfloat::min(pyfloat::max(dot(ax, u), -1.0), 1.0).acos());
        let run = dot(d, ax);
        let corner = (a.0 + ax.0 * run, a.1 + ax.1 * run);
        let lead = norm(sub(b, corner));
        let pts: Vec<Pt> = if dv <= q.snap && 2.0 <= lead && lead <= 0.3 * run {
            if norm(sub(b, corner)) > 0.3 { vec![a, corner, b] } else { vec![a, b] }
        } else {
            vec![a, b]
        };
        let pts = resample(&pts, step);
        let (mut out, mut oc) = (vec![pts[0]], vec![RULE]);
        let mut acc = rng.uniform(0.3, 0.8) * tick_pitch;
        for k in 1..pts.len() {
            let sg = sub(pts[k], pts[k - 1]);
            let sl = norm(sg);
            acc += sl;
            out.push(pts[k]);
            oc.push(RULE);
            if acc >= tick_pitch && k + 2 < pts.len() && rng.random() < tick_w {
                acc = 0.0;
                let tt = (sg.0 / pyfloat::max(sl, 1e-9), sg.1 / pyfloat::max(sl, 1e-9));
                let tn = (tt.1, -tt.0);
                out.push((pts[k].0 + tn.0 * tick_mm, pts[k].1 + tn.1 * tick_mm));
                out.push(pts[k]);
                oc.push(TICK);
                oc.push(TICK);
            }
        }
        (out, oc)
    };
    let rule_len = |rng: &mut Rng, i0: f64, i_max: f64| -> f64 {
        let want = lognorm(rng, rule_mm, 0.45);
        let mut k1 = pyfloat::min(i0 + want / step, i_max) as i64;
        let i0i = i0 as i64;
        while (k1 as f64) > i0 + 2.0 {
            let qv = &c.p[i0i as usize..=k1 as usize];
            let d = sub(qv[qv.len() - 1], qv[0]);
            let l = norm(d);
            if l > 1e-6 {
                let nn = [-d.1 / l, d.0 / l];
                let rel: Vec<f64> = qv.iter().flat_map(|z| [z.0 - qv[0].0, z.1 - qv[0].1]).collect();
                let pr = accel::matvec(&rel, qv.len(), 2, &nn);
                if pr.iter().fold(f64::NEG_INFINITY, |m, v| if v.abs() > m || v.is_nan() { v.abs() } else { m }) <= q.rule_tol {
                    return k1 as f64;
                }
            }
            k1 -= ((1.0 / step) as i64).max(1);
        }
        i0i as f64
    };
    let mut segs: Vec<(usize, usize)> = Vec::new();
    let mut k = 0;
    while k < n {
        if !visited[k] {
            k += 1;
            continue;
        }
        let k0 = k;
        while k < n && visited[k] {
            k += 1;
        }
        segs.push((k0, k - 1));
    }
    let ride_at: BTreeMap<usize, usize> = rides.iter().enumerate().map(|(ri, r)| (r.0, ri)).collect();
    let mut top: Vec<(Vec<Pt>, Vec<f64>)> = Vec::new();
    for &(a, b) in &segs {
        let bf = b as f64;
        let mut pieces: Vec<(Vec<Pt>, Vec<f64>)> = Vec::new();
        let mut i = a as f64;
        while i < bf - 1.0 {
            let act: Vec<usize> = (0..infections.len()).filter(|&fi| infections[fi].on <= i && i < infections[fi].end()).collect();
            let sr: Vec<f64> = act.iter().map(|&fi| infections[fi].strength(i)).collect();
            let srmax = sr.iter().copied().fold(None, |m: Option<f64>, v| Some(match m { None => v, Some(x) => if v > x { v } else { x } }));
            let tick_w = act.iter().map(|&fi| {
                let f = &infections[fi];
                if matches!(regs[f.reg].gram, Gram::Plate(_)) { f.strength_tail(i, f.linger) } else { 0.0 }
            }).fold(0.0, |m: f64, v| if v > m { v } else { m });
            if act.is_empty() || srmax.unwrap() <= 1e-3 {
                let mut nxt = bf;
                let mut first = true;
                for f in &infections {
                    if f.on > i && (first || f.on < nxt) {
                        nxt = f.on;
                        first = false;
                    }
                }
                if !first && bf < nxt {
                    nxt = bf;
                }
                let l = lognorm(rng, q.own_mm, 0.5) / step;
                let mut i1 = pyfloat::min(if act.is_empty() || tick_w <= 1e-3 { nxt } else { i + l }, bf);
                if i1 <= i {
                    i1 = pyfloat::min(i + l, bf);
                }
                pieces.push(own_piece(rng, i, i1, tick_w));
                i = pyfloat::max(i1, i + 1.0);
                continue;
            }
            let srmax = srmax.unwrap();
            let mut w = vec![pyfloat::max(1.0 - srmax, 0.0)];
            w.extend(sr.iter().copied());
            let ws = npmath::sum(&w);
            // opts: 0 = own, 1.. = act
            let pick = if ws > 0.0 {
                let p: Vec<f64> = w.iter().map(|v| v / ws).collect();
                rng.choice_p(&p)
            } else {
                0
            };
            let pick_f = if pick == 0 { None } else { Some(act[pick - 1]) };
            let rivers: Vec<usize> = act.iter().copied().filter(|&fi| infections[fi].xy.is_some()).collect();
            let bent = pick_f.is_some_and(|fi| infections[fi].xy.is_some());
            if bent || (pick == 0 && !rivers.is_empty() && act.len() == 1) {
                let fi = if bent { pick_f.unwrap() } else { rivers[0] };
                let f = &infections[fi];
                let xy = f.xy.as_ref().unwrap();
                let xi = (i - f.on) * step;
                let nb = f.bends.iter().find(|(b0, _)| xy[*b0].0 >= xi - 1e-6)
                    .map(|&(b0, b1)| (b0, b1, f.on + xy[b0].0 / step, f.on + xy[b1].0 / step));
                if let Some((b0, b1, s0, s1)) = nb.filter(|nb| nb.3 <= bf) {
                    let amp = xy[b0..=b1].iter().fold(f64::NEG_INFINITY, |a, p| if p.1.abs() > a { p.1.abs() } else { a });
                    let pad = 0.5 * (s1 - s0);
                    let ka = pyfloat::max(s0 - pad, 0.0) as usize;
                    let kb = pyfloat::min(s1 + pad, (c.t.len() - 1) as f64) as usize;
                    let curv = if kb as i64 - ka as i64 > 2 {
                        let hd = npmath::unwrap(&c.t[ka..=kb].iter().map(|t| t.1.atan2(t.0)).collect::<Vec<_>>());
                        npmath::sum(&hd.windows(2).map(|w| (w[1] - w[0]).abs()).collect::<Vec<_>>())
                            / pyfloat::max((kb - ka) as f64 * step, 1e-6)
                    } else {
                        0.0
                    };
                    let tight = curv * amp > 0.35;
                    if bent && !tight {
                        if s0 > i + 0.5 {
                            pieces.push(own_piece(rng, i, s0, tick_w));
                        }
                        let mut qv = c.map(f.on, &xy[b0..=b1]);
                        let nq = qv.len();
                        qv[0] = c.at(s0).0;
                        qv[nq - 1] = c.at(s1).0;
                        pieces.push((qv, vec![regs[f.reg].gram.code(); nq]));
                    } else {
                        pieces.push(own_piece(rng, i, s1, tick_w));
                    }
                    i = pyfloat::max(s1, i + 1.0);
                    continue;
                }
                let l = lognorm(rng, q.own_mm, 0.5) / step;
                let e = pyfloat::min(i + l, bf);
                pieces.push(own_piece(rng, i, e, tick_w));
                i = pyfloat::max(e, i + 1.0);
                continue;
            }
            if pick_f.is_some_and(|fi| regs[infections[fi].reg].name == "plate") {
                let cap = if act.len() == 1 { bf } else { pyfloat::min(bf, i + q.rule_shared / step) };
                let k1 = rule_len(rng, i, cap);
                if (k1 - i) * step >= 6.0 {
                    pieces.push(rule_piece(rng, i, k1, pyfloat::max(tick_w, 0.0)));
                    i = pyfloat::max(k1, i + 1.0);
                    continue;
                }
            }
            let l = lognorm(rng, q.own_mm, 0.5) / step;
            let e = pyfloat::min(i + l, bf);
            pieces.push(own_piece(rng, i, e, tick_w));
            i = pyfloat::max(e, i + 1.0);
        }
        if bf - i > 0.05 {
            pieces.push(own_piece(rng, i, bf, 0.0));
        }
        top.push(cat(pieces));
        if let Some(&ri) = ride_at.get(&b) {
            let r = &rides[ri];
            let rc = regs[r.3].gram.ride_code();
            top.push((r.2.clone(), vec![rc; r.2.len()]));
        }
    }
    let (pts, codes) = join_codes(top, q.ramp, step);
    Ok((pts, codes, infections.iter().map(|f| (f.reg, f.contact)).collect()))
}

// ---------------------------------------------------------------------------
// rules
// ---------------------------------------------------------------------------

/// `rules.turning(p, step, win_mm)`.
pub(crate) fn turning(p: &[Pt], step: f64, win_mm: f64) -> Vec<f64> {
    let n = p.len();
    if n < 3 {
        return vec![0.0; n];
    }
    let t = tangents(p, 2);
    let th = npmath::unwrap(&t.iter().map(|q| q.1.atan2(q.0)).collect::<Vec<_>>());
    let k = pyfloat::round(win_mm / step).max(1) as usize;
    (0..n).map(|i| {
        let (a, b) = (i.saturating_sub(k), (i + k).min(n - 1));
        (th[b] - th[a]).abs() / pyfloat::max((b - a) as f64 * step, 1e-9)
    }).collect()
}

/// `rules._runs(flags)`: (a, b exclusive, value).
pub(crate) fn runs_ab(f: &[bool]) -> Vec<(usize, usize, bool)> {
    let mut out = Vec::new();
    if f.is_empty() {
        return out;
    }
    let mut a = 0;
    for i in 1..f.len() {
        if f[i] != f[i - 1] {
            out.push((a, i, f[a]));
            a = i;
        }
    }
    out.push((a, f.len(), f[a]));
    out
}

pub(crate) fn merge_short(flags: &[bool], k_min: usize) -> Vec<bool> {
    let mut f = flags.to_vec();
    for _ in 0..f.len() {
        let rs: Vec<(usize, usize, bool)> = runs_ab(&f).into_iter()
            .filter(|r| r.1 - r.0 < k_min && !(r.0 == 0 && r.1 == f.len())).collect();
        let Some(&best) = rs.iter().min_by(|x, y| (x.1 - x.0, x.0).cmp(&(y.1 - y.0, y.0))) else { break };
        for v in f[best.0..best.1].iter_mut() {
            *v = !best.2;
        }
    }
    f
}

fn edge_point(p: Pt, frame: [f64; 2], inset: f64) -> (Pt, Pt, f64) {
    let [w, h] = frame;
    let cands = [((inset, p.1), (1.0, 0.0)), ((w - inset, p.1), (-1.0, 0.0)), ((p.0, inset), (0.0, 1.0)), ((p.0, h - inset), (0.0, -1.0))];
    let d = [(p.0 - inset).abs(), (w - inset - p.0).abs(), (p.1 - inset).abs(), (h - inset - p.1).abs()];
    let mut k = 0;
    for i in 1..4 {
        if d[i] < d[k] {
            k = i;
        }
    }
    (cands[k].0, cands[k].1, d[k])
}

pub(crate) fn shift_into(m: &[Pt], want: Pt, lo: Pt, hi: Pt, eps: f64) -> Option<Vec<Pt>> {
    let k = pyfloat::min(1.0, 60.0 / pyfloat::max(norm(want), 1e-9));
    for f in [1.0, 0.7, 0.45, 0.25, 0.0] {
        let mt: Vec<Pt> = m.iter().map(|p| (p.0 + (f * want.0) * k, p.1 + (f * want.1) * k)).collect();
        let (a, b) = bounds_of(&mt);
        if a.0 >= lo.0 - eps && a.1 >= lo.1 - eps && b.0 <= hi.0 + eps && b.1 <= hi.1 + eps {
            return Some(mt);
        }
    }
    None
}

/// `rules.entry(...)`: (pieces, M).
#[allow(clippy::too_many_arguments)]
pub(crate) fn entry(m: Vec<Pt>, g: &Ground, owner: &[usize], rng: &mut Rng, frame: [f64; 2], bx: [f64; 4], step: f64, inset: f64,
         grow_reach: f64, breaks: bool, ride: f64, ride_gap: f64) -> (Vec<(Vec<Pt>, f64)>, Vec<Pt>) {
    let _ = owner;
    let (lo, hi) = ((bx[0], bx[1]), (bx[0] + bx[2], bx[1] + bx[3]));
    let mut m = m;
    if edge_point(m[m.len() - 1], frame, inset).2 < edge_point(m[0], frame, inset).2 {
        m.reverse();
    }
    if breaks && !g.is_empty() {
        let mut best: Option<(f64, usize, bool)> = None;
        for (j, line) in g.lines.iter().enumerate() {
            if ((line.len() - 1) as f64) * step < 30.0 {
                continue;
            }
            for end in [false, true] {
                let e = if end { line[line.len() - 1] } else { line[0] };
                let d = norm(sub(e, m[0]));
                if d <= grow_reach && best.as_ref().is_none_or(|b| d < b.0) {
                    best = Some((d, j, end));
                }
            }
        }
        if let Some((_, j, end)) = best {
            let line = &g.lines[j];
            let k = pyfloat::round(pyfloat::min(ride, (line.len() - 1) as f64 * step) / step).max(0) as usize;
            let mut tail: Vec<Pt> = if end { line[line.len().saturating_sub(k + 1)..].to_vec() }
                                    else { line[..(k + 1).min(line.len())].iter().rev().copied().collect() };
            if ride_gap > 0.0 && tail.len() >= 3 {
                let t = tangents(&tail, 3);
                tail = tail.iter().zip(&t).map(|(z, tt)| (z.0 + ride_gap * -tt.1, z.1 + ride_gap * tt.0)).collect();
            }
            let br = bridge(tail[tail.len() - 1], *tangents(&tail, 3).last().unwrap(), m[0], tangents(&resample(&m, step), 3)[0], step);
            tail.extend(br);
            tail.push(m[0]);
            return (vec![(tail, 1.0)], m);
        }
    }
    let (e, nrm, _) = edge_point(m[0], frame, inset);
    let tng = (-nrm.1, nrm.0);
    let along = dot(sub(m[0], e), tng);
    let sgn = if along >= 0.0 { 1.0 } else { -1.0 };
    let a1 = rng.uniform(9.0, 20.0);
    let b = rng.uniform(4.0, 9.0);
    let a2 = rng.uniform(5.0, 12.0);
    let ts = (tng.0 * sgn, tng.1 * sgn);
    let s1 = (e.0 + nrm.0 * a1, e.1 + nrm.1 * a1);
    let s2 = (s1.0 + ts.0 * b, s1.1 + ts.1 * b);
    let a12 = a1 + a2;
    let s3 = ((e.0 + nrm.0 * a12) + ts.0 * b, (e.1 + nrm.1 * a12) + ts.1 * b);
    let stair = [e, s1, s2, s3];
    let want = sub((s3.0 + nrm.0 * 8.0, s3.1 + nrm.1 * 8.0), m[0]);
    if let Some(mt) = shift_into(&m, want, lo, hi, 0.0) {
        m = mt;
    }
    let mut st: Vec<Pt> = Vec::new();
    for qd in 0..3 {
        let r = resample(&[stair[qd], stair[qd + 1]], step);
        st.extend_from_slice(&r[..r.len() - 1]);
    }
    st.push(s3);
    let br = bridge(s3, nrm, m[0], tangents(&resample(&m, step), 3)[0], step);
    st.extend(br);
    st.push(m[0]);
    (vec![(st, 3.0)], m)
}

fn signed_turn(p: &[Pt]) -> Vec<f64> {
    if p.len() < 3 {
        return vec![0.0; p.len()];
    }
    let th = headings(p);
    let mut out = vec![0.0];
    out.extend(th.windows(2).map(|w| w[1] - w[0]));
    out.push(0.0);
    out
}

fn feature_start(src: &[Pt], i0: usize, step: f64, window_mm: f64, search_mm: f64) -> usize {
    let tr: Vec<f64> = signed_turn(src).iter().map(|v| v.abs()).collect();
    let n = tr.len();
    let w = pyfloat::round(window_mm / step).max(2) as usize;
    if n <= w {
        return 0;
    }
    let mut c = vec![0.0];
    c.extend(npmath::cumsum(&tr));
    let k = pyfloat::round(search_mm / step) as i64;
    let (lo, hi) = ((i0 as i64 - k).max(0), (i0 as i64 + k).min((n - w) as i64));
    if hi < lo {
        return 0;
    }
    let cand: Vec<usize> = (lo..=hi).map(|x| x as usize).collect();
    let tot: Vec<f64> = cand.iter().map(|&x| c[x + w] - c[x]).collect();
    let mx = tot.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    let best: Vec<usize> = (0..tot.len()).filter(|&t| tot[t] >= mx - 1e-9).collect();
    let mut bi = best[0];
    for &t in &best {
        if (cand[t] as i64 - i0 as i64).abs() < (cand[bi] as i64 - i0 as i64).abs() {
            bi = t;
        }
    }
    cand[bi]
}

#[allow(clippy::too_many_arguments)]
fn become_(seg: &[Pt], src: &[Pt], i0: usize, env: &[f64], step: f64, scale: f64, sigma: f64, bounds: [f64; 4]) -> Vec<Pt> {
    let m = seg.len();
    let own = signed_turn(seg);
    let mut kf = signed_turn(src);
    if sigma > 0.0 {
        kf = scipy::gaussian_filter1d(&kf, pyfloat::max(sigma / step / 4.0, 0.5), scipy::Mode::Wrap);
    }
    let sc = pyfloat::max(scale, 1e-6);
    let nk = kf.len().max(1);
    let j: Vec<usize> = (0..m).map(|t| (i0 + (t as f64 / sc) as usize) % nk).collect();
    let [x0, y0, x1, y1] = bounds;
    let mut best: Option<(usize, Vec<Pt>)> = None;
    for sgn in [1.0, -1.0] {
        let turn: Vec<f64> = (0..m).map(|t| (1.0 - env[t]) * own[t] + env[t] * sgn * kf[j[t]] / sc).collect();
        let d0 = if m > 1 { sub(seg[1], seg[0]) } else { (1.0, 0.0) };
        let h0 = d0.1.atan2(d0.0);
        let cs = npmath::cumsum(&turn);
        let h: Vec<f64> = cs.iter().map(|v| h0 + v).collect();
        let mut qv = vec![seg[0]];
        let (mut cx, mut cy) = (0.0, 0.0);
        for (t, &hh) in h[..m - 1].iter().enumerate() {
            let (dx, dy) = (step * pyfloat::cos(hh), step * pyfloat::sin(hh));
            cx = if t == 0 { dx } else { cx + dx };
            cy = if t == 0 { dy } else { cy + dy };
            qv.push((seg[0].0 + cx, seg[0].1 + cy));
        }
        let ok: Vec<bool> = qv.iter().map(|p| p.0 >= x0 && p.0 <= x1 && p.1 >= y0 && p.1 <= y1).collect();
        let k = ok.iter().position(|&b| !b).unwrap_or(m);
        let better = best.as_ref().is_none_or(|b| k > b.0);
        if better {
            best = Some((k, qv));
        }
        if k == m {
            break;
        }
    }
    let (k, qv) = best.unwrap();
    qv[..k.max(2).min(qv.len())].to_vec()
}

/// R2: `exit_motif(...)`; None = unchanged.
#[allow(clippy::too_many_arguments)]
pub(crate) fn exit_motif(pts: &[Pt], tags: &[f64], inside: &[bool], region_of: &[i64], g: &Ground, owner: &[usize], step: f64,
              p: &PlayQ, bounds: [f64; 4]) -> Option<(Vec<Pt>, Vec<f64>, &'static str, Option<i64>)> {
    let n = pts.len();
    let exits: Vec<usize> = (1..n).filter(|&i| inside[i - 1] && !inside[i]).collect();
    let s = arclen(pts);
    let (mut src_line, mut src_idx): (Option<usize>, usize) = (None, 0);
    let mut src_part: Option<i64> = None;
    let mut where_: Option<&str> = None;
    let mut a = 0usize;
    if let Some(&ie) = exits.last() {
        let part = region_of[ie - 1];
        if !g.is_empty() {
            let ks: Vec<usize> = g.near(pts[ie - 1], 25.0).into_iter().filter(|&k| owner[g.ids[k].0] as i64 == part).collect();
            if !ks.is_empty() {
                let mut kb = ks[0];
                let mut bd = norm(sub(g.pts[kb], pts[ie - 1]));
                for &k in &ks[1..] {
                    let d = norm(sub(g.pts[k], pts[ie - 1]));
                    if d < bd {
                        bd = d;
                        kb = k;
                    }
                }
                src_line = Some(g.ids[kb].0);
                src_idx = g.ids[kb].1;
                src_part = Some(part);
            }
        }
        let tail = s[n - 1] - s[ie];
        if tail >= p.lead + 0.5 * p.motif_len {
            a = searchsorted(&s, s[ie] + p.lead);
            where_ = Some("blank");
        }
    }
    if where_.is_none() {
        a = searchsorted(&s, pyfloat::max(s[n - 1] - p.motif_len, 0.0));
        if !inside.iter().any(|&b| b) {
            where_ = Some("own");
        } else {
            let b0 = searchsorted(&s, s[a.min(n - 1)] + p.motif_len).min(n - 1);
            let cnt = (a..=b0).filter(|&t| inside[t]).count();
            let over = cnt as f64 / (b0 + 1 - a) as f64 > 0.5;
            where_ = Some(if over { "over" } else { "blank" });
            if over && !p.breaks {
                return None;
            }
        }
    }
    let b = searchsorted(&s, s[a.min(n - 1)] + p.motif_len).min(n - 1);
    if (b as i64) - (a as i64) < 8 {
        return None;
    }
    let seg = resample(&pts[a..=b], step);
    let m = seg.len();
    let t = tangents(&seg, 3);
    let u = npmath::linspace(0.0, 1.0, m);
    let env: Vec<f64> = u.iter().map(|&x| smooth01(x / 0.55)).collect();
    let new: Vec<Pt> = if where_ != Some("own") && src_line.is_some() {
        let sl = src_line.unwrap();
        let si = feature_start(&g.lines[sl], src_idx, step, p.motif_len / pyfloat::max(p.motif_scale, 1e-6), 40.0);
        become_(&seg, &g.lines[sl], si, &env, step, p.motif_scale, p.sigma, bounds)
    } else {
        (0..m).map(|k| {
            let th = 2.0 * PI * (u[k] * p.motif_len) / p.loops_p;
            let rr = p.loops_r * env[k];
            let (cth, sth) = (pyfloat::cos(th) - 1.0, pyfloat::sin(th));
            let nr = (-t[k].1, t[k].0);
            (seg[k].0 + rr * (cth * t[k].0 + sth * nr.0), seg[k].1 + rr * (cth * t[k].1 + sth * nr.1))
        }).collect()
    };
    let mut out = pts[..a].to_vec();
    let mut ot = tags[..a].to_vec();
    ot.extend(std::iter::repeat_n(5.0, new.len()));
    out.extend(new);
    Some((out, ot, if matches!(where_, Some("blank") | Some("own")) { "fire" } else { "break" }, src_part))
}

/// R5: `densest(...)`: (centre, value, made share) or None.
pub(crate) fn densest(found: &[Vec<Pt>], made: &[Vec<Pt>], frame: [f64; 2], cw: f64, ch: f64, margin: f64) -> Option<(Pt, f64, f64)> {
    let cell = 4.0;
    let [w, h] = frame;
    let (gx, gy) = ((w / cell).ceil() as usize, (h / cell).ceil() as usize);
    let grid = |lines: &[Vec<Pt>]| -> Vec<f64> {
        let mut g = vec![0.0; gx * gy];
        for l in lines {
            if l.len() < 2 {
                continue;
            }
            for wv in l.windows(2) {
                let (dx, dy) = (wv[1].0 - wv[0].0, wv[1].1 - wv[0].1);
                let sl = (dx * dx + dy * dy).sqrt();
                let mid = ((wv[1].0 + wv[0].0) / 2.0, (wv[1].1 + wv[0].1) / 2.0);
                let ix = ((mid.0 / cell) as i64).clamp(0, gx as i64 - 1) as usize;
                let iy = ((mid.1 / cell) as i64).clamp(0, gy as i64 - 1) as usize;
                g[iy * gx + ix] += sl;
            }
        }
        g
    };
    let (gf, gm) = (grid(found), grid(made));
    let tot: Vec<f64> = gf.iter().zip(&gm).map(|(a, b)| (0.0 + a) + b).collect();
    let (kx, ky) = (((cw / cell) as usize).max(1), ((ch / cell) as usize).max(1));
    // S = pad(tot, ((1, 0), (1, 0))).cumsum(0).cumsum(1)
    let (sw, sh) = (gx + 1, gy + 1);
    let mut sm = vec![0.0; sw * sh];
    for y in 1..sh {
        for x in 1..sw {
            sm[y * sw + x] = sm[(y - 1) * sw + x] + tot[(y - 1) * gx + (x - 1)];
        }
    }
    for y in 0..sh {
        for x in 1..sw {
            sm[y * sw + x] += sm[y * sw + x - 1];
        }
    }
    let mg = (margin / cell) as i64;
    let mut best: Option<(f64, usize, usize)> = None;
    for iy in mg..=(gy as i64 - ky as i64 - mg) {
        for ix in mg..=(gx as i64 - kx as i64 - mg) {
            let (iy, ix) = (iy as usize, ix as usize);
            let v = sm[(iy + ky) * sw + ix + kx] - sm[iy * sw + ix + kx] - sm[(iy + ky) * sw + ix] + sm[iy * sw + ix];
            if best.as_ref().is_none_or(|b| v > b.0) {
                best = Some((v, ix, iy));
            }
        }
    }
    let (v, ix, iy) = best?;
    // made[iy:iy+ky, ix:ix+kx].sum(): a strided view, summed as its contiguous copy
    let mut block = Vec::with_capacity(kx * ky);
    for y in iy..iy + ky {
        for x in ix..ix + kx {
            block.push(gm[y * gx + x]);
        }
    }
    let made = npmath::sum(&block);
    Some((((ix as f64 + kx as f64 / 2.0) * cell, (iy as f64 + ky as f64 / 2.0) * cell), v, made / pyfloat::max(v, 1e-9)))
}

// ---------------------------------------------------------------------------
// the arranger
// ---------------------------------------------------------------------------

pub(crate) struct PlayQ {
    pub(crate) lead: f64,
    pub(crate) motif_len: f64,
    pub(crate) motif_scale: f64,
    pub(crate) sigma: f64,
    pub(crate) loops_r: f64,
    pub(crate) loops_p: f64,
    pub(crate) breaks: bool,
}

struct Made {
    pts: Vec<Pt>,
    tags: Vec<f64>,
    bold: Vec<bool>,
    part: usize,
    line: usize,
    hand_gen: Option<HandGen>,
    cut_by: Vec<usize>,
}

/// What found_play hands ccolour beside its marks (`play`): infections and answers.
#[derive(Default)]
pub struct Play {
    pub infections: Vec<Caught>,
    /// (line, the line it answers)
    pub answers: Vec<(usize, usize)>,
}

fn kind_of(p: &Part) -> &'static str {
    match p.voice_spec()["id"].as_str() { Some("oehlen_found_river") => "river", Some("diagram") => "chart", _ => "printed" }
}

/// `found_play(ctx, parts, **params)` (params validated); marks and the play.
pub fn found_play(ctx: &Ctx, parts: &[Part], a: &Map<String, Value>) -> Result<(Vec<Mark>, Play), String> {
    let f = |k: &str| a[k].as_f64().unwrap();
    let i_ = |k: &str| a[k].as_i64().unwrap();
    let bl = |k: &str| a[k].as_bool().unwrap();
    let fl = |k: &str| -> Vec<f64> { a[k].as_array().unwrap().iter().map(|v| v.as_f64().unwrap()).collect() };
    let found_ink = super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == a["found_ink"].as_str().unwrap()).map(|(k, _)| *k)
        .ok_or("found_play: unknown ink")?;
    let made_ink = super::kitfound::FLEXOKI.iter().find(|(k, _)| *k == a["made_ink"].as_str().unwrap()).map(|(k, _)| *k)
        .ok_or("found_play: unknown ink")?;
    let on: Vec<String> = a["rules"].as_str().unwrap().split(',').map(|r| r.trim().to_string()).filter(|r| !r.is_empty()).collect();
    for r in &on {
        if !["R1", "R2", "R3", "R4", "R5"].contains(&r.as_str()) {
            return Err(format!("found_play: unknown rule(s) [{r:?}]"));
        }
    }
    let has = |r: &str| on.iter().any(|x| x == r);
    let [w_, h_] = ctx.frame;
    let breaks = bl("breaks");
    let step = f("step");
    let found = (i_("found").max(0) as usize).min(parts.len());
    let lines_n = (i_("lines").max(1)) as usize;
    let f_parts = &parts[..found];
    let m_parts = &parts[found..(found + lines_n).min(parts.len())];
    let min_stub = f("min_stub");
    let mut play = Play::default();
    // 1. found matter
    let fbv = fl("found_boxes");
    let mut fb: Vec<[f64; 5]> = Vec::new();
    let mut k = 0;
    while fbv.len() >= 5 && k + 4 < fbv.len() {
        fb.push([fbv[k], fbv[k + 1], fbv[k + 2], fbv[k + 3], fbv[k + 4]]);
        k += 5;
    }
    if fb.is_empty() {
        fb.push([0.5, 0.5, 0.9, 0.9, 0.0]);
    }
    // (part, piece, lettering)
    let mut found_lines: Vec<(usize, Vec<Pt>, bool)> = Vec::new();
    let mut kinds: Vec<(usize, &'static str)> = Vec::new();
    for (kk, p) in f_parts.iter().enumerate() {
        let [cx, cy, bw, bh, ang] = fb[kk.min(fb.len() - 1)];
        let (cx, cy, bw, bh) = (cx * w_, cy * h_, bw * w_, bh * h_);
        let rect = super::kitfound::rect_polygon(cx, cy, bw, bh, ang);
        let kd = kind_of(p);
        if kd == "chart" {
            return Err("found_play: chart found matter (the plate grammar) is not ported".into());
        }
        kinds.push((p.index, kd));
        for m in p.run([cx - bw / 2.0, cy - bh / 2.0, bw, bh])? {
            let q = rotate(&m.points, (cx, cy), ang);
            for piece in clip_rect(&q, &rect, min_stub)? {
                let (lo, hi) = bounds_of(&piece);
                let ext = norm(sub(hi, lo));
                found_lines.push((p.index, piece, ext < 5.0));
            }
        }
    }
    let kind_at = |pi: usize| kinds.iter().find(|(q, _)| *q == pi).map(|(_, k)| *k).unwrap_or("printed");
    let ridable: Vec<(usize, Vec<Pt>)> = found_lines.iter().filter(|(_, _, t)| !t).map(|(pi, l, _)| (*pi, l.clone())).collect();
    let g_found = Ground::new(&ridable.iter().map(|(_, l)| l.clone()).collect::<Vec<_>>(), step, 1);
    let owner: Vec<usize> = ridable.iter().filter(|(_, l)| l.len() >= 2 && total(l) > 4.0 * step).map(|(pi, _)| *pi).collect();
    let pads = |r: f64| -> Result<Vec<(usize, Geom)>, String> {
        let mut out = Vec::new();
        for (pi, _) in &kinds {
            let ls: Vec<&Vec<Pt>> = found_lines.iter().filter(|(q, l, t)| q == pi && !t && l.len() >= 2).map(|(_, l, _)| l).collect();
            if !ls.is_empty() {
                let parts: Vec<Geom> = ls.iter().map(|l| Geom::line_string(l)).collect::<Result<_, _>>()?;
                let ml = Geom::multi(crate::geom::poly::MULTILINESTRING, parts)?;
                let mut g = ml.buffer(r, &Buffer { quad_segs: 8, ..Buffer::METHOD })?;
                g.prepare();
                out.push((*pi, g));
            }
        }
        Ok(out)
    };
    let regions = |pp: &[(usize, Geom)], pts: &[Pt]| -> Result<Vec<i64>, String> {
        let mut reg = vec![-1i64; pts.len()];
        for (pi, poly) in pp {
            for (t, &(x, y)) in pts.iter().enumerate() {
                if reg[t] < 0 && poly.contains(&Geom::point(x, y))? {
                    reg[t] = *pi as i64;
                }
            }
        }
        Ok(reg)
    };
    let (r1_pads, r2_pads) = (pads(f("region_pad"))?, pads(f("exit_pad"))?);
    // 2. the regimes
    let river: Vec<Vec<Pt>> = ridable.iter().filter(|(pi, _)| kind_at(*pi) == "river").map(|(_, l)| l.clone()).collect();
    let mut found_regs: Vec<(String, Ground, Gram)> = Vec::new();
    if !river.is_empty() {
        if let Ok(g) = river_grammar(&river, f("river_axis"), f("omega_max")) {
            found_regs.push(("river".into(), Ground::new(&river, step, 1), Gram::River(g)));
        }
    }
    let listen_win = f("listen_win");
    let found_kf: Vec<Vec<Vec<f64>>> = found_regs.iter().map(|(_, g, _)| g.lines.iter().map(|l| turning(l, step, listen_win)).collect()).collect();
    // 3. made lines, in turns; the cover comes between them
    let mbv = fl("made_boxes");
    let mut mb: Vec<[f64; 4]> = Vec::new();
    let mut k = 0;
    while mbv.len() >= 4 && k + 3 < mbv.len() {
        mb.push([mbv[k], mbv[k + 1], mbv[k + 2], mbv[k + 3]]);
        k += 4;
    }
    let mut made: Vec<Made> = Vec::new();
    let mut covers: Vec<(Vec<Pt>, bool)> = Vec::new();
    let bounds = [ctx.box_[0], ctx.box_[1], ctx.box_[0] + ctx.box_[2], ctx.box_[1] + ctx.box_[3]];
    let cwh = fl("cover_wh");
    let (cw, chh) = (*cwh.first().unwrap_or(&34.0), if cwh.len() > 1 { cwh[1] } else if cwh.is_empty() { 50.0 } else { 34.0 });
    let place_cover = |made: &mut Vec<Made>, covers: &mut Vec<(Vec<Pt>, bool)>| {
        let fls: Vec<Vec<Pt>> = found_lines.iter().map(|(_, l, _)| l.clone()).collect();
        let mls: Vec<Vec<Pt>> = made.iter().map(|d| d.pts.clone()).collect();
        let Some((c, _, share)) = densest(&fls, &mls, ctx.frame, cw, chh, f("cover_margin")) else { return };
        let mut rng = ctx.rng(&[Tag::Str("cover"), Tag::Int(covers.len() as u64)]);
        let poly = cover_polygon(&mut rng, c, cw, chh, "torn", f("cover_tilt"), None, None);
        let cuts_made = breaks && share >= f("made_share");
        covers.push((poly, cuts_made));
        if cuts_made {
            for d in made.iter_mut() {
                d.cut_by.push(covers.len() - 1);
            }
        }
    };
    let pq = PlayQ { lead: f("lead"), motif_len: f("motif_len"), motif_scale: f("motif_scale"), sigma: f("sigma"),
                     loops_r: f("loops_r"), loops_p: f("loops_p"), breaks };
    let wq = WalkQ { step, capture: f("capture"), align: f("align"), ride: f("ride"), ride_sd: f("ride_sd"), min_ride: f("min_ride"),
                     ride_gap: f("ride_gap"), return_mm: f("return_mm"), ramp: f("ramp"), max_offset: f("max_offset"),
                     catches: i_("catches"), own_mm: f("own_mm"), immune_mm: f("immune_mm"), omega_max: f("omega_max"),
                     tick_linger: f("tick_linger"), rule_tol: f("rule_tol"), snap: f("snap"), tick_pitch: 6.3,
                     rule_shared: f("rule_shared") };
    let answers = i_("answers").max(0) as usize;
    let (listen_k, straight_k) = (f("listen_k"), f("straight_k"));
    for (li, p) in m_parts.iter().enumerate() {
        if has("R5") && i_("cover_after") == li as i64 {
            place_cover(&mut made, &mut covers);
        }
        let mut bx = ctx.box_;
        if !mb.is_empty() {
            let [cx, cy, bw, bh] = mb[li % mb.len()];
            bx = [cx * w_ - bw * w_ / 2.0, cy * h_ - bh * h_ / 2.0, bw * w_, bh * h_];
        }
        let mut rng = ctx.rng(&[Tag::Str("made"), Tag::Int(p.index as u64)]);
        let hand_id = p.voice_spec().get("hand").and_then(Value::as_str).map(str::to_string);
        let length_r = p.voice_spec().get("length").and_then(Value::as_f64).unwrap_or(3.0);
        for m in p.run(bx)? {
            let mut mm = resample(&m.points, step);
            let r_mm = total(&mm) / pyfloat::max(length_r, 0.2);
            let nl = if answers > 0 { answers.min(made.len()) } else { 0 };
            let listened: Vec<usize> = (made.len() - nl..made.len()).collect();
            let (mut pre, mut pre_tag): (Option<Vec<Pt>>, f64) = (None, 0.0);
            let mut call: Option<usize> = None;
            for &di in listened.iter().rev() {
                let e = *made[di].pts.last().unwrap();
                if pyfloat::min(norm(sub(mm[0], e)), norm(sub(mm[mm.len() - 1], e))) <= f("call_reach") {
                    call = Some(di);
                    break;
                }
            }
            if let Some(di) = call {
                let e = *made[di].pts.last().unwrap();
                if rng.random() < f("answer_p") {
                    if norm(sub(mm[mm.len() - 1], e)) < norm(sub(mm[0], e)) {
                        mm.reverse();
                    }
                    let cp = resample(&made[di].pts, step);
                    let trace = f("trace_mm");
                    let kk = pyfloat::round(pyfloat::min(trace, (cp.len() - 1) as f64 * step) / step).max(3) as usize;
                    let mut tail = cp[cp.len().saturating_sub(kk + 1)..].to_vec();
                    let t = tangents(&tail, 3);
                    let lin = npmath::linspace(0.0, 1.0, tail.len());
                    let rg = 2.0 * f("ride_gap");
                    for (z, (tt, l)) in tail.iter_mut().zip(t.iter().zip(&lin)) {
                        let gp = rg * (1.0 - l);
                        *z = (z.0 + gp * -tt.1, z.1 + gp * tt.0);
                    }
                    let tip = tail[tail.len() - 1];
                    let tl = t[t.len() - 1];
                    let mut forward = pyfloat::min(8.0, trace / 2.0);
                    let (lo, hi) = ((bounds[0], bounds[1]), (bounds[2], bounds[3]));
                    for (tv, tp, l0, h0) in [(tl.0, tip.0, lo.0, hi.0), (tl.1, tip.1, lo.1, hi.1)] {
                        if tv.abs() > 1e-9 {
                            let edge = if tv > 0.0 { h0 } else { l0 };
                            forward = pyfloat::min(forward, pyfloat::max(0.0, 0.8 * (edge - tp) / tv));
                        }
                    }
                    let ext = resample(&[tip, (tip.0 + tl.0 * forward, tip.1 + tl.1 * forward)], step);
                    tail.extend_from_slice(&ext[1..]);
                    let tend = tail[tail.len() - 1];
                    let want = sub((tend.0 + tl.0 * 6.0, tend.1 + tl.1 * 6.0), mm[0]);
                    if let Some(mt) = shift_into(&mm, want, (bx[0], bx[1]), (bx[0] + bx[2], bx[1] + bx[3]), 1e-6) {
                        mm = mt;
                    }
                    let br = answer_bridge(tend, tl, mm[0], tangents(&mm, 3)[0], step, bounds);
                    tail.extend(br);
                    pre = Some(tail);
                    pre_tag = 10.0;
                    play.answers.push((li, made[di].line));
                }
            }
            if pre.is_none() && has("R3") {
                let (pieces, m2) = entry(mm, &g_found, &owner, &mut rng, ctx.frame, ctx.box_, step, f("inset"), f("grow_reach"),
                                         breaks, f("ride"), f("ride_gap"));
                mm = m2;
                if let Some((pp, tg)) = pieces.into_iter().next() {
                    pre = Some(pp[..pp.len() - 1].to_vec());
                    pre_tag = tg;
                }
            }
            let mm = resample(&mm, step);
            let k_own = turning(&mm, step, listen_win);
            let hand_grounds: Vec<(String, Ground, Gram)> = listened.iter().filter_map(|&di| {
                made[di].hand_gen.as_ref().map(|hg| (format!("line{}", made[di].line), Ground::new(&[made[di].pts.clone()], step, 3),
                                                    Gram::Hand(hg.clone())))
            }).collect();
            let hand_kf: Vec<Vec<Vec<f64>>> = hand_grounds.iter().map(|(_, g, _)| g.lines.iter().map(|l| turning(l, step, listen_win)).collect()).collect();
            let mut regs: Vec<Regime> = Vec::new();
            for (ri, (name, g, gm)) in found_regs.iter().enumerate() {
                regs.push(Regime { name: name.clone(), ground: g, gram: gm, full: f("full_river"), decay: f("decay_river"), kf: &found_kf[ri] });
            }
            for (ri, (name, g, gm)) in hand_grounds.iter().enumerate() {
                regs.push(Regime { name: name.clone(), ground: g, gram: gm, full: f("full_hand"), decay: f("decay_hand"), kf: &hand_kf[ri] });
            }
            let r4 = has("R4");
            let gate = |i: usize, ri: usize, j: usize, i0: usize, c: f64| -> bool {
                if !r4 {
                    return true;
                }
                let i = i.min(k_own.len() - 1);
                if k_own[i] >= listen_k {
                    return true;
                }
                let kfj = &regs[ri].kf[j];
                breaks && k_own[i] < straight_k && kfj[i0.min(kfj.len() - 1)] < straight_k && c.abs() >= 0.985
            };
            let (pts, codes, caught) = contagion_walk(&mm, &regs, &mut rng, &wq, &gate)?;
            for (ri, _) in caught {
                play.infections.push(Caught { line: li, caught: regs[ri].name.clone() });
            }
            let mut tags: Vec<f64> = codes.iter().map(|&c| match c as i64 { 1 | 2 | 6 => 1.0, 3 => 6.0, 4 => 7.0, 5 => 8.0, 9 => 9.0, _ => 0.0 }).collect();
            let mut pts = pts;
            if let Some(pre) = pre.filter(|p| !p.is_empty()) {
                let mut np_ = pre.clone();
                np_.extend(pts);
                pts = np_;
                let mut nt = vec![pre_tag; pre.len()];
                nt.extend(tags);
                tags = nt;
            }
            // finish_line: R2, then R1
            let reg2 = regions(&r2_pads, &pts)?;
            if has("R2") {
                let inside: Vec<bool> = reg2.iter().map(|&r| r >= 0).collect();
                if let Some((p2, t2, _, _)) = exit_motif(&pts, &tags, &inside, &reg2, &g_found, &owner, step, &pq, bounds) {
                    pts = p2;
                    tags = t2;
                }
            }
            let reg1 = regions(&r1_pads, &pts)?;
            let riding: Vec<bool> = tags.iter().map(|&t| t == 1.0 || t == 4.0).collect();
            let bold = if has("R1") {
                let base: Vec<bool> = reg1.iter().zip(&riding).map(|(&r, &rd)| r >= 0 || rd).collect();
                let mut bold = merge_short(&base, pyfloat::round(f("min_run") / step).max(1) as usize);
                if breaks {
                    let s = arclen(&pts);
                    for (a, b, v) in runs_ab(&riding) {
                        if !v {
                            continue;
                        }
                        let l = s[b - 1] - s[a];
                        if l < f("carry_min") || b >= pts.len() {
                            continue;
                        }
                        let reach = f("carry_k") * l;
                        let mut j = b;
                        while j < pts.len() && s[j] - s[b] < reach {
                            if !bold[j] && reg1[j] < 0 {
                                bold[j] = true;
                            }
                            j += 1;
                        }
                    }
                }
                bold
            } else {
                vec![true; pts.len()]
            };
            let hg = match &hand_id {
                Some(hid) => Some(HandGen { g: ctx.use_hand(hid)?, r_mm: r_mm * f("hand_scale"), step: 0.2, pull: f("hand_pull"),
                                            axis_mm: f("river_axis"), amp_max: f("hand_amp") }),
                None => None,
            };
            made.push(Made { pts, tags, bold, part: p.index, line: li, hand_gen: hg, cut_by: Vec::new() });
        }
    }
    if has("R5") && i_("cover_after") >= m_parts.len() as i64 {
        place_cover(&mut made, &mut covers);
    }
    // _emit
    let mut out: Vec<Mark> = Vec::new();
    let polys: Vec<Vec<Pt>> = covers.iter().map(|(p, _)| p.clone()).collect();
    let cov_all = if polys.is_empty() { None } else { Some(Covers::new(&polys, &vec!["cut"; polys.len()])?) };
    let mark = |pts: Vec<Pt>, part: usize, role: &'static str, ink: &'static str, pen: f64| -> Mark {
        let mut m = Mark::new(pts);
        m.part = part;
        m.meta.of_role = Some(role);
        m.meta.ink = Some(ink);
        m.meta.pen = Some(pen);
        m
    };
    let (found_pen, bold_pen, hair_pen) = (f("found_pen"), f("bold_pen"), f("hair_pen"));
    for (pi, l, txt) in &found_lines {
        let pieces: Vec<Vec<Pt>> = match &cov_all {
            Some(cv) => {
                if *txt {
                    let ls = Geom::line_string(l)?;
                    let mut hit = false;
                    for q in &polys {
                        if ls.intersects_plain(&Geom::polygon(q)?)? {
                            hit = true;
                            break;
                        }
                    }
                    if hit { Vec::new() } else { vec![l.clone()] }
                } else {
                    cv.split(l, min_stub)?.into_iter().filter(|(_, t)| !t).map(|(q, _)| q).collect()
                }
            }
            None => vec![l.clone()],
        };
        for q in pieces {
            let mut m = mark(q, *pi, "found", found_ink, found_pen);
            m.meta.text = *txt;
            out.push(m);
        }
    }
    for d in &made {
        let cut: Vec<Vec<Pt>> = d.cut_by.iter().map(|&k| polys[k].clone()).collect();
        let cv = if cut.is_empty() { None } else { Some(Covers::new(&cut, &vec!["cut"; cut.len()])?) };
        for (a, b, v) in runs_ab(&d.bold) {
            let e = (b + 1).min(d.pts.len());
            let q = &d.pts[a..e];
            let qt = &d.tags[a..e];
            if q.len() < 2 {
                continue;
            }
            let subs: Vec<(Vec<Pt>, Vec<f64>)> = match &cv {
                None => vec![(q.to_vec(), qt.to_vec())],
                Some(cv) => {
                    let mut subs = Vec::new();
                    for (r, _) in cv.split(q, min_stub)? {
                        let r = resample(&r, step);
                        let rt: Vec<f64> = r.iter().map(|&z| {
                            let (mut bi, mut bd) = (0, f64::INFINITY);
                            for (t, &w) in q.iter().enumerate() {
                                let (dx, dy) = (w.0 - z.0, w.1 - z.1);
                                let dd = dy.mul_add(dy, dx * dx);
                                if dd < bd {
                                    bd = dd;
                                    bi = t;
                                }
                            }
                            qt[bi]
                        }).collect();
                        subs.push((r, rt));
                    }
                    subs
                }
            };
            for (r, rt) in subs {
                if r.len() < 2 {
                    continue;
                }
                let n = r.len();
                let mut m = mark(r, d.part, "made", made_ink, if v { bold_pen } else { hair_pen });
                m.ch.insert("neg".into(), rt);
                m.ch.insert("bold".into(), vec![if v { 1.0 } else { 0.0 }; n]);
                m.meta.line = Some(d.line);
                out.push(m);
            }
        }
    }
    if a["cover_edge"].as_str() == Some("drawn") {
        for (poly, _) in &covers {
            out.push(mark(poly.clone(), f_parts.first().map(|p| p.index).unwrap_or(0), "edge", found_ink, pyfloat::min(found_pen, 0.25)));
        }
    }
    Ok((out, play))
}

/// found_play's `answer_bridge`: the answer's Bézier kept inside the paper by shortening its handles.
pub(crate) fn answer_bridge(a: Pt, ta: Pt, b: Pt, tb: Pt, step: f64, bounds: [f64; 4]) -> Vec<Pt> {
    let qv = bridge(a, ta, b, tb, step);
    let (lo, hi) = ((bounds[0], bounds[1]), (bounds[2], bounds[3]));
    if qv.is_empty() || qv.iter().all(|p| p.0 >= lo.0 && p.1 >= lo.1 && p.0 <= hi.0 && p.1 <= hi.1) {
        return qv;
    }
    let h = norm(sub(b, a)) / 2.6;
    let factor = |p: Pt, t: Pt| -> f64 {
        let mut reach = h;
        for (tv, pv, l0, h0) in [(t.0, p.0, lo.0, hi.0), (t.1, p.1, lo.1, hi.1)] {
            if tv.abs() > 1e-9 {
                let edge = if tv > 0.0 { h0 } else { l0 };
                reach = pyfloat::min(reach, pyfloat::max(0.0, 0.95 * (edge - pv) / tv));
            }
        }
        reach / pyfloat::max(h, 1e-9)
    };
    let fa = factor(a, ta);
    let fb = factor(b, (-tb.0, -tb.1));
    bridge(a, (ta.0 * fa, ta.1 * fa), b, (tb.0 * fb, tb.1 * fb), step)
}
