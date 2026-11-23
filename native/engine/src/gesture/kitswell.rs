//! The kit's swell thread (`_gesture_studies/kit/swell_ink.py`, research commit c712045): the
//! `swell` renderer (the line swells into round masses at its stresses: a sweep of discs whose
//! radius follows a profile; the masses filled line-built), its occasional dots, and the
//! `swell_dots` renderer (dots placed by a rule, in a small vocabulary of sizes and shapes, with
//! the line cut into phrases, wound into dots, or swelling too). Also `dev_beads`' stress helpers
//! (`bead_emphasis`, `runs`, `bead_diameter`), which both bead and swell renderers use.

use serde_json::{Map, Value};

use crate::geom::poly::{self, Buffer, Geom, GeomLike, GeomOps};
use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ctx, Ink, Mark, Tag};
use super::kitnib::{arclength, resampled};
use super::kitpros::{self, clip, find_peaks, theta};
use super::npmath::{self, interp, linspace};
use super::nprandom::Rng;
use super::regime::{self, maximum, minimum};
use super::scipy::{self, Mode};

const PI: f64 = std::f64::consts::PI;
const TAU: f64 = 2.0 * std::f64::consts::PI;
const STEP: f64 = 0.25;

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

pub fn buf(q: i32) -> Buffer {
    Buffer { quad_segs: q, ..Buffer::METHOD }
}

// ---------------------------------------------------------------------------
// dev_beads' stress helpers
// ---------------------------------------------------------------------------

/// `bead_emphasis(mark)`: the emphasis channel, else (r - 1), clipped to [0, 1].
pub fn bead_emphasis(m: &Mark) -> Vec<f64> {
    match m.ch.get("emphasis") {
        Some(e) => e.iter().map(|&v| clip(v, 0.0, 1.0)).collect(),
        None => m.chan("r").iter().map(|&r| clip(r - 1.0, 0.0, 1.0)).collect(),
    }
}

/// `runs(e, thr)` (and `prosody_renderers.stretches` with `min_span` 2): (i0, i1 inclusive, peak)
/// where e > thr, keeping runs with `i1 - i0 >= min_span`.
pub fn runs_min(e: &[f64], thr: f64, min_span: usize) -> Vec<(usize, usize, f64)> {
    let mut out = Vec::new();
    let mut i = 0;
    while i < e.len() {
        if e[i] > thr {
            let i0 = i;
            while i + 1 < e.len() && e[i + 1] > thr {
                i += 1;
            }
            if i - i0 >= min_span {
                let pk = e[i0..=i].iter().copied().fold(f64::NEG_INFINITY, maximum);
                out.push((i0, i, pk));
            }
        }
        i += 1;
    }
    out
}

pub fn runs(e: &[f64], thr: f64) -> Vec<(usize, usize, f64)> {
    runs_min(e, thr, 0)
}

/// `bead_diameter(size, peak, L, length_gain)`.
pub fn bead_diameter(size: f64, peak: f64, l: f64, gain: f64) -> f64 {
    size * pyfloat::max(peak, 0.0).sqrt() * clip(pyfloat::pow(pyfloat::max(l, 1e-6) / 20.0, gain), 0.7, 1.3)
}

/// `np.argmax` (the first maximum).
pub fn argmax(v: &[f64]) -> usize {
    let mut b = 0;
    for (i, &x) in v.iter().enumerate() {
        if x > v[b] {
            b = i;
        }
    }
    b
}

// ---------------------------------------------------------------------------
// geometry helpers
// ---------------------------------------------------------------------------

/// `np.r_[0.0, np.cumsum(np.linalg.norm(np.diff(p, axis=0), axis=1))]`.
pub fn arcl(p: &[Pt]) -> Vec<f64> {
    regime::arclength(p, false)
}

/// `_resample(pts, step)`: (points, s).
fn resample(p: &[Pt], step: f64) -> (Vec<Pt>, Vec<f64>) {
    let s0 = arcl(p);
    let l = s0[s0.len() - 1];
    if l <= 0.0 {
        return (p.to_vec(), s0);
    }
    let n = ((l / step).ceil() as usize + 1).max(2);
    let u = linspace(0.0, l, n);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    (interp(&u, &s0, &xs).into_iter().zip(interp(&u, &s0, &ys)).collect(), u)
}

/// `_tangents(p)`: `np.gradient` per column over `norm(axis=1) + 1e-12`.
pub fn tangents(p: &[Pt]) -> Vec<Pt> {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let (gx, gy) = (npmath::gradient(&xs), npmath::gradient(&ys));
    gx.iter().zip(&gy).map(|(&x, &y)| {
        let n = (x * x + y * y).sqrt() + 1e-12;
        (x / n, y / n)
    }).collect()
}

/// `_curvature(p, s, sigma_mm=1.0)`.
fn curvature(p: &[Pt], sl: &[f64]) -> Vec<f64> {
    let th = theta(p);
    let d: Vec<f64> = sl.windows(2).map(|w| w[1] - w[0]).collect();
    let ds = pyfloat::max(npmath::median(&d), 1e-6);
    let g: Vec<f64> = npmath::gradient(&th).iter().map(|v| v / ds).collect();
    scipy::gaussian_filter1d(&g, pyfloat::max(1.0 / ds, 0.5), Mode::Nearest)
}

pub fn smootherstep(u: f64) -> f64 {
    let u = clip(u, 0.0, 1.0);
    u * u * u * (u * (6.0 * u - 15.0) + 10.0)
}

/// `side(x, R, r0, k, tail, tail_w)`.
fn side(x: &[f64], big_r: f64, r0: f64, k: f64, tail: f64, tail_w: f64) -> Vec<f64> {
    let a = pyfloat::max(big_r - r0, 1e-6);
    let a1 = if tail > 0.0 { clip(0.5 * tail_w - r0, 0.0, 0.6 * a) } else { 0.0 };
    let a2 = a - a1;
    let e1 = pyfloat::max(a2 / pyfloat::max(k, 1e-3), 1e-3);
    let e2 = pyfloat::max(tail / 3.0, 1e-3);
    x.iter().map(|&x| {
        let x = maximum(x, 0.0);
        let out = r0 + a2 * (-x / e1).exp();
        if a1 > 0.0 { out + a1 * (-x / e2).exp() } else { out }
    }).collect()
}

