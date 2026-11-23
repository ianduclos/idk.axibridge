//! `hand` <- axibridge/effects/hand.py + effects/_hand/engine.py
//!
//! Each path is redrawn by a frozen Gesture Studies library hand: the line is resampled, a
//! lightly smoothed copy is the base, the hand draws a stroke as long as the line whose
//! high-passed heading integrates into a lateral offset, squashed under a ceiling with numpy's
//! own `tanh`, laid along the base's normal; folds of an inward offset are cut at their
//! crossing, and a nearest-sample clamp enforces the ceiling exactly.
//!
//! Reuses the Hand Drift port (`gesture::handdrift`: the token chain, `tokens_to_points`),
//! the library loader (`gesture::library::load_library_hand`, the kit's `ctx.use("hand")`),
//! numpy's RNG / pairwise sums / interp / unwrap / gradient / tanh and scipy's
//! `gaussian_filter1d`. Segment crossings (shapely's STRtree `intersects` query) are found by
//! an envelope sweep and decided by GEOS `intersects` on the two segments, as shapely does;
//! the result is order-free where it is used. The ceiling's nearest-sample query (cKDTree)
//! uses cKDTree's FMA-contracted squared distance; on an exact distance tie between two
//! different samples cKDTree's choice is not reproduced (first in index order here).
//!
//! Python's heading memo is a cache only (a hit leaves the stream where drawing would), so
//! it is not reproduced. Paths run in parallel; results in path order.
//!
//! Registered by default; `AXENGINE_RSFX2=0` leaves the id to the Python door.

use rayon::prelude::*;
use serde_json::Value;

use crate::context::EffectContext;
use crate::geom::poly::{Geom, GeomOps};
use crate::geom::{Path, Pt};
use crate::gesture::handdrift::{generate_tokens_ctx, tokens_to_points, Grammar, Kind, Tok};
use crate::gesture::library::{load_library_hand, Data, FrozenLibrary};
use crate::gesture::npmath::{self, gradient, interp, linspace, np_tanh, unwrap};
use crate::gesture::nprandom::{Rng, SeedItem};
use crate::gesture::scipy::{gaussian_filter1d, Mode};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat;
use crate::registry::EffectModule;

/// `AXENGINE_RSFX2`: unset (or anything else) registers both Rust ports, `hand` (bit-identical)
/// and `eigen_fill` (not: RESULTS-rsfx2.md); `0` / `false` / `off` / `no` leaves both ids to the
/// Python door; `exact` keeps only the bit-identical one (what the parity harnesses pin, so
/// `parity.py` still proves `hand` bit for bit). Read once per process.
fn switch() -> u8 {
    static ON: std::sync::OnceLock<u8> = std::sync::OnceLock::new();
    *ON.get_or_init(|| match std::env::var("AXENGINE_RSFX2") {
        Ok(v) => match v.trim().to_ascii_lowercase().as_str() {
            "0" | "false" | "off" | "no" => 0,
            "exact" => 1,
            _ => 2,
        },
        Err(_) => 2,
    })
}

/// Register the Rust `hand`?
pub fn enabled() -> bool {
    switch() >= 1
}

/// Register the Rust `eigen_fill`?
pub fn eigen_enabled() -> bool {
    switch() == 2
}

pub struct HandParams {
    pub hand: String,
    pub stray_mm: f64,
    pub bend_mm: f64,
    pub wander: bool,
    pub seed: i64,
    pub step: f64,
    pub pin: Option<String>,
}

fn ident_ok(s: &str) -> bool {
    let n = s.chars().count();
    (1..=64).contains(&n) && s.bytes().all(|c| c.is_ascii_lowercase() || c.is_ascii_digit() || c == b'_')
}

fn pin_ok(s: &str) -> bool {
    match s.split_once('@') {
        Some((id, h)) => ident_ok(id) && h.len() == 12 && h.bytes().all(|c| c.is_ascii_digit() || (b'a'..=b'f').contains(&c)),
        None => false,
    }
}

