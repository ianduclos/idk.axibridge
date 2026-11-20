//! `parasite_line` <- axibridge/effects/parasite_line.py
//!
//! Inputs pass through; each long-enough stroke gains a companion offset
//! along its normal by a sum of three incommensurate sines, with hashed
//! loops grafted on and the result chopped into dashes. `Path.length()` is
//! the compensated builtin `sum` (`geom::Path::length`).

use rayon::prelude::*;
use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::modules::drawing::tangents;
use crate::noise::{finish_hash, resample};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, dist, min, sin};
use crate::registry::EffectModule;
use std::f64::consts::TAU;

const STEP: f64 = 0.5;
const MIN_SPACING: f64 = 12.0;
const LOOP_STEPS: i64 = 14;

pub struct ParasiteLineParams {
    pub offset: f64,
    pub wavelength: f64,
    pub wander: f64,
    pub loopiness: f64,
    pub side: String,
    pub dash_mm: f64,
    pub gap_mm: f64,
    pub min_length: f64,
    pub on_closed: bool,
    pub seed: i64,
}

impl FromParams for ParasiteLineParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(ParasiteLineParams {
            offset: r.float("offset", 3.0, ge_le(0.5, 15.0))?,
            wavelength: r.float("wavelength", 35.0, ge_le(5.0, 120.0))?,
            wander: r.float("wander", 4.0, ge_le(0.0, 12.0))?,
            loopiness: r.float("loopiness", 0.25, ge_le(0.0, 1.0))?,
            side: r.choice("side", "alternate", &["left", "right", "alternate"])?,
            dash_mm: r.float("dash_mm", 1.2, ge_le(0.0, 10.0))?,
            gap_mm: r.float("gap_mm", 1.0, ge_le(0.0, 10.0))?,
            min_length: r.float("min_length", 8.0, ge_le(0.0, 100.0))?,
            on_closed: r.bool("on_closed", true)?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

#[inline]
fn hash01(i: i64, seed: i64) -> f64 {
    finish_hash(i.wrapping_mul(374761393).wrapping_add(seed.wrapping_mul(668265263)) as u64)
}

/// `_PathRNG`: per-path jittered wander and loop sites (all hash-driven)
struct PathRng {
    seed: i64,
    wl_jitter: f64,
    amp_jitter: f64,
    phase: [f64; 3],
}

const RATIOS: [f64; 3] = [1.0, 0.41, 2.7];
const WEIGHTS: [f64; 3] = [0.5, 0.38, 0.24];

impl PathRng {
    fn new(seed: i64) -> Self {
        PathRng {
            seed,
            wl_jitter: 0.7 + 0.7 * hash01(1, seed),
            amp_jitter: 0.65 + 0.7 * hash01(2, seed),
            phase: [0, 1, 2].map(|k| hash01(10 + k, seed) * TAU),
        }
    }

    fn wander(&self, s: f64, wavelength: f64, amp: f64) -> f64 {
        let wl = wavelength * self.wl_jitter;
        let a = amp * self.amp_jitter;
        let mut total = 0.0f64;
        for k in 0..3 {
            total += WEIGHTS[k] * sin(TAU * s / (wl * RATIOS[k]) + self.phase[k]);
        }
        a * total
    }

    fn loop_sites(&self, total_length: f64, min_spacing: f64) -> Vec<f64> {
        let n = std::cmp::max(1, (total_length / min_spacing).trunc() as i64);
        (0..n)
            .map(|k| {
                let jitter = (hash01(k, self.seed + 4001) - 0.5) * 0.6 * min_spacing;
                (k as f64 + 0.5) * min_spacing + jitter
            })
            .collect()
    }

    fn loop_fires(&self, i: i64, loopiness: f64) -> bool {
        hash01(i, self.seed + 4501) < loopiness
    }

    fn loop_radius(&self, i: i64) -> f64 {
        1.5 + 1.5 * hash01(i, self.seed + 8003)
    }

    fn loop_sign(&self, i: i64) -> f64 {
        if hash01(i, self.seed + 9007) < 0.5 { 1.0 } else { -1.0 }
    }
}

/// `_dashes`: chop a polyline into dash segments by arc length
fn dashes(points: Vec<Pt>, dash_mm: f64, gap_mm: f64) -> Vec<Vec<Pt>> {
    if dash_mm <= 0.0 || points.len() < 2 {
        return if points.len() >= 2 { vec![points] } else { vec![] };
    }
    let mut segments = Vec::new();
    let mut current: Vec<Pt> = Vec::new();
    let mut remaining = dash_mm;
    let mut drawing = true;
    for w in points.windows(2) {
        let ((x0, y0), (x1, y1)) = (w[0], w[1]);
        let seg_len = dist((x0, y0), (x1, y1));
        if seg_len < 1e-12 {
            continue;
        }
        let mut pos = 0.0f64;
        if drawing && current.is_empty() {
            current.push((x0, y0));
        }
        while pos < seg_len {
            let step = min(remaining, seg_len - pos);
            pos += step;
            remaining -= step;
            let t = pos / seg_len;
            let pt = (x0 + (x1 - x0) * t, y0 + (y1 - y0) * t);
            if drawing {
                current.push(pt);
            }
            if remaining <= 1e-9 {
                if drawing {
                    if current.len() >= 2 {
                        segments.push(std::mem::take(&mut current));
                    } else {
                        current.clear();
                    }
                    drawing = false;
                    remaining = if gap_mm > 0.0 { gap_mm } else { 1e-9 };
                } else {
                    drawing = true;
                    remaining = dash_mm;
                    current = vec![pt];
                }
            }
        }
    }
    if drawing && current.len() >= 2 {
        segments.push(current);
    }
    segments
}

fn parasites(path: &Path, p: &ParasiteLineParams, seed: i64, idx: usize) -> Vec<Path> {
    let pts = resample(&path.points, STEP);
    if pts.len() < 3 {
        return vec![];
    }
    let tans = tangents(&pts);
    let rng = PathRng::new(seed);
    let side_sign = match p.side.as_str() {
        "left" => -1.0,
        "right" => 1.0,
        _ => if idx % 2 == 0 { 1.0 } else { -1.0 },
    };
    let total_length = STEP * (pts.len() - 1) as f64;
    let sites = if p.loopiness > 0.0 { rng.loop_sites(total_length, MIN_SPACING) } else { vec![] };
    let mut next_site = 0usize;
    let mut wander_pts: Vec<Pt> = Vec::with_capacity(pts.len());
    let mut s = 0.0f64;
    for (i, (&(x, y), &(tx, ty))) in pts.iter().zip(&tans).enumerate() {
        if i > 0 {
            s += dist(pts[i - 1], pts[i]);
        }
        let (nx, ny) = (-ty, tx);
        let offset_amt = side_sign * p.offset + rng.wander(s, p.wavelength, p.wander);
        let (px, py) = (x + nx * offset_amt, y + ny * offset_amt);
        wander_pts.push((px, py));
        while next_site < sites.len() && s >= sites[next_site] {
            let k_site = next_site as i64;
            if rng.loop_fires(k_site, p.loopiness) {
                let radius = rng.loop_radius(k_site);
                let loop_side = rng.loop_sign(k_site);
                for k in 1..=LOOP_STEPS {
                    let u = TAU * k as f64 / LOOP_STEPS as f64;
                    let (cu, su) = (cos(u), sin(u));
                    let lx = px + radius * loop_side * nx * (cu - 1.0) + radius * tx * su;
                    let ly = py + radius * loop_side * ny * (cu - 1.0) + radius * ty * su;
                    wander_pts.push((lx, ly));
                }
            }
            next_site += 1;
        }
    }
    dashes(wander_pts, p.dash_mm, p.gap_mm).into_iter().map(Path::open).collect()
}

pub struct ParasiteLine;

impl EffectModule for ParasiteLine {
    type P = ParasiteLineParams;
    const ID: &'static str = "parasite_line";

    fn apply(paths: &[Path], p: &ParasiteLineParams, ctx: &EffectContext) -> Vec<Path> {
        let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        let mut out: Vec<Path> = paths.to_vec();
        // per path, each with its own seed: paths in parallel, appended in input order
        let each: Vec<Vec<Path>> = paths.par_iter().enumerate().map(|(idx, path)| {
            if path.length() < p.min_length || (path.is_closed() && !p.on_closed) {
                return Vec::new();
            }
            let seed = (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF;
            parasites(path, p, seed, idx)
        }).collect();
        out.extend(each.into_iter().flatten());
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn dashes_split_by_length() {
        let d = dashes(vec![(0.0, 0.0), (10.0, 0.0)], 2.0, 1.0);
        assert_eq!(d.len(), 4); // 0-2, 3-5, 6-8, 9-10
        assert_eq!(d[0], vec![(0.0, 0.0), (2.0, 0.0)]);
        assert_eq!(dashes(vec![(0.0, 0.0), (1.0, 0.0)], 0.0, 1.0).len(), 1);
    }

    #[test]
    fn originals_pass_through() {
        let p = ParasiteLineParams::from_json(&serde_json::json!({"dash_mm": 0})).unwrap();
        let l = Path::open((0..100).map(|i| (i as f64, 50.0)).collect());
        let out = ParasiteLine::apply(&[l.clone()], &p, &EffectContext::default());
        assert_eq!(out[0], l);
        assert_eq!(out.len(), 2);
    }
}