/// `lipschitz_up(r, s, k)`.
fn lipschitz_up(r: &[f64], sl: &[f64], k: f64) -> Vec<f64> {
    let mut out = r.to_vec();
    for i in 1..r.len() {
        out[i] = pyfloat::max(out[i], out[i - 1] - k * (sl[i] - sl[i - 1]));
    }
    for i in (0..r.len().saturating_sub(1)).rev() {
        out[i] = pyfloat::max(out[i], out[i + 1] - k * (sl[i + 1] - sl[i]));
    }
    out
}

/// `sweep(C, r)`: the union of discs (quad_segs 12) and the hulls of consecutive pairs.
pub fn sweep(c: &[Pt], r: &[f64]) -> Result<Geom, String> {
    let b = Buffer { quad_segs: 12, ..Buffer::FUNCTION };
    if c.len() == 1 {
        return Geom::point(c[0].0, c[0].1).buffer(r[0], &b);
    }
    if super::gfast::on() {
        return super::gfast::sweep(c, r);
    }
    let d: Vec<Geom> = c.iter().zip(r).map(|(p, &rr)| Geom::point(p.0, p.1).buffer(rr, &b)).collect::<Result<_, _>>()?;
    let hulls: Vec<Geom> = d.windows(2).map(|w| w[0].union(&w[1])?.convex_hull()).collect::<Result<_, _>>()?;
    poly::unary_union(hulls.iter())
}

/// `_pieces(g)`: the non-empty polygons of g.
pub fn pieces(g: &Geom) -> Vec<Geom> {
    if g.is_empty() {
        return vec![];
    }
    match g.type_id() {
        poly::POLYGON => vec![g.to_owned_geom()],
        poly::MULTIPOLYGON | poly::GEOMETRYCOLLECTION => g.parts().iter()
            .filter(|q| q.type_id() == poly::POLYGON && !q.is_empty()).map(|q| q.to_owned_geom()).collect(),
        _ => vec![],
    }
}

fn argmin_to(ring: &[Pt], here: Pt) -> usize {
    let mut k = 0;
    let mut bd = f64::INFINITY;
    for (i, &(x, y)) in ring.iter().enumerate() {
        let (dx, dy) = (x - here.0, y - here.1);
        let d = (dx * dx + dy * dy).sqrt();
        if i == 0 || d < bd {
            k = i;
            bd = d;
        }
    }
    k
}

/// `_inset_paths(poly, step, here)`.
fn inset_paths(poly: &Geom, step: f64, mut here: Option<Pt>) -> Result<Vec<Vec<Pt>>, String> {
    let mut paths: Vec<Vec<Pt>> = Vec::new();
    let mut chain: Vec<Pt> = Vec::new();
    let mut any_chain = false;
    let mut cur = vec![poly.to_owned_geom()];
    while cur.len() == 1 {
        let g = cur.pop().unwrap();
        let ext = g.exterior().coords();
        let mut ring: Vec<Pt> = ext[..ext.len().saturating_sub(1)].to_vec();
        if ring.len() >= 3 {
            if let Some(h) = here {
                let k = argmin_to(&ring, h);
                ring.rotate_left(k);
            }
            ring.push(ring[0]);
            here = Some(ring[ring.len() - 1]);
            chain.extend(ring);
            any_chain = true;
        }
        for hole in g.interiors() {
            paths.push(hole.coords());
        }
        let nxt = g.buffer(-step, &buf(8))?;
        cur = pieces(&nxt).into_iter().filter(|q| q.area() > 0.05 * step * step).collect();
    }
    if any_chain {
        paths.insert(0, chain);
    }
    for q in &cur {
        paths.extend(inset_paths(q, step, here)?);
    }
    Ok(paths)
}

/// `np.allclose(a, b)` of two points (rtol 1e-5, atol 1e-8).
fn allclose(a: Pt, b: Pt) -> bool {
    let c = |x: f64, y: f64| (x - y).abs() <= 1e-8 + 1e-5 * y.abs();
    c(a.0, b.0) && c(a.1, b.1)
}

/// `line_fill(geom, pen, pitch)`: per component its outline ring (closed, filled), its holes, and
/// one inset spiral (open), or a centre dot when it is thinner than two pitches.
pub fn line_fill(geom: &Geom, pen: f64, pitch: f64) -> Result<Vec<(Vec<Pt>, bool, bool)>, String> {
    let mut out = Vec::new();
    let g = geom.buffer(-0.5 * pen, &buf(8))?;
    let step = pyfloat::max(pitch * pen, 0.05);
    for piece in pieces(&g) {
        let ext = piece.exterior().coords();
        out.push((ext.clone(), true, true));
        for hole in piece.interiors() {
            out.push((hole.coords(), true, false));
        }
        let inner = piece.buffer(-step, &buf(8))?;
        let ip = pieces(&inner);
        for q in &ip {
            if q.area() <= 0.05 * step * step {
                continue;
            }
            for p in inset_paths(q, step, Some(ext[0]))? {
                let closed = allclose(p[0], p[p.len() - 1]) && p.len() > 3;
                out.push((p, closed, false));
            }
        }
        if ip.is_empty() {
            let c = piece.representative_point()?.coords()[0];
            out.push((vec![c, (c.0 + 1e-3, c.1 + 1e-3)], false, false));
        }
    }
    Ok(out)
}

// ---------------------------------------------------------------------------
// swell profiles
// ---------------------------------------------------------------------------

/// The swell renderer's profile params (`SWELL_PARAMS`).
#[derive(Clone, Debug)]
pub struct SwellPrm {
    pub profile: String,
    pub at: String,
    pub pen: f64,
    pub thr: f64,
    pub size: f64,
    pub length_gain: f64,
    pub length: f64,
    pub k_head: f64,
    pub tail: f64,
    pub tail_w: f64,
    pub carry: f64,
    pub sag: f64,
    pub lobes: i64,
    pub pitch: f64,
}