impl FromParams for HandParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let hand = r.str("hand", "matisse")?;
        if !ident_ok(&hand) {
            return Err(format!("hand: {hand:?} does not match ^[a-z0-9_]{{1,64}}$"));
        }
        let stray_mm = r.float("stray_mm", 3.0, ge_le(0.1, 30.0))?;
        let bend_mm = r.float("bend_mm", 20.0, ge_le(3.0, 200.0))?;
        let wander = r.bool("wander", false)?;
        let seed = r.int("seed", 0, ge_le(0.0, 99999.0))?;
        let step = r.float("step", 0.3, ge_le(0.1, 2.0))?;
        let pin = match r.raw("pin", "str", Value::Null) {
            None | Some(Value::Null) => None,
            Some(Value::String(s)) if pin_ok(s) => Some(s.clone()),
            Some(other) => return Err(format!("pin: {other} does not match ^[a-z0-9_]{{1,64}}@[0-9a-f]{{12}}$")),
        };
        Ok(HandParams { hand, stray_mm, bend_mm, wander, seed, step, pin })
    }
}

pub struct Hand;

/// `load_hand(hand_id, pin_hash)`: None when the library has no such hand / version or it may
/// not be used for generation.
fn load_hand(hand: &str, pin_hash: Option<&str>) -> Option<std::sync::Arc<Grammar>> {
    let data = Data::locate();
    let pins: Vec<(String, String, String)> =
        pin_hash.map(|h| vec![("hand".to_string(), hand.to_string(), h.to_string())]).unwrap_or_default();
    let lib = FrozenLibrary::open(&data, None, &pins).ok()?;
    load_library_hand(&lib, hand).ok()
}

impl EffectModule for Hand {
    type P = HandParams;
    const ID: &'static str = "hand";

    fn apply(paths: &[Path], p: &HandParams, ctx: &EffectContext) -> Vec<Path> {
        Self::try_apply(paths, p, ctx).expect("hand")
    }

    fn try_apply(paths: &[Path], p: &HandParams, ctx: &EffectContext) -> Result<Vec<Path>, String> {
        let mut pin_hash = None;
        if let Some(pin) = &p.pin {
            let (pid, h) = pin.split_once('@').unwrap_or((pin.as_str(), ""));
            if pid == p.hand {
                pin_hash = Some(h);
            }
        }
        let mut grammar = load_hand(&p.hand, pin_hash);
        if grammar.is_none() && pin_hash.is_some() {
            grammar = load_hand(&p.hand, None);
        }
        let Some(g) = grammar else {
            return Ok(paths.iter().map(|q| Path::new(q.points.clone(), q.filled)).collect());
        };
        let base_seed = ((p.seed as i128) * 31 + ctx.seed as i128) & 0x7FFF_FFFF;
        let out: Vec<Result<Path, String>> = paths.par_iter().enumerate().map(|(idx, path)| {
            if path.points.len() < 2 {
                return Ok(Path::new(path.points.clone(), path.filled));
            }
            let mut rng = Rng::from_items(&[SeedItem::Int(base_seed as u128), SeedItem::Int(idx as u128)]);
            let closed = path.is_closed();
            let mut new = follow(&path.points, closed, &g, &mut rng, p.stray_mm, p.bend_mm, p.wander, p.step)?;
            if closed && !new.is_empty() {
                let n = new.len();
                new[n - 1] = new[0];
            }
            Ok(Path::new(new, path.filled))
        }).collect();
        out.into_iter().collect()
    }
}

// ---------------------------------------------------------------------------
// small geometry helpers
// ---------------------------------------------------------------------------

fn norm2(dx: f64, dy: f64) -> f64 {
    (dx * dx + dy * dy).sqrt()
}

fn arclen(p: &[Pt]) -> Vec<f64> {
    let seg: Vec<f64> = p.windows(2).map(|w| norm2(w[1].0 - w[0].0, w[1].1 - w[0].1)).collect();
    let mut s = Vec::with_capacity(p.len());
    s.push(0.0);
    s.extend(npmath::cumsum(&seg));
    s
}

fn resample(p: &[Pt], step: f64, closed: bool) -> Vec<Pt> {
    let s = arclen(p);
    let l = s[s.len() - 1];
    let t: Vec<f64> = if closed {
        let n = ((l / step).ceil() as i64).max(1) as usize;
        let d = l / n as f64;
        (0..n).map(|i| i as f64 * d).collect()
    } else {
        let n = ((l / step).ceil() as i64).max(1) as usize + 1;
        linspace(0.0, l, n)
    };
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    let x = interp(&t, &s, &xs);
    let y = interp(&t, &s, &ys);
    x.into_iter().zip(y).collect()
}

