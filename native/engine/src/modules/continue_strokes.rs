//! `continue_strokes` <- axibridge/effects/continue_strokes.py
//!
//! Extends each open path with a continuation sampled from an order-N n-gram
//! over the layer's own quantized turning angles. Exactness notes: the mean
//! and variance use Python's compensated `sum`, `(a - mean) ** 2` and
//! `count ** exponent` are libm `pow` (`pyfloat::pow`), `round()` is
//! ties-to-even, and the per-path `random.Random(seed)` streams are drawn in
//! Python's order (`pyrandom`).

use rayon::prelude::*;
use std::collections::BTreeMap;

use crate::fasthash::FxHashMap;

use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::noise::resample;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{self, cos, dist, pow, sin};
use crate::pyrandom::PyRandom;
use crate::registry::EffectModule;
use std::f64::consts::PI;

pub struct ContinueStrokesParams {
    pub extension: f64,
    pub temperature: f64,
    pub order: i64,
    pub both_ends: bool,
    pub step: f64,
    pub seed: i64,
}

impl FromParams for ContinueStrokesParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(ContinueStrokesParams {
            extension: r.float("extension", 25.0, ge_le(1.0, 150.0))?,
            temperature: r.float("temperature", 0.35, ge_le(0.0, 1.0))?,
            order: r.int("order", 2, ge_le(1.0, 4.0))?,
            both_ends: r.bool("both_ends", false)?,
            step: r.float("step", 0.5, ge_le(0.2, 2.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

/// `_turning_angles`: signed turn at each interior vertex
fn turning_angles(pts: &[Pt]) -> Vec<f64> {
    pts.windows(3)
        .map(|w| {
            let (a, b, c) = (w[0], w[1], w[2]);
            let h0 = (b.1 - a.1).atan2(b.0 - a.0);
            let h1 = (c.1 - b.1).atan2(c.0 - b.0);
            let mut d = h1 - h0;
            while d > PI {
                d -= 2.0 * PI;
            }
            while d < -PI {
                d += 2.0 * PI;
            }
            d
        })
        .collect()
}

/// `_StrokeModel`
struct StrokeModel {
    w: f64,
    order: usize,
    step_pool: Vec<f64>,
    /// counts[context][bin]; BTreeMap = `sorted(table)` for free
    counts: FxHashMap<Vec<i64>, BTreeMap<i64, i64>>,
}

impl StrokeModel {
    fn new(sequences: &[Vec<f64>], step_pool: Vec<f64>, order: usize) -> Self {
        let angles: Vec<f64> = sequences.iter().flatten().copied().collect();
        let w = if !angles.is_empty() {
            let n = angles.len() as f64;
            let mean = pyfloat::sum(angles.iter().copied()) / n;
            let var = pyfloat::sum(angles.iter().map(|&a| pow(a - mean, 2.0))) / n;
            pyfloat::min(pyfloat::max(var.sqrt() / 1.5, 0.005), 0.35)
        } else {
            0.1
        };
        let mut m = StrokeModel { w, order, step_pool, counts: FxHashMap::default() };
        for seq in sequences {
            let q: Vec<i64> = seq.iter().map(|&a| m.quant(a)).collect();
            for (i, &k) in q.iter().enumerate() {
                for n in 0..=order {
                    if i < n {
                        continue;
                    }
                    *m.counts.entry(q[i - n..i].to_vec()).or_default().entry(k).or_insert(0) += 1;
                }
            }
        }
        m
    }

    /// `max(-60, min(60, round(a / w)))`
    fn quant(&self, a: f64) -> i64 {
        let r = pyfloat::round(a / self.w);
        std::cmp::max(-60, std::cmp::min(60, r))
    }

    fn tail_context(&self, seq: &[f64]) -> Vec<i64> {
        let start = seq.len().saturating_sub(self.order);
        seq[start..].iter().map(|&a| self.quant(a)).collect()
    }

    fn sample_turn(&self, ctx: &[i64], temperature: f64, rng: &mut PyRandom) -> f64 {
        let mut table: Option<&BTreeMap<i64, i64>> = None;
        for n in (0..=std::cmp::min(self.order, ctx.len())).rev() {
            table = self.counts.get(&ctx[ctx.len() - n..]);
            if table.is_some_and(|t| !t.is_empty()) {
                break;
            }
        }
        let Some(table) = table.filter(|t| !t.is_empty()) else {
            return 0.0;
        };
        let exponent = 1.0 / (0.08 + 0.92 * temperature);
        let bins: Vec<i64> = table.keys().copied().collect();
        let weights: Vec<f64> = table.values().map(|&c| pow(c as f64, exponent)).collect();
        let total = pyfloat::sum(weights.iter().copied());
        let mut r = rng.random() * total;
        let mut k = bins[bins.len() - 1];
        for (&b, &wgt) in bins.iter().zip(&weights) {
            r -= wgt;
            if r <= 0.0 {
                k = b;
                break;
            }
        }
        (k as f64 + (rng.random() - 0.5) * 0.9) * self.w
    }

    fn sample_step(&self, base: f64, rng: &mut PyRandom) -> f64 {
        if self.step_pool.is_empty() {
            return base;
        }
        self.step_pool[rng.randrange(self.step_pool.len() as i64) as usize]
    }
}

/// `ContinueStrokes._fit`
fn fit(paths: &[Path], p: &ContinueStrokesParams) -> Option<StrokeModel> {
    let mut sequences = Vec::new();
    let mut step_pool = Vec::new();
    for path in paths {
        let res = resample(&path.points, p.step);
        if res.len() >= 3 {
            sequences.push(turning_angles(&res));
        }
        for w in path.points.windows(2) {
            let d = dist(w[0], w[1]);
            if d > 1e-9 {
                step_pool.push(pyfloat::min(pyfloat::max(d, 0.1), 8.0));
            }
        }
    }
    if step_pool.is_empty() {
        return None;
    }
    Some(StrokeModel::new(&sequences, step_pool, p.order as usize))
}

/// `ContinueStrokes._continue`: points beyond `pts[-1]`, ~extension mm
fn continue_from(pts: &[Pt], m: &StrokeModel, p: &ContinueStrokesParams, rng: &mut PyRandom) -> Vec<Pt> {
    let res = resample(pts, p.step);
    let mut heading = None;
    for i in (1..res.len()).rev() {
        let (a, b) = (res[i - 1], res[i]);
        if dist(a, b) > 1e-9 {
            heading = Some((b.1 - a.1).atan2(b.0 - a.0));
            break;
        }
    }
    let Some(mut heading) = heading else { return Vec::new() };
    let mut ctx = m.tail_context(&turning_angles(&res));
    let (mut x, mut y) = pts[pts.len() - 1];
    let mut out = Vec::new();
    let mut travelled = 0.0f64;
    while travelled < p.extension {
        let step = m.sample_step(p.step, rng);
        let step = pyfloat::min(step, p.extension - travelled);
        let turn = m.sample_turn(&ctx, p.temperature, rng);
        heading += pyfloat::max(-PI / 2.0, pyfloat::min(PI / 2.0, turn * step / p.step));
        x += step * cos(heading);
        y += step * sin(heading);
        out.push((x, y));
        travelled += step;
        ctx.push(m.quant(turn));
        if ctx.len() > m.order {
            ctx.drain(..ctx.len() - m.order);
        }
    }
    out
}

pub struct ContinueStrokes;

impl EffectModule for ContinueStrokes {
    type P = ContinueStrokesParams;
    const ID: &'static str = "continue_strokes";

    fn apply(paths: &[Path], p: &ContinueStrokesParams, ctx: &EffectContext) -> Vec<Path> {
        let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        let model = fit(paths, p);
        // the model is fitted on all paths first; then per path, each with
        // its own seeded RNG: paths in parallel, in input order
        paths
            .par_iter()
            .enumerate()
            .map(|(idx, path)| {
                let Some(m) = model.as_ref().filter(|_| !path.is_closed() && path.points.len() >= 2) else {
                    return Path::new(path.points.clone(), path.filled);
                };
                let seed = (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF;
                let mut pts = path.points.clone();
                let tail = continue_from(&pts, m, p, &mut PyRandom::new(seed as i128));
                if p.both_ends {
                    let rev: Vec<Pt> = pts.iter().rev().copied().collect();
                    let head = continue_from(&rev, m, p, &mut PyRandom::new((seed ^ 0x5F37_59DF) as i128));
                    let mut joined: Vec<Pt> = head.into_iter().rev().collect();
                    joined.extend(pts);
                    pts = joined;
                }
                pts.extend(tail);
                Path::new(pts, path.filled)
            })
            .collect()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn turning_angles_of_a_square_corner() {
        let t = turning_angles(&[(0.0, 0.0), (1.0, 0.0), (1.0, 1.0)]);
        assert_eq!(t, vec![PI / 2.0]);
    }

    #[test]
    fn closed_paths_pass_through_and_open_ones_grow() {
        let p = ContinueStrokesParams::from_json(&serde_json::json!({})).unwrap();
        let open = Path::open((0..50).map(|i| (i as f64, (i as f64 * 0.3).sin())).collect());
        let ring = Path::new(vec![(0.0, 0.0), (5.0, 0.0), (5.0, 5.0), (0.0, 0.0)], true);
        let out = ContinueStrokes::apply(&[open.clone(), ring.clone()], &p, &EffectContext::default());
        assert!(out[0].points.len() > open.points.len());
        assert_eq!(out[0].points[..50], open.points[..]);
        assert_eq!(out[1], ring);
    }

    #[test]
    fn quant_rounds_half_even() {
        let m = StrokeModel { w: 1.0, order: 2, step_pool: vec![], counts: FxHashMap::default() };
        assert_eq!(m.quant(2.5), 2);
        assert_eq!(m.quant(3.5), 4);
        assert_eq!(m.quant(-99.0), -60);
    }
}