impl SwellPrm {
    fn of(p: &Map<String, Value>) -> SwellPrm {
        SwellPrm { profile: s(p, "profile").into(), at: s(p, "at").into(), pen: f(p, "pen"), thr: f(p, "thr"),
                   size: f(p, "size"), length_gain: f(p, "length_gain"), length: f(p, "length"), k_head: f(p, "k_head"),
                   tail: f(p, "tail"), tail_w: f(p, "tail_w"), carry: f(p, "carry"), sag: f(p, "sag"),
                   lobes: p["lobes"].as_i64().unwrap(), pitch: f(p, "pitch") }
    }

    /// `SWELL_PARAMS`' defaults (what `swell_dots` with line = swell starts from).
    fn defaults() -> SwellPrm {
        SwellPrm { profile: "drop".into(), at: "peak".into(), pen: 0.4, thr: 0.15, size: 7.0, length_gain: 0.25, length: 1.0,
                   k_head: 0.75, tail: 18.0, tail_w: 1.6, carry: 0.45, sag: 0.7, lobes: 3, pitch: 0.85 }
    }
}

fn head_index(e: &[f64], i0: usize, i1: usize, at: &str) -> usize {
    match at {
        "event" => i0,
        "end" => i1,
        "centre" => (i0 + i1) / 2,
        _ => i0 + argmax(&e[i0..=i1]),
    }
}

/// `np.searchsorted(s, x)` (side left).
fn searchsorted(a: &[f64], x: f64) -> usize {
    a.partition_point(|&v| v < x)
}

/// `stress_profile(kind, s, pts, h, R, r0, prm, kappa)`: r(s) and the centre offsets.
#[allow(clippy::too_many_arguments)]
fn swell_profile(kind: &str, sl: &[f64], pts: &[Pt], h: usize, big_r: f64, r0: f64, p: &SwellPrm, kappa: Option<&[f64]>)
                 -> Result<(Vec<f64>, Option<Vec<Pt>>), String> {
    let n = sl.len();
    let x: Vec<f64> = sl.iter().map(|v| v - sl[h]).collect();
    let (k, tail, tw) = (p.k_head, p.tail, p.tail_w);
    let ax: Vec<f64> = x.iter().map(|v| v.abs()).collect();
    let r: Vec<f64> = match kind {
        "bell" => {
            let l = pyfloat::max(p.length * 2.0 * big_r, 1e-3);
            ax.iter().map(|&a| r0 + (big_r - r0) * (1.0 - smootherstep(a / l))).collect()
        }
        "lens" | "sag" => side(&ax, big_r, r0, k, 0.5 * tail, tw),
        "drop" | "momentum" => {
            let neg: Vec<f64> = x.iter().map(|v| -v).collect();
            let pos: Vec<f64> = x.iter().map(|&v| maximum(v, 0.0)).collect();
            let (a, b) = (side(&neg, big_r, r0, k, tail, tw), side(&pos, big_r, r0, 0.95, 0.0, tw));
            (0..n).map(|i| if x[i] < 0.0 { a[i] } else { b[i] }).collect()
        }
        "press" => {
            let negm: Vec<f64> = x.iter().map(|&v| maximum(-v, 0.0)).collect();
            let (a, b) = (side(&x, big_r, r0, k, tail, tw), side(&negm, big_r, r0, 0.95, 0.0, tw));
            (0..n).map(|i| if x[i] > 0.0 { a[i] } else { b[i] }).collect()
        }
        "turn" => {
            let kappa = kappa.unwrap();
            let lim = 2.5 * big_r + 0.5 * tail;
            let win: Vec<usize> = (0..n).filter(|&i| ax[i] <= lim).collect();
            let mut r = vec![r0; n];
            if win.len() >= 3 {
                let a: Vec<f64> = win.iter().map(|&i| kappa[i].abs()).collect();
                let amax = a.iter().copied().fold(f64::NEG_INFINITY, maximum);
                let gain = pyfloat::min(1.0, amax * 1.5 * big_r);
                let rr: Vec<f64> = a.iter().map(|&v| r0 + (big_r - r0) * (super::kitmods::np_pow(v / (amax + 1e-12), 3.0) * gain))
                    .collect();
                let sw: Vec<f64> = win.iter().map(|&i| sl[i]).collect();
                let rr = lipschitz_up(&rr, &sw, k);
                let rr: Vec<f64> = scipy::gaussian_filter1d(&rr, 0.6 / STEP, Mode::Nearest).into_iter().map(|v| minimum(v, big_r))
                    .collect();
                for (j, &i) in win.iter().enumerate() {
                    let u = ax[i] / lim;
                    r[i] = r0 + (rr[j] - r0) * (1.0 - smootherstep((u - 0.7) / 0.3));
                }
            }
            r
        }
        "necklace" => {
            let nl = p.lobes as usize;
            let radii: Vec<f64> = (0..nl).map(|i| big_r * pyfloat::pow(0.78, i as f64)).collect();
            let mut cs = vec![0.0];
            for i in 1..nl {
                cs.push(cs[i - 1] + 1.18 * (radii[i - 1] + radii[i]));
            }
            let last = cs[cs.len() - 1];
            let cs: Vec<f64> = cs.iter().map(|c| c - 0.35 * last).collect();
            let mut r = vec![r0; n];
            for (&c, &rad) in cs.iter().zip(&radii) {
                let d: Vec<f64> = x.iter().map(|v| (v - c).abs()).collect();
                for (ri, si) in r.iter_mut().zip(side(&d, rad, r0, 0.9, 0.0, tw)) {
                    *ri = maximum(*ri, si);
                }
            }
            r
        }
        other => return Err(format!("{other}")),
    };
    let den = pyfloat::max(big_r - r0, 1e-9);
    let off = match kind {
        "momentum" => {
            let g: Vec<f64> = r.iter().map(|&v| clip((v - r0) / den, 0.0, 1.0)).collect();
            let j = searchsorted(sl, sl[h] - 0.8 * big_r).min(h.saturating_sub(1));
            let t = (pts[h].0 - pts[j].0, pts[h].1 - pts[j].1);
            let nt = accel::norm(&[t.0, t.1]) + 1e-12;
            let t = (t.0 / nt, t.1 / nt);
            let c = p.carry * 2.0 * big_r;
            Some(g.iter().map(|&gv| {
                let a = c * smootherstep(gv);
                (a * t.0, a * t.1)
            }).collect())
        }
        "sag" => {
            let c = p.sag * big_r;
            Some(r.iter().map(|&v| {
                let g = clip((v - r0) / den, 0.0, 1.0);
                (0.0, c * (g * g))
            }).collect())
        }
        _ => None,
    };
    Ok((r, off))
}