fn smoothstep(x: f64) -> f64 {
    let x = if x.is_nan() { x } else { x.clamp(0.0, 1.0) };
    x * x * (3.0 - 2.0 * x)
}

/// `_gauss` of one column.
fn gauss(a: &[f64], sigma: f64, closed: bool) -> Vec<f64> {
    if sigma <= 0.0 {
        return a.to_vec();
    }
    if closed {
        return gaussian_filter1d(a, sigma, Mode::Wrap);
    }
    let n = a.len() as i64;
    let pad = ((4.0 * sigma).ceil() as i64).min(n - 1);
    if pad <= 0 {
        return a.to_vec();
    }
    let pad = pad as usize;
    let n = n as usize;
    let mut ext = Vec::with_capacity(n + 2 * pad);
    for k in (1..=pad).rev() {
        ext.push(2.0 * a[0] - a[k]);
    }
    ext.extend_from_slice(a);
    for k in 0..pad {
        ext.push(2.0 * a[n - 1] - a[n - 2 - k]);
    }
    let g = gaussian_filter1d(&ext, sigma, Mode::Nearest);
    g[pad..pad + n].to_vec()
}

fn gauss_pts(p: &[Pt], sigma: f64, closed: bool) -> Vec<Pt> {
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    gauss(&xs, sigma, closed).into_iter().zip(gauss(&ys, sigma, closed)).collect()
}

fn seg_cross(p0: Pt, p1: Pt, q0: Pt, q1: Pt) -> Option<Pt> {
    let r = (p1.0 - p0.0, p1.1 - p0.1);
    let q = (q1.0 - q0.0, q1.1 - q0.1);
    let den = r.0 * q.1 - r.1 * q.0;
    if den.abs() < 1e-15 {
        return None;
    }
    let w = (q0.0 - p0.0, q0.1 - p0.1);
    let t = (w.0 * q.1 - w.1 * q.0) / den;
    let u = (w.0 * r.1 - w.1 * r.0) / den;
    let (lo, hi) = (-1e-9, 1.0 + 1e-9);
    if !(lo <= t && t <= hi && lo <= u && u <= hi) {
        return None;
    }
    Some((p0.0 + t * r.0, p0.1 + t * r.1))
}

/// `_crossings(ring)`: segment index pairs (a < b) that intersect, b - a >= 2, a closed
/// ring's first and last segment excluded. Sorted by (a, b).
fn crossings(ring: &[Pt]) -> Result<Vec<(usize, usize)>, String> {
    let nseg = ring.len() - 1;
    let bx: Vec<[f64; 4]> = (0..nseg).map(|i| {
        let (p, q) = (ring[i], ring[i + 1]);
        [p.0.min(q.0), p.1.min(q.1), p.0.max(q.0), p.1.max(q.1)]
    }).collect();
    let mut order: Vec<usize> = (0..nseg).collect();
    order.sort_by(|&i, &j| bx[i][0].total_cmp(&bx[j][0]).then(i.cmp(&j)));
    let closed = ring.len() > 3 && ring[0] == ring[ring.len() - 1];
    let mut cand = Vec::new();
    for (k, &i) in order.iter().enumerate() {
        for &j in &order[k + 1..] {
            if bx[j][0] > bx[i][2] {
                break;
            }
            if bx[j][1] > bx[i][3] || bx[i][1] > bx[j][3] {
                continue;
            }
            let (a, b) = if i < j { (i, j) } else { (j, i) };
            if b - a < 2 || (closed && a == 0 && b == nseg - 1) {
                continue;
            }
            cand.push((a, b));
        }
    }
    cand.sort_unstable();
    let mut geoms: Vec<Option<Geom>> = (0..nseg).map(|_| None).collect();
    let mut out = Vec::new();
    for (a, b) in cand {
        for s in [a, b] {
            if geoms[s].is_none() {
                geoms[s] = Some(Geom::line_string(&[ring[s], ring[s + 1]])?);
            }
        }
        if geoms[a].as_ref().unwrap().intersects_plain(geoms[b].as_ref().unwrap())? {
            out.push((a, b));
        }
    }
    Ok(out)
}

