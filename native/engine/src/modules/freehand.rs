//! `freehand` <- axibridge/effects/freehand.py
//!
//! A hand chasing an intention: a spring-damper pursues a look-ahead point on
//! the resampled path, with value-noise tremor and fatigue. Same op order as
//! the Python so output is bit-identical (`math.dist`/`math.hypot` via
//! CPython's `vector_norm`, see `pyfloat`).

use rayon::prelude::*;
use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::noise::{finish_hash, resample};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{dist, hypot, max, min};
use crate::registry::EffectModule;

pub struct FreehandParams {
    pub confidence: f64,
    pub correction: f64,
    pub impulsiveness: f64,
    pub tremor: f64,
    pub fatigue: f64,
    pub step: f64,
    pub seed: i64,
}

impl FromParams for FreehandParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(FreehandParams {
            confidence: r.float("confidence", 4.0, ge_le(0.5, 30.0))?,
            correction: r.float("correction", 0.5, ge_le(0.0, 1.0))?,
            impulsiveness: r.float("impulsiveness", 0.3, ge_le(0.0, 1.0))?,
            tremor: r.float("tremor", 0.6, ge_le(0.0, 5.0))?,
            fatigue: r.float("fatigue", 0.2, ge_le(0.0, 1.0))?,
            step: r.float("step", 0.4, ge_le(0.1, 2.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

/// `_hash01(i, seed)` (1-D variant)
#[inline(always)]
fn hash01(i: i64, seed: i64) -> f64 {
    let h = i.wrapping_mul(374761393).wrapping_add(seed.wrapping_mul(668265263));
    finish_hash(h as u64)
}

/// `_noise1`: smooth 1-D value noise in [-1, 1]
#[inline(always)]
fn noise1(x: f64, seed: i64) -> f64 {
    let fl = x.floor();
    let ix = fl as i64;
    let f = x - fl;
    let s = f * f * f * (f * (f * 6.0 - 15.0) + 10.0);
    let a = hash01(ix, seed);
    let b = hash01(ix + 1, seed);
    2.0 * (a + (b - a) * s) - 1.0
}

/// `_tremor2`: two-octave steering noise, one channel per axis
#[inline(always)]
fn tremor2(s_mm: f64, seed: i64) -> (f64, f64) {
    let nx = noise1(s_mm / 8.0, seed) + 0.5 * noise1(s_mm / 2.4, seed + 101);
    let ny = noise1(s_mm / 8.0 + 53.7, seed + 7) + 0.5 * noise1(s_mm / 2.4, seed + 211);
    (nx / 1.5, ny / 1.5)
}

pub struct Freehand;

impl EffectModule for Freehand {
    type P = FreehandParams;
    const ID: &'static str = "freehand";

    fn apply(paths: &[Path], p: &FreehandParams, ctx: &EffectContext) -> Vec<Path> {
        let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        // per path, each with its own seed (base + index * 7919): paths in
        // parallel, collected in input order (identical output)
        paths
            .par_iter()
            .enumerate()
            .map(|(idx, path)| draw(path, p, (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF))
            .collect()
    }
}

/// `Freehand._draw`
pub fn draw(path: &Path, p: &FreehandParams, seed: i64) -> Path {
    let closed = path.is_closed();
    let ds = min(p.step, p.confidence / 8.0);
    let intent = resample(&path.points, ds);
    if intent.len() < 3 {
        return Path::new(path.points.clone(), path.filled);
    }
    let mut cum = Vec::with_capacity(intent.len());
    cum.push(0.0f64);
    for w in intent.windows(2) {
        let last = cum[cum.len() - 1];
        cum.push(last + dist(w[0], w[1]));
    }
    let total = cum[cum.len() - 1];
    if total < 2.0 * ds {
        return Path::new(path.points.clone(), path.filled);
    }

    let omega = 2.0 * std::f64::consts::PI / max(p.confidence, 0.5);
    let zeta = 0.5 + 0.6 * p.correction;
    let mut seg = 0usize;
    let ncum = cum.len();

    let (mut px, mut py) = intent[0];
    let (mut vx, mut vy) = (0.0f64, 0.0f64);
    let mut drawn: Vec<Pt> = Vec::with_capacity((total / ds) as usize + 64);
    drawn.push((px, py));
    let mut s_eye = 0.0f64;
    let mut s_hand = 0.0f64;

    macro_rules! tick {
        ($tx:expr, $ty:expr, $speed:expr) => {{
            let tx: f64 = $tx;
            let ty: f64 = $ty;
            let speed: f64 = $speed;
            let wt = min(omega * speed, 0.8);
            let tired = p.fatigue * min(s_hand / 150.0, 1.5);
            let g = wt * wt / (1.0 + 0.6 * tired);
            let d = 2.0 * zeta * wt;
            let (nx, ny) = tremor2(s_hand, seed);
            let amp = p.tremor * (1.0 + 3.0 * tired);
            vx += g * (tx - px + nx * amp) - d * vx;
            vy += g * (ty - py + ny * amp) - d * vy;
            let step_len = hypot(vx, vy);
            px += vx;
            py += vy;
            s_hand += max(step_len, 0.05 * speed);
            drawn.push((px, py));
        }};
    }

    while s_eye < total {
        let pace = 1.0 + 1.2 * p.impulsiveness * noise1(s_eye / 13.0, seed + 977);
        let speed = ds * min(max(pace, 0.15), 2.5);
        s_eye = min(s_eye + speed, total);
        // point_at(min(s_eye + confidence, total))
        let s = min(s_eye + p.confidence, total);
        while seg < ncum - 2 && cum[seg + 1] < s {
            seg += 1;
        }
        let span = cum[seg + 1] - cum[seg];
        let t = if span < 1e-12 { 0.0 } else { (s - cum[seg]) / span };
        let (x0, y0) = intent[seg];
        let (x1, y1) = intent[seg + 1];
        tick!(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, speed);
    }

    let (gx, gy) = if closed { drawn[0] } else { intent[intent.len() - 1] };
    let tol = max(0.1, 0.25 * p.tremor);
    let n_settle = (3.0 * p.confidence / ds) as i64 + 40; // int() truncates
    for _ in 0..n_settle {
        if dist((px, py), (gx, gy)) <= tol {
            break;
        }
        tick!(gx, gy, ds);
    }

    if closed {
        drawn.push(drawn[0]);
    }
    Path::new(drawn, path.filled)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn noise1_in_range_and_continuous() {
        for i in 0..1000 {
            let x = i as f64 * 0.37 - 100.0;
            let v = noise1(x, 977);
            assert!((-1.0..=1.0).contains(&v));
            // integer lattice points equal the hash, from both sides
            let k = x.floor();
            assert_eq!(noise1(k, 5), 2.0 * hash01(k as i64, 5) - 1.0);
        }
    }

    #[test]
    fn closed_stays_closed_and_short_paths_pass_through() {
        let p = FreehandParams::from_json(&serde_json::json!({})).unwrap();
        let ring: Vec<Pt> = (0..=40)
            .map(|i| {
                let a = i as f64 / 40.0 * std::f64::consts::TAU;
                (50.0 + 20.0 * a.cos(), 50.0 + 20.0 * a.sin())
            })
            .collect();
        let mut ring = ring;
        let n = ring.len();
        ring[n - 1] = ring[0];
        let out = draw(&Path::new(ring, true), &p, 3);
        assert!(out.is_closed() && out.filled);
        let dot = Path::open(vec![(1.0, 1.0)]);
        assert_eq!(draw(&dot, &p, 3), dot);
    }
}