/// `swell_geometry(mark, prm)`: the swelled masses, or None.
pub fn swell_geometry(m: &Mark, p: &SwellPrm) -> Result<Option<Geom>, String> {
    let pts0 = &m.points;
    if pts0.len() < 2 {
        return Ok(None);
    }
    let e0 = bead_emphasis(m);
    let s0 = arcl(pts0);
    let (pts, sl) = resample(pts0, STEP);
    let e = interp(&sl, &s0, &e0);
    let r0 = 0.5 * p.pen;
    let n = sl.len();
    let mut rr = vec![r0; n];
    let mut off = vec![(0.0, 0.0); n];
    let kappa = if p.profile == "turn" { Some(curvature(&pts, &sl)) } else { None };
    for (i0, i1, peak) in runs(&e, p.thr) {
        let l = sl[i1] - sl[i0];
        let d = bead_diameter(p.size, peak, l, p.length_gain);
        let big_r = 0.5 * d;
        let mut h = head_index(&e, i0, i1, &p.at);
        if let Some(kp) = &kappa {
            let lo = searchsorted(&sl, sl[i0] - 0.5 * d);
            let hi = searchsorted(&sl, sl[i1] + 0.5 * d);
            if hi > lo {
                let a: Vec<f64> = kp[lo..(hi + 1).min(n)].iter().map(|v| v.abs()).collect();
                h = lo + argmax(&a);
            }
        }
        let (r, o) = swell_profile(&p.profile, &sl, &pts, h, big_r, r0, p, kappa.as_deref())?;
        for i in 0..n {
            if r[i] > rr[i] {
                rr[i] = r[i];
                off[i] = o.as_ref().map(|o| o[i]).unwrap_or((0.0, 0.0));
            }
        }
    }
    let on: Vec<bool> = rr.iter().map(|&v| v > 1.15 * r0).collect();
    if !on.iter().any(|&b| b) {
        return Ok(None);
    }
    let c: Vec<Pt> = pts.iter().zip(&off).map(|(a, b)| (a.0 + b.0, a.1 + b.1)).collect();
    let mut geoms = Vec::new();
    let mut i = 0;
    while i < n {
        if on[i] {
            let a = i;
            while i < n && on[i] {
                i += 1;
            }
            geoms.push(sweep(&c[a..i], &rr[a..i])?);
        } else {
            i += 1;
        }
    }
    Ok(Some(poly::unary_union(geoms.iter())?))
}

/// `_swell_reach(p)`.
pub fn swell_reach(p: &Map<String, Value>) -> f64 {
    let push = match s(p, "profile") {
        "momentum" => f(p, "carry") * 2.0,
        "sag" => 0.5 * f(p, "sag"),
        _ => 0.0,
    };
    0.5 * f(p, "size") * 1.3 * (1.0 + push) + 0.5 * f(p, "pen") + 0.5
}

/// `_dots_reach(p)`.
pub fn dots_reach(p: &Map<String, Value>) -> f64 {
    0.5 * f(p, "size") * 1.6 + 0.5 * f(p, "pen") + 0.5
}

/// `_outside(ink, g)`: the line's pieces outside the masses.
fn outside(ink: &Ink, g: &Geom) -> Result<Vec<Ink>, String> {
    let rest = Geom::line_string(&ink.points)?.difference(g)?;
    let parts: Vec<Vec<Pt>> = match rest.type_id() {
        poly::LINESTRING => if rest.is_empty() { vec![] } else { vec![rest.coords()] },
        _ => rest.parts().iter().filter(|q| q.type_id() == poly::LINESTRING && !q.is_empty()).map(|q| q.coords()).collect(),
    };
    Ok(parts.into_iter().filter(|c| c.len() >= 2).map(|c| Ink { points: c, closed: false, filled: false, pen: ink.pen, part: 0, role: None, name: None })
        .collect())
}

fn ink(points: Vec<Pt>, pen: f64, closed: bool, filled: bool) -> Ink {
    Ink { points, closed, filled, pen, part: 0, role: None, name: None }
}

// ---------------------------------------------------------------------------
// deliberate dots
// ---------------------------------------------------------------------------

/// `_harm(rng, wobble)`: the radius factor k(t).
struct Harm {
    ph: [f64; 2],
    am: [f64; 2],
}

impl Harm {
    fn new(rng: &mut Rng, wobble: f64) -> Harm {
        let ph = [rng.uniform(0.0, TAU), rng.uniform(0.0, TAU)];
        let am = [rng.normal(0.0, wobble), rng.normal(0.0, wobble)];
        Harm { ph, am }
    }

    fn k(&self, t: f64) -> f64 {
        1.0 + self.am[0] * cos(2.0 * t + self.ph[0]) + self.am[1] * cos(3.0 * t + self.ph[1])
    }
}