fn protected(p: &[Pt], closed: bool, tol: i64, window: i64) -> Result<Vec<bool>, String> {
    let mut ring = p.to_vec();
    if closed {
        ring.push(p[0]);
    }
    let nseg = ring.len() as i64 - 1;
    let mut prot = vec![false; nseg.max(0) as usize];
    if nseg < 4 {
        return Ok(prot);
    }
    for (a, b) in crossings(&ring)? {
        let (mut i, mut j) = (a as i64, b as i64);
        if closed && j - i > nseg - (j - i) {
            (i, j) = (j, i + nseg);
        }
        let spans = if j - i <= window + 2 * tol {
            vec![(i - tol, j + tol)]
        } else {
            vec![(i - tol, i + tol), (j - tol, j + tol)]
        };
        for (lo, hi) in spans {
            for r in lo..=hi {
                if closed {
                    prot[r.rem_euclid(nseg) as usize] = true;
                } else if r >= 0 && r < nseg {
                    prot[r as usize] = true;
                }
            }
        }
    }
    Ok(prot)
}

fn unfold(out: Vec<Pt>, closed: bool, window: i64, protect: &[bool]) -> Result<Vec<Pt>, String> {
    let m = out.len();
    let mut ring = out.clone();
    if closed {
        ring.push(out[0]);
    }
    let nseg = ring.len() as i64 - 1;
    if nseg < 4 {
        return Ok(out);
    }
    let pairs = crossings(&ring)?;
    let mut sel: Vec<(i64, i64)> = Vec::new(); // (a, gap)
    let any_prot = protect.iter().any(|&x| x);
    let ext: Vec<bool> = if closed { protect.iter().chain(protect.iter()).copied().collect() } else { protect.to_vec() };
    let mut c = vec![0i64; ext.len() + 1];
    for (k, &x) in ext.iter().enumerate() {
        c[k + 1] = c[k] + x as i64;
    }
    for (a, b) in pairs {
        let (mut a, b) = (a as i64, b as i64);
        let mut gap = b - a;
        if closed {
            let fwd = gap <= nseg - gap;
            if !fwd {
                a = b;
            }
            gap = gap.min(nseg - gap);
        }
        if !(gap >= 2 && gap <= window) {
            continue;
        }
        if any_prot {
            let hi = (a + gap + 1).min(ext.len() as i64);
            if c[hi as usize] - c[a as usize] != 0 {
                continue;
            }
        }
        sel.push((a, gap));
    }
    if sel.is_empty() {
        return Ok(out);
    }
    let mut shift = 0i64;
    if closed {
        let mut cover = vec![false; nseg as usize];
        for &(i, g) in &sel {
            for k in i..=i + g {
                cover[k.rem_euclid(nseg) as usize] = true;
            }
        }
        match cover.iter().position(|&x| !x) {
            None => return Ok(out),
            Some(f) => shift = f as i64,
        }
        for s in sel.iter_mut() {
            s.0 = (s.0 - shift).rem_euclid(nseg);
        }
        let sh = shift as usize;
        let mut rolled: Vec<Pt> = out[sh..].iter().chain(out[..sh].iter()).copied().collect();
        rolled.push(rolled[0]);
        ring = rolled;
    }
    let idx: Vec<usize> = (0..ring.len()).map(|k| (k + shift as usize) % m).collect();
    // lexsort((-gap, a)): by a, then the longest span first
    sel.sort_by(|x, y| x.0.cmp(&y.0).then(y.1.cmp(&x.1)));
    let mut pts: Vec<Pt> = Vec::with_capacity(ring.len());
    let mut ids: Vec<usize> = Vec::with_capacity(ring.len());
    let mut cur = 0usize;
    for &(i, g) in &sel {
        let i = i as usize;
        let j = i + g as usize;
        if i < cur {
            continue;
        }
        let Some(x) = seg_cross(ring[i], ring[i + 1], ring[j], ring[j + 1]) else { continue };
        pts.extend_from_slice(&ring[cur..=i]);
        ids.extend_from_slice(&idx[cur..=i]);
        pts.push(x);
        ids.push(idx[i + 1]);
        cur = j + 1;
    }
    let end = ring.len() - if closed { 1 } else { 0 };
    if cur < end {
        pts.extend_from_slice(&ring[cur..end]);
        ids.extend_from_slice(&idx[cur..end]);
    }
    if closed {
        // argmin: the first minimum
        let mut r0 = 0;
        for k in 1..ids.len() {
            if ids[k] < ids[r0] {
                r0 = k;
            }
        }
        pts.rotate_left(r0);
    }
    Ok(pts)
}

