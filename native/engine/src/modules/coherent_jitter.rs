//! `coherent_jitter` <- axibridge/effects/coherent_jitter.py
//!
//! Resample, then displace every point by a 2-D fractal value-noise field
//! sampled at `point - layer translation`.

use rayon::prelude::*;
use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::noise::{fbm, resample};
use crate::params::{ge_le, FromParams, Params};
use crate::registry::EffectModule;

pub struct CoherentJitterParams {
    pub amplitude: f64,
    pub wavelength: f64,
    pub detail: i64,
    pub step: f64,
    pub seed: i64,
}

impl FromParams for CoherentJitterParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(CoherentJitterParams {
            amplitude: r.float("amplitude", 1.0, ge_le(0.0, 20.0))?,
            wavelength: r.float("wavelength", 25.0, ge_le(1.0, 300.0))?,
            detail: r.int("detail", 2, ge_le(1.0, 4.0))?,
            step: r.float("step", 1.0, ge_le(0.1, 20.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

pub struct CoherentJitter;

impl EffectModule for CoherentJitter {
    type P = CoherentJitterParams;
    const ID: &'static str = "coherent_jitter";

    fn apply(paths: &[Path], p: &CoherentJitterParams, ctx: &EffectContext) -> Vec<Path> {
        let seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        let (tx, ty) = ctx.translation;
        let inv_wl = 1.0 / p.wavelength;
        // per path, one seed for all (a field sampled by position): paths in
        // parallel, collected in input order (identical output)
        paths.par_iter().map(|path| jitter_one(path, p, seed, tx, ty, inv_wl)).collect()
    }
}

fn jitter_one(path: &Path, p: &CoherentJitterParams, seed: i64, tx: f64, ty: f64, inv_wl: f64) -> Path {
    let closed = path.is_closed();
    let pts = resample(&path.points, p.step);
    let mut moved: Vec<Pt> = pts
        .iter()
        .map(|&(x, y)| {
            let nx = (x - tx) * inv_wl;
            let ny = (y - ty) * inv_wl;
            let dx = fbm(nx, ny, seed, p.detail);
            let dy = fbm(nx + 117.7, ny - 41.3, seed + 1, p.detail);
            (x + dx * p.amplitude, y + dy * p.amplitude)
        })
        .collect();
    if closed && moved.len() > 1 {
        let n = moved.len();
        moved[n - 1] = moved[0];
    }
    Path::new(moved, path.filled)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn zero_amplitude_is_resample_only() {
        let p = CoherentJitterParams::from_json(&serde_json::json!({"amplitude": 0})).unwrap();
        let path = Path::open(vec![(0.0, 0.0), (10.0, 0.0)]);
        let out = CoherentJitter::apply(&[path], &p, &EffectContext::default());
        assert_eq!(out[0].points.len(), 11);
        assert_eq!(out[0].points[3], (3.0, 0.0));
    }
}