/// `spiral_disc(c, R, pen, pitch, k, r_in)` (phase 0).
fn spiral_disc(c: Pt, big_r: f64, pen: f64, pitch: f64, k: &Harm, r_in: f64) -> Vec<(Vec<Pt>, bool, bool)> {
    let ro = big_r - 0.5 * pen;
    let ri = if r_in > 0.0 { r_in + 0.5 * pen } else { 0.0 };
    if ro <= 0.3 * pen {
        return vec![(vec![c, (c.0 + 1e-3, c.1 + 1e-3)], false, false)];
    }
    let n = pyfloat::int(2.0 * PI * ro / 0.25).max(24) as usize;
    let t: Vec<f64> = linspace(0.0, TAU, n + 1).into_iter().map(|v| v + 0.0).collect();
    let circle = |rad: &dyn Fn(usize, f64) -> f64, ts: &[f64]| -> Vec<Pt> {
        ts.iter().enumerate().map(|(i, &tv)| {
            let rk = rad(i, tv) * k.k(tv);
            (c.0 + rk * cos(tv), c.1 + rk * sin(tv))
        }).collect()
    };
    let mut out = vec![(circle(&|_, _| ro, &t), true, true)];
    let p = pyfloat::max(pitch * pen, 0.05);
    let turns = pyfloat::max((ro - ri) / p, 0.0);
    if turns > 0.05 {
        let m = pyfloat::int(turns * n as f64).max(8) as usize;
        let th: Vec<f64> = linspace(0.0, TAU * turns, m).into_iter().map(|v| v + 0.0).collect();
        let den = TAU * turns;
        out.push((circle(&|_, tv| ro - (ro - ri) * (tv - 0.0) / den, &th), false, false));
    }
    if r_in > 0.0 {
        out.push((circle(&|_, _| ri, &t), true, false));
    }
    out
}

/// `wound_path(c, tang, R, pen, pitch, turns)`.
fn wound_path(c: Pt, tang: Pt, big_r: f64, pen: f64, pitch: f64, turns: f64) -> Vec<Pt> {
    let p = pyfloat::max(pitch * pen, 0.05);
    let ro = pyfloat::max(big_r - 0.5 * pen, 0.5 * pen);
    let nt = if turns > 0.0 { turns } else { pyfloat::max(ro / (2.0 * p), 0.6) };
    let a0 = regime::libm_atan2(tang.1, tang.0);
    let n = pyfloat::int(nt * 64.0).max(24) as usize;
    let th = linspace(0.0, TAU * nt, n);
    let tl = th[n - 1];
    let out_r: Vec<f64> = th.iter().map(|&v| ro * v / tl).collect();
    let shrink = 1.0 - 0.5 * p / ro;
    let back_r: Vec<f64> = th.iter().map(|&v| ro * (1.0 - v / tl) * shrink).collect();
    let mut pts: Vec<Pt> = th.iter().zip(&out_r).map(|(&t, &r)| (r * cos(a0 + t), r * sin(a0 + t))).collect();
    let jump = tl + PI / pyfloat::max(nt, 1.0);
    let th2: Vec<f64> = th.iter().map(|&v| jump + v).collect();
    let u = linspace(0.0, 1.0, 12);
    for &uv in &u[1..11] {
        let ab = tl + uv * (th2[0] - tl);
        let rb = out_r[n - 1] + uv * (back_r[0] - out_r[n - 1]);
        pts.push((rb * cos(a0 + ab), rb * sin(a0 + ab)));
    }
    pts.extend(th2.iter().zip(&back_r).map(|(&t, &r)| (r * cos(a0 + t), r * sin(a0 + t))));
    pts.into_iter().map(|(x, y)| (c.0 + x, c.1 + y)).collect()
}

/// `dot_shapes(shape, c, tang, d, pen, pitch, rng, wobble, hole)`.
#[allow(clippy::too_many_arguments)]
fn dot_shapes(shape: &str, c: Pt, tang: Pt, d: f64, pen: f64, pitch: f64, rng: &mut Rng, wobble: f64, hole: f64)
              -> Result<Vec<(Vec<Pt>, bool, bool)>, String> {
    let big_r = 0.5 * d;
    let k = Harm::new(rng, wobble);
    let nrm = (-tang.1, tang.0);
    match shape {
        "disc" => return Ok(spiral_disc(c, big_r, pen, pitch, &k, 0.0)),
        "ring" => return Ok(spiral_disc(c, big_r, pen, pitch, &k, pyfloat::max(hole * big_r, 1.5 * pen))),
        "wound" => return Ok(vec![(wound_path(c, tang, big_r, pen, pitch, 0.0), false, false)]),
        _ => {}
    }
    let t = npmath::linspace_open(0.0, TAU, 96);
    let circ: Vec<Pt> = t.iter().map(|&tv| {
        let rk = big_r * k.k(tv);
        (c.0 + rk * cos(tv), c.1 + rk * sin(tv))
    }).collect();
    let disc = Geom::polygon(&circ)?.buffer(0.0, &Buffer::METHOD)?;
    match shape {
        "split" => {
            let gap = pyfloat::max(2.6 * pen, 0.16 * d);
            let far = 2.0 * d;
            let a = (c.0 - far * tang.0, c.1 - far * tang.1);
            let b = (c.0 + far * tang.0, c.1 + far * tang.1);
            let h = 0.5 * gap;
            let strip = Geom::polygon(&[(a.0 + h * nrm.0, a.1 + h * nrm.1), (b.0 + h * nrm.0, b.1 + h * nrm.1),
                                        (b.0 - h * nrm.0, b.1 - h * nrm.1), (a.0 - h * nrm.0, a.1 - h * nrm.1)])?;
            let g = disc.difference(&strip)?;
            let mut out = Vec::new();
            for q in pieces(&g) {
                out.extend(line_fill(&q, pen, pitch)?);
            }
            Ok(out)
        }
        "comma" => {
            let sd = if rng.random() < 0.5 { 1.0 } else { -1.0 };
            let l = 1.5 * d;
            let u = linspace(0.0, 1.0, 40);
            let ang = regime::libm_atan2(-sd * nrm.1 - 0.5 * tang.1, -sd * nrm.0 - 0.5 * tang.0);
            let mut path = vec![(0.0, 0.0)];
            let (mut cx, mut cy) = (0.0, 0.0);
            let st = l / 39.0;
            for (i, &uv) in u.iter().enumerate().skip(1) {
                let turn = sd * 1.6 * pyfloat::pow(uv, 1.3);
                let (dx, dy) = (cos(ang + turn) * st, sin(ang + turn) * st);
                if i == 1 {
                    cx = dx;
                    cy = dy;
                } else {
                    cx += dx;
                    cy += dy;
                }
                path.push((cx, cy));
            }
            let path: Vec<Pt> = path.into_iter().map(|(x, y)| (c.0 + x, c.1 + y)).collect();
            let rad: Vec<f64> = u.iter().map(|&uv| maximum(0.62 * big_r * (1.0 - smootherstep(uv)), 0.5 * pen * 1.2)).collect();
            let g = disc.union(&sweep(&path, &rad)?)?;
            line_fill(&g, pen, pitch)
        }
        other => Err(format!("{other}")),
    }
}