/// A small 2-d tree for the nearest sample, with cKDTree's distance (`fma(dy, dy, dx * dx)`).
struct Near {
    pts: Vec<Pt>,
    idx: Vec<usize>,
    nodes: Vec<NNode>,
}

enum NNode {
    Leaf(usize, usize),
    Split { dim: usize, at: f64, lo: usize, hi: usize },
}

impl Near {
    fn new(pts: Vec<Pt>) -> Near {
        let mut t = Near { idx: (0..pts.len()).collect(), pts, nodes: Vec::new() };
        let n = t.pts.len();
        t.build(0, n);
        t
    }

    fn build(&mut self, s: usize, e: usize) -> usize {
        let me = self.nodes.len();
        if e - s <= 12 {
            self.nodes.push(NNode::Leaf(s, e));
            return me;
        }
        let (mut mn, mut mx) = ([f64::INFINITY; 2], [f64::NEG_INFINITY; 2]);
        for &i in &self.idx[s..e] {
            let p = self.pts[i];
            mn[0] = mn[0].min(p.0);
            mn[1] = mn[1].min(p.1);
            mx[0] = mx[0].max(p.0);
            mx[1] = mx[1].max(p.1);
        }
        let dim = if mx[1] - mn[1] > mx[0] - mn[0] { 1 } else { 0 };
        let pts = &self.pts;
        let c = |i: &usize| if dim == 0 { pts[*i].0 } else { pts[*i].1 };
        let mid = (s + e) / 2;
        self.idx[s..e].select_nth_unstable_by(mid - s, |a, b| c(a).total_cmp(&c(b)));
        let at = c(&self.idx[mid]);
        self.nodes.push(NNode::Leaf(0, 0));
        let lo = self.build(s, mid);
        let hi = self.build(mid, e);
        self.nodes[me] = NNode::Split { dim, at, lo, hi };
        me
    }

    /// (distance, index) of the nearest point; ties: the lowest index.
    fn query(&self, q: Pt) -> (f64, usize) {
        let mut best = (f64::INFINITY, usize::MAX);
        self.visit(0, q, &mut best);
        (best.0.sqrt(), best.1)
    }

    fn visit(&self, node: usize, q: Pt, best: &mut (f64, usize)) {
        match self.nodes[node] {
            NNode::Leaf(s, e) => {
                for &i in &self.idx[s..e] {
                    let (dx, dy) = (self.pts[i].0 - q.0, self.pts[i].1 - q.1);
                    let d = dy.mul_add(dy, dx * dx);
                    if d < best.0 || (d == best.0 && i < best.1) {
                        *best = (d, i);
                    }
                }
            }
            NNode::Split { dim, at, lo, hi } => {
                let v = if dim == 0 { q.0 } else { q.1 };
                let (first, second) = if v < at { (lo, hi) } else { (hi, lo) };
                self.visit(first, q, best);
                let gap = v - at;
                // a margin for rounding: never prune a point that could tie or win
                if gap * gap <= best.0 * (1.0 + 1e-9) + 1e-300 {
                    self.visit(second, q, best);
                }
            }
        }
    }
}

fn clamp(out: Vec<Pt>, work: &[Pt], c: f64, step: f64, closed: bool) -> Vec<Pt> {
    let mut dense = resample(work, step / 2.0, closed);
    dense.push(work[work.len() - 1]);
    let tree = Near::new(dense);
    out.into_iter().map(|o| {
        let (dist, i) = tree.query(o);
        if dist > c {
            let q = tree.pts[i];
            let f = c / dist;
            (q.0 + (o.0 - q.0) * f, q.1 + (o.1 - q.1) * f)
        } else {
            o
        }
    }).collect()
}

// ---------------------------------------------------------------------------
// the hand's stream
// ---------------------------------------------------------------------------

const MAX_TOKENS_PER_CHUNK: usize = 400;