/// `_phrases(q, s, phrase)`: phrase ends, then the line's end.
fn phrases(q: &Mark, sl: &[f64], phrase: f64) -> Vec<f64> {
    let l = sl[sl.len() - 1];
    let mut ends: Vec<f64> = Vec::new();
    if let Some(vc) = q.ch.get("voice") {
        let v: Vec<f64> = vc.iter().map(|x| x.round_ties_even()).collect();
        let mut last = -1e9;
        for i in 0..v.len() - 1 {
            if v[i + 1] - v[i] != 0.0 {
                let x = sl[i + 1];
                if x - last >= 0.5 * phrase && x > 0.5 * phrase && l - x > 0.5 * phrase {
                    ends.push(x);
                    last = x;
                }
            }
        }
    }
    if ends.is_empty() {
        let mut evs = kitpros::line_events(q, &kitpros::KINDS, kitpros::STEP);
        evs.sort_by(|a, b| (-a.1).partial_cmp(&-b.1).unwrap().then(a.0.partial_cmp(&b.0).unwrap()));
        for e in evs {
            let x = e.0;
            if x > phrase * 0.6 && l - x > phrase * 0.6 && ends.iter().all(|y| (x - y).abs() >= phrase) {
                ends.push(x);
            }
        }
    }
    ends.sort_by(f64::total_cmp);
    ends.push(l);
    ends
}

/// `shape_events(q, rule, scale)`: (s, salience).
fn shape_events(q: &Mark, rule: &str, scale: f64) -> Vec<(f64, f64)> {
    let sl = arclength(&q.points);
    let d: Vec<f64> = sl.windows(2).map(|w| w[1] - w[0]).collect();
    let ds = pyfloat::max(npmath::median(&d), 1e-6);
    let th = theta(&q.points);
    let g: Vec<f64> = npmath::gradient(&th).iter().map(|v| v / ds).collect();
    let k = scipy::gaussian_filter1d(&g, scale / ds, Mode::Nearest);
    let mut out = Vec::new();
    if rule == "inflection" {
        for i in kitpros::sign_changes(&k) {
            let left = (th[i] - interp(&[sl[i] - 2.0 * scale], &sl, &th)[0]).abs();
            let right = (interp(&[sl[i] + 2.0 * scale], &sl, &th)[0] - th[i]).abs();
            let m = pyfloat::min(left, right);
            if m > 0.12 {
                out.push((sl[i], pyfloat::min(1.0, m / 0.8)));
            }
        }
    } else {
        let a: Vec<f64> = k.iter().map(|v| v.abs()).collect();
        let pk = find_peaks(&a, Some(npmath::percentile(&a, 75.0)), Some((pyfloat::int(scale / ds)).max(1) as usize));
        let hi = a.iter().copied().fold(f64::NEG_INFINITY, maximum) + 1e-12;
        out = pk.into_iter().map(|i| (sl[i], a[i] / hi)).collect();
    }
    out
}

/// `dot_plan`'s params.
struct PlanPrm<'a> {
    rule: &'a str,
    sizes: &'a str,
    gap: f64,
    scale: f64,
    period: f64,
    phrase: f64,
    decel_n: i64,
    decel_q: f64,
    thr: f64,
    size: f64,
}

/// `dot_plan(mark, prm, avoid)`: ([(s, size class, group)], phrase ends, the resampled mark).
#[allow(clippy::type_complexity)]
fn dot_plan(m: &Mark, p: &PlanPrm, avoid: Option<&dyn Fn(&Mark, f64) -> Result<bool, String>>)
            -> Result<(Vec<(f64, char, usize)>, Vec<f64>, Mark), String> {
    let q = resampled(m, kitpros::STEP);
    let sl = arclength(&q.points);
    let l = sl[sl.len() - 1];
    let mut plan: Vec<(f64, char, usize)> = Vec::new();
    let mut ends = Vec::new();
    let greedy = |evs: Vec<(f64, f64)>| -> Result<Vec<(f64, f64)>, String> {
        let mut evs = evs;
        evs.sort_by(|a, b| (-a.1).partial_cmp(&-b.1).unwrap().then(a.0.partial_cmp(&b.0).unwrap()));
        let mut keep: Vec<(f64, f64)> = Vec::new();
        for (x, lv) in evs {
            if let Some(av) = avoid {
                if av(&q, x)? {
                    continue;
                }
            }
            if 2.0 < x && x < l - 2.0 && keep.iter().all(|y| (x - y.0).abs() >= p.gap) {
                keep.push((x, lv));
            }
        }
        keep.sort_by(|a, b| a.0.partial_cmp(&b.0).unwrap().then(a.1.partial_cmp(&b.1).unwrap()));
        Ok(keep)
    };
    match p.rule {
        "inflection" | "turns" => {
            let evs = greedy(shape_events(&q, p.rule, p.scale))?;
            if !evs.is_empty() {
                let lv: Vec<f64> = evs.iter().map(|e| e.1).collect();
                let cut = if lv.len() > 2 { npmath::quantile(&lv, 0.67) } else { lv.iter().copied().fold(f64::NEG_INFINITY, maximum) };
                plan = evs.iter().enumerate().map(|(i, &(x, lvl))| (x, if lvl >= cut { 'L' } else { 's' }, i)).collect();
            }
        }
        "beat" => {
            let xs = kitpros::arange(0.5 * p.period, l - 1.0, p.period);
            plan = xs.iter().enumerate().map(|(i, &x)| (x, ['L', 's', 's'][i % 3], i)).collect();
        }
        "count" => {
            let evs = greedy(kitpros::line_events(&q, &kitpros::KINDS, kitpros::STEP).into_iter().map(|e| (e.0, e.1)).collect())?;
            for (gi, &(x, _)) in evs.iter().enumerate() {
                let n = gi % 3 + 1;
                let step = p.size * 0.8;
                for j in 0..n {
                    let y = x + (j as f64 - 0.5 * (n as f64 - 1.0)) * step;
                    if 0.0 < y && y < l {
                        plan.push((y, 'm', gi));
                    }
                }
            }
        }
        "decel" | "fullstop" => {
            ends = phrases(&q, &sl, p.phrase);
            for (gi, &x0) in ends.iter().enumerate() {
                let x = pyfloat::min(x0, l - 0.01);
                if p.rule == "fullstop" {
                    plan.push((x, 'L', gi));
                    continue;
                }
                let n = p.decel_n as usize;
                let g0 = p.size * 2.2;
                let gaps: Vec<f64> = (0..n - 1).map(|i| g0 * pyfloat::pow(p.decel_q, i as f64)).collect();
                // x - r_[0, cumsum(gaps[::-1])][::-1]
                let mut cs = vec![0.0];
                let rev: Vec<f64> = gaps.iter().rev().copied().collect();
                cs.extend(npmath::cumsum(&rev));
                cs.reverse();
                for (j, c) in cs.iter().enumerate() {
                    let y = x - c;
                    if y > 0.0 {
                        plan.push((y, if j == n - 1 { 'L' } else if j + 3 >= n { 'm' } else { 's' }, gi));
                    }
                }
            }
        }
        "pauses" => {
            let e = bead_emphasis(&q);
            let mut ext = vec![0.0];
            ext.extend(&e);
            ext.push(0.0);
            let pk: Vec<usize> = find_peaks(&ext, Some(p.thr), Some((pyfloat::int(p.gap / kitpros::STEP)).max(1) as usize))
                .into_iter().map(|i| i - 1).collect();
            let top = if pk.is_empty() { 1.0 } else { pk.iter().map(|&i| e[i]).fold(f64::NEG_INFINITY, maximum) };
            plan = pk.iter().enumerate().map(|(n, &i)| (sl[i], if e[i] >= 0.6 * top { 'L' } else { 's' }, n)).collect();
        }
        _ => {}
    }
    let pat: Vec<char> = p.sizes.trim().chars().collect();
    if !pat.is_empty() {
        if p.rule == "count" {
            plan = plan.into_iter().map(|(x, _, g)| (x, pat[g % pat.len()], g)).collect();
        } else {
            plan = plan.into_iter().enumerate().map(|(i, (x, _, g))| (x, pat[i % pat.len()], g)).collect();
        }
    }
    plan.retain(|(_, c, _)| "Lms".contains(*c));
    Ok((plan, ends, q))
}

fn at_s(pts: &[Pt], sl: &[f64], x: f64) -> Pt {
    let xs: Vec<f64> = pts.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = pts.iter().map(|q| q.1).collect();
    (interp(&[x], sl, &xs)[0], interp(&[x], sl, &ys)[0])
}

fn unit(t: Pt) -> Pt {
    let n = accel::norm(&[t.0, t.1]) + 1e-12;
    (t.0 / n, t.1 / n)
}

/// `_swell_dot_inks(ctx, mi, m, prm, line_ink, g)`: (the line ink, the dot inks).
fn swell_dot_inks(ctx: &Ctx, mi: usize, m: &Mark, r: &Map<String, Value>, line_ink: Option<Ink>, g: Option<&Geom>)
                  -> Result<(Option<Ink>, Vec<Ink>), String> {
    let (pen, pitch, shp, dot_size) = (f(r, "pen"), f(r, "pitch"), s(r, "dot_shape"), f(r, "dot_size"));
    let clear = 0.5 * dot_size + 2.0 * pen;
    let avoid_fn = |q: &Mark, x: f64| -> Result<bool, String> {
        let sl = arclength(&q.points);
        let c = at_s(&q.points, &sl, x);
        Ok(g.unwrap().distance(&Geom::point(c.0, c.1))? < clear)
    };
    let avoid: Option<&dyn Fn(&Mark, f64) -> Result<bool, String>> = if g.is_some() { Some(&avoid_fn) } else { None };
    let count = s(r, "dots") == "count";
    let pp = PlanPrm { rule: s(r, "dots"), sizes: "", gap: f(r, "dot_gap"), scale: f(r, "dot_scale"), period: 16.0, phrase: 70.0,
                       decel_n: 6, decel_q: 0.68, thr: 0.15, size: dot_size };
    let (mut plan, _, q) = dot_plan(m, &pp, if count { None } else { avoid })?;
    if count && avoid.is_some() && !plan.is_empty() {
        let sl = arclength(&q.points);
        let l = sl[sl.len() - 1];
        let mut groups: Vec<usize> = plan.iter().map(|x| x.2).collect();
        groups.sort();
        groups.dedup();
        let mut moved = Vec::new();
        for gi in groups {
            let grp: Vec<(f64, char)> = plan.iter().filter(|x| x.2 == gi).map(|x| (x.0, x.1)).collect();
            for t in kitpros::arange(0.0, 80.0, 1.0) {
                let mut ok = true;
                for &(x, _) in &grp {
                    if !(2.0 < x + t && x + t < l - 2.0 && !avoid_fn(&q, x + t)?) {
                        ok = false;
                        break;
                    }
                }
                if ok {
                    moved.extend(grp.iter().map(|&(x, c)| (x + t, c, gi)));
                    break;
                }
            }
        }
        plan = moved;
    }
    if plan.is_empty() {
        return Ok((line_ink, vec![]));
    }
    let mut rng = ctx.rng(&[Tag::Str("swell_dots"), Tag::Int(mi as u64)]);
    let pts = &q.points;
    let sl = arclength(pts);
    let tg = tangents(pts);
    let mut dots = Vec::new();
    let mut wound_at: Vec<(f64, Pt, Pt, f64)> = Vec::new();
    for &(x, cls, _) in &plan {
        let c = at_s(pts, &sl, x);
        let t = unit(at_s(&tg, &sl, x));
        let d = dot_size * match cls { 'L' => 1.0, 'm' => 0.68, _ => 0.4 };
        if shp == "wound" && line_ink.is_some() {
            wound_at.push((x, c, t, d));
            continue;
        }
        for (p, closed, filled) in dot_shapes(shp, c, t, d, pen, pitch, &mut rng, 0.05, 0.45)? {
            dots.push(ink(p, pen, closed, filled));
        }
    }
    let mut line_ink = line_ink;
    if !wound_at.is_empty() {
        let mut path = pts.clone();
        wound_at.sort_by(|a, b| (-a.0).partial_cmp(&-b.0).unwrap());
        for &(x, c, t, d) in &wound_at {
            let k = searchsorted(&sl, x);
            let w = wound_path(c, t, 0.5 * d, pen, pitch, 0.0);
            path.splice(k..k, w);
        }
        line_ink = Some(ink(path, pen, false, false));
    }
    Ok((line_ink, dots))
}