/// `_draw_heading(g, rng, length, R, step)`: (arc length, unwrapped heading) of a stroke.
fn draw_heading(g: &Grammar, rng: &mut Rng, length: f64, r: f64, step: f64) -> (Vec<f64>, Vec<f64>) {
    let mut toks: Vec<Tok> = Vec::new();
    let mut have = 0.0;
    while have < length * (1.0 - 1e-9) {
        let ctx = if toks.len() >= 2 { Some((toks[toks.len() - 2], toks[toks.len() - 1])) } else { None };
        let chunk = generate_tokens_ctx(g, rng, length - have, ctx, MAX_TOKENS_PER_CHUNK);
        let got = pyfloat::sum(chunk.iter().filter(|t| t.kind != Kind::Corner).map(|t| t.a));
        if got <= 0.0 {
            break;
        }
        toks.extend(chunk);
        have += got;
    }
    let fallback = || (vec![0.0, pyfloat::max(length * r, step)], vec![0.0, 0.0]);
    if toks.is_empty() {
        return fallback();
    }
    let pts = tokens_to_points(&toks, r, (0.0, 0.0), 0.0, step);
    let mut seg = Vec::with_capacity(pts.len());
    let mut ang = Vec::with_capacity(pts.len());
    for w in pts.windows(2) {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        let sg = norm2(dx, dy);
        if sg > 1e-9 {
            seg.push(sg);
            ang.push(dy.atan2(dx));
        }
    }
    if seg.is_empty() {
        return fallback();
    }
    let th = unwrap(&ang);
    let cs = npmath::cumsum(&seg);
    let s: Vec<f64> = cs.iter().zip(&seg).map(|(c, sg)| c - 0.5 * sg).collect();
    (s, th)
}

// ---------------------------------------------------------------------------
// follow
// ---------------------------------------------------------------------------