/// The renderer `swell`.
pub fn swell(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let sp = SwellPrm::of(r);
    let line = s(r, "line");
    let mut out: Vec<Ink> = Vec::new();
    for (mi, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let mut li = None;
        if line == "wire" || line == "outside" {
            li = Some(out.len());
            out.push(ink(m.points.clone(), sp.pen, false, false));
        }
        let g = swell_geometry(m, &sp)?;
        let mut dots = Vec::new();
        if s(r, "dots") != "none" {
            let cur = li.map(|i| out[i].clone());
            let (line_ink, d) = swell_dot_inks(ctx, mi, m, r, cur, g.as_ref())?;
            dots = d;
            if let (Some(i), Some(k)) = (li, line_ink) {
                out[i] = k;
            }
        }
        if let (Some(i), true, Some(g)) = (li, line == "outside", g.as_ref()) {
            let pieces = outside(&out[i], g)?;
            out.splice(i..i + 1, pieces);
        }
        if let Some(g) = &g {
            for (p, closed, filled) in line_fill(g, sp.pen, sp.pitch)? {
                out.push(ink(p, sp.pen, closed, filled));
            }
        }
        out.extend(dots);
    }
    Ok(out)
}

/// The renderer `swell_dots`.
pub fn swell_dots(ctx: &Ctx, r: &Map<String, Value>, marks: &[&Mark]) -> Result<Vec<Ink>, String> {
    let rule = s(r, "rule");
    let pp = PlanPrm { rule, sizes: s(r, "sizes"), gap: f(r, "gap"), scale: f(r, "scale"), period: f(r, "period"),
                       phrase: f(r, "phrase"), decel_n: r["decel_n"].as_i64().unwrap(), decel_q: f(r, "decel_q"),
                       thr: f(r, "thr"), size: f(r, "size") };
    let (shape_l, shape_s, line) = (s(r, "shape_L"), s(r, "shape_s"), s(r, "line"));
    let (pen, size, pitch, wobble, hole, space) = (f(r, "pen"), f(r, "size"), f(r, "pitch"), f(r, "wobble"), f(r, "hole"), f(r, "space"));
    let (medium, small) = (f(r, "medium"), f(r, "small"));
    let mut out: Vec<Ink> = Vec::new();
    for (mi, m) in marks.iter().enumerate() {
        if m.points.len() < 2 {
            continue;
        }
        let mut rng = ctx.rng(&[Tag::Str("dots"), Tag::Int(mi as u64)]);
        let (plan, ends, q) = dot_plan(m, &pp, None)?;
        let pts = &q.points;
        let sl = arclength(pts);
        let tg = tangents(pts);
        let mut wound_at: Vec<(f64, Pt, Pt, f64)> = Vec::new();
        for &(x, cls, _) in &plan {
            let c = at_s(pts, &sl, x);
            let t = unit(at_s(&tg, &sl, x));
            let d = size * match cls { 'L' => 1.0, 'm' => medium, _ => small };
            let shp = if cls == 'L' || cls == 'm' { shape_l } else { shape_s };
            if shp == "wound" && line != "none" {
                wound_at.push((x, c, t, d));
                continue;
            }
            for (p, closed, filled) in dot_shapes(shp, c, t, d, pen, pitch, &mut rng, wobble, hole)? {
                out.push(ink(p, pen, closed, filled));
            }
        }
        if line == "none" {
            continue;
        }
        let l = sl[sl.len() - 1];
        let mut cuts = Vec::new();
        if rule == "fullstop" {
            for &x in &ends[..ends.len().saturating_sub(1)] {
                cuts.push((x, pyfloat::min(x + space, l)));
            }
        }
        let mut segs = Vec::new();
        let mut a = 0.0;
        for (x0, x1) in cuts {
            segs.push((a, x0));
            a = x1;
        }
        segs.push((a, l));
        let first_line = out.len();
        for (a, b) in segs {
            if b - a < 0.5 {
                continue;
            }
            let sel: Vec<usize> = (0..sl.len()).filter(|&i| sl[i] >= a && sl[i] <= b).collect();
            let s_sel: Vec<f64> = sel.iter().map(|&i| sl[i]).collect();
            let mut path: Vec<Pt> = sel.iter().map(|&i| pts[i]).collect();
            let mut here: Vec<&(f64, Pt, Pt, f64)> = wound_at.iter().filter(|w| a <= w.0 && w.0 <= b).collect();
            here.sort_by(|x, y| (-x.0).partial_cmp(&-y.0).unwrap());
            for &&(x, c, t, d) in &here {
                let k = searchsorted(&s_sel, x);
                path.splice(k..k, wound_path(c, t, 0.5 * d, pen, pitch, 0.0));
            }
            out.push(ink(path, pen, false, false));
        }
        if line == "swell" {
            let mut sp = SwellPrm::defaults();
            sp.profile = s(r, "swell_profile").into();
            sp.size = f(r, "swell_size");
            sp.pen = pen;
            sp.pitch = pitch;
            let g = swell_geometry(m, &sp)?;
            if let Some(g) = &g {
                if s(r, "swell_line") == "outside" {
                    let lines: Vec<Ink> = out.drain(first_line..).collect();
                    for k in &lines {
                        out.extend(outside(k, g)?);
                    }
                }
                for (p, closed, filled) in line_fill(g, pen, pitch)? {
                    out.push(ink(p, pen, closed, filled));
                }
            }
        }
    }
    Ok(out)
}