#[allow(clippy::too_many_arguments)]
pub fn follow(points: &[Pt], closed: bool, g: &Grammar, rng: &mut Rng, stray_mm: f64, bend_mm: f64,
              wander: bool, step: f64) -> Result<Vec<Pt>, String> {
    let pts = points.to_vec();
    if pts.len() < 2 || !pts.iter().all(|p| p.0.is_finite() && p.1.is_finite()) {
        return Ok(pts);
    }
    let (band_f, ceil_f, cut_f) = if wander { (1.8, 5.0, 4.0) } else { (0.6, 2.0, 1.5) };
    let (stray, bend) = (stray_mm, bend_mm);
    let mut work = pts.clone();
    if closed && work[0] != work[work.len() - 1] {
        work.push(work[0]);
    }
    let l = *arclen(&work).last().unwrap();
    if l < 2.0 * step || stray <= 0.0 || bend <= 0.0 {
        return Ok(pts);
    }
    let pp = resample(&work, step, closed);
    let n = pp.len();
    if n < 3 {
        return Ok(pts);
    }
    let ds = if closed { l / n as f64 } else { l / (n - 1) as f64 };
    let s: Vec<f64> = (0..n).map(|i| i as f64 * ds).collect();

    // 2. base
    let sig_b = 0.5 * stray / ds;
    let mut base = gauss_pts(&pp, sig_b, closed);
    if !closed {
        let den = pyfloat::max(3.0 * sig_b * ds, 1e-9);
        for i in 0..n {
            let mn = if (l - s[i]) < s[i] { l - s[i] } else { s[i] };
            let w = smoothstep(mn / den);
            base[i] = (w * base[i].0 + (1.0 - w) * pp[i].0, w * base[i].1 + (1.0 - w) * pp[i].1);
        }
    }

    // 3. the hand's heading
    let no = if closed {
        pyfloat::round(pyfloat::min(l / 3.0, 2.0 * cut_f * bend) / ds).min(n as i64 - 1) as usize
    } else {
        0
    };
    let ne = n + no;
    let le = if closed { ne as f64 * ds } else { l };
    let (hs, hth) = draw_heading(g, rng, le / bend, bend, step);
    let th: Vec<f64> = if hs.len() > 1 {
        let hl = hs[hs.len() - 1];
        let x: Vec<f64> = (0..ne).map(|i| {
            let se = i as f64 * ds;
            let u = if closed { (se + 0.5 * ds) / le } else { se / le };
            u * hl
        }).collect();
        interp(&x, &hs, &hth)
    } else {
        vec![0.0; ne]
    };

    // 4. high-pass
    let lowth = gauss(&th, cut_f * bend / ds, false);
    let sn: Vec<f64> = th.iter().zip(&lowth).map(|(a, b)| pyfloat::sin(a - b)).collect();

    // 5. lateral offset, slow drift removed
    let mut d: Vec<f64> = npmath::cumsum(&sn).into_iter().map(|v| v * ds).collect();
    let d0 = d[0];
    for v in d.iter_mut() {
        *v -= d0;
    }
    let sig_d = 2.0 * cut_f * bend / ds;
    if closed {
        let mut head = d[..n].to_vec();
        if no > 0 {
            for k in 0..no {
                let w = smoothstep((k as f64 + 0.5) / no as f64);
                head[k] = w * d[k] + (1.0 - w) * d[n + k];
            }
        }
        let lo = gauss(&head, sig_d, true);
        d = head.iter().zip(&lo).map(|(a, b)| a - b).collect();
    } else {
        let lo = gauss(&d, sig_d, false);
        d = d.iter().zip(&lo).map(|(a, b)| a - b).collect();
    }

    // 6. band, then a soft ceiling
    let c = ceil_f * stray;
    let sq: Vec<f64> = d.iter().map(|v| v * v).collect();
    let rms = npmath::mean(&sq).sqrt();
    let k = band_f * stray / pyfloat::max(rms, 1e-9);
    for v in d.iter_mut() {
        *v = c * np_tanh((*v * k) / c);
    }

    // 7. ends
    if closed {
        let m = npmath::mean(&d);
        for v in d.iter_mut() {
            *v -= m;
        }
    } else {
        let e = pyfloat::min(l / 4.0, 3.0 * bend);
        for i in 0..n {
            d[i] = d[i] * smoothstep(s[i] / e) * smoothstep((l - s[i]) / e);
        }
    }

    // 8. along the base's normal
    let (t, acc): (Vec<Pt>, Vec<Pt>) = if closed {
        let t = (0..n).map(|i| {
            let (a, b) = (base[(i + 1) % n], base[(i + n - 1) % n]);
            ((a.0 - b.0) / 2.0, (a.1 - b.1) / 2.0)
        }).collect();
        let acc = (0..n).map(|i| {
            let (a, m, b) = (base[(i + 1) % n], base[i], base[(i + n - 1) % n]);
            (a.0 - 2.0 * m.0 + b.0, a.1 - 2.0 * m.1 + b.1)
        }).collect();
        (t, acc)
    } else {
        let bx: Vec<f64> = base.iter().map(|q| q.0).collect();
        let by: Vec<f64> = base.iter().map(|q| q.1).collect();
        let (tx, ty) = (gradient(&bx), gradient(&by));
        let (ax, ay) = (gradient(&tx), gradient(&ty));
        (tx.into_iter().zip(ty).collect(), ax.into_iter().zip(ay).collect())
    };
    let mut off = Vec::with_capacity(n);
    for i in 0..n {
        let tn = norm2(t[i].0, t[i].1);
        let ok = tn > 1e-12;
        let tm = if tn < 1e-12 { 1e-12 } else { tn };
        let kap = if ok { (t[i].0 * acc[i].1 - t[i].1 * acc[i].0) / pyfloat::pow(tm, 3.0) } else { 0.0 };
        if d[i] * kap > 0.0 {
            let m = 0.8 / kap.abs();
            let sg = if d[i] > 0.0 { 1.0 } else if d[i] < 0.0 { -1.0 } else { d[i] };
            d[i] = sg * m * np_tanh(d[i].abs() / m);
        }
        let tu = if ok { (t[i].0 / tm, t[i].1 / tm) } else { (0.0, 0.0) };
        let nrm = (-tu.1, tu.0);
        off.push((base[i].0 + nrm.0 * d[i], base[i].1 + nrm.1 * d[i]));
    }
    let win = (pyfloat::min(4.0 * c, 0.25 * l) / ds).ceil() as i64;
    let tol = (c / ds).ceil() as i64;
    let prot = protected(&pp, closed, tol, win)?;
    let out = unfold(off, closed, win, &prot)?;

    // 9. the hard ceiling
    let mut out = clamp(out, &work, c, step, closed);

    // 10. ends / closure exact
    if closed {
        out.push(out[0]);
    } else {
        let k = out.len();
        out[0] = pts[0];
        out[k - 1] = pts[pts.len() - 1];
    }
    Ok(out)
}
