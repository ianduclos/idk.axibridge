//! `eyelets` <- axibridge/effects/eyelets.py
//!
//! Inputs pass through; small circles are added at curvature extrema (the
//! sharpest sample of each above-threshold run, accepted greedily by arc
//! length with `spacing`) and at open ends. `max(..., key=...)` keeps the
//! first maximum, as Python's does; the candidate sort is stable.

use rayon::prelude::*;
use crate::context::EffectContext;
use crate::geom::{Path, Pt};
use crate::noise::{finish_hash, resample};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, dist, hypot, radians, sin};
use crate::registry::EffectModule;

const STEP: f64 = 0.5;
const CIRCLE_SEGS: i64 = 20;

pub struct EyeletsParams {
    pub radius: f64,
    pub sensitivity: f64,
    pub spacing: f64,
    pub at_ends: bool,
    pub nudge: f64,
    pub on_closed: bool,
    pub seed: i64,
}

impl FromParams for EyeletsParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(EyeletsParams {
            radius: r.float("radius", 1.4, ge_le(0.4, 6.0))?,
            sensitivity: r.float("sensitivity", 0.5, ge_le(0.0, 1.0))?,
            spacing: r.float("spacing", 12.0, ge_le(2.0, 60.0))?,
            at_ends: r.bool("at_ends", true)?,
            nudge: r.float("nudge", 0.6, ge_le(0.0, 4.0))?,
            on_closed: r.bool("on_closed", true)?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

/// `_hash01(i, seed)` (the 1-D lattice hash, as in freehand)
#[inline]
fn hash01(i: i64, seed: i64) -> f64 {
    finish_hash(i.wrapping_mul(374761393).wrapping_add(seed.wrapping_mul(668265263)) as u64)
}

/// `_angle_between`: signed turn from v1 to v2
fn angle_between(v1: Pt, v2: Pt) -> f64 {
    let (d1, d2) = (hypot(v1.0, v1.1), hypot(v2.0, v2.1));
    if d1 < 1e-9 || d2 < 1e-9 {
        return 0.0;
    }
    let cross = v1.0 * v2.1 - v1.1 * v2.0;
    let dot = v1.0 * v2.0 + v1.1 * v2.1;
    cross.atan2(dot)
}

/// (prev, next) neighbour of point i: cyclic when closed, clamped when open
#[inline]
fn neighbours(core: &[Pt], i: usize, closed: bool) -> (Pt, Pt) {
    let m = core.len();
    if closed {
        (core[(i + m - 1) % m], core[(i + 1) % m])
    } else {
        (if i > 0 { core[i - 1] } else { core[i] }, if i < m - 1 { core[i + 1] } else { core[i] })
    }
}

fn turn_angles(core: &[Pt], closed: bool) -> Vec<f64> {
    let m = core.len();
    if m < 3 {
        return vec![0.0; m];
    }
    (0..m)
        .map(|i| {
            let (a, c) = neighbours(core, i, closed);
            let b = core[i];
            angle_between((b.0 - a.0, b.1 - a.1), (c.0 - b.0, c.1 - b.1))
        })
        .collect()
}

fn normals(core: &[Pt], closed: bool) -> Vec<Pt> {
    (0..core.len())
        .map(|i| {
            let (a, b) = neighbours(core, i, closed);
            let (dx, dy) = (b.0 - a.0, b.1 - a.1);
            let d = hypot(dx, dy);
            let (tx, ty) = if d > 1e-12 { (dx / d, dy / d) } else { (1.0, 0.0) };
            (-ty, tx)
        })
        .collect()
}

/// `max(indices, key=lambda k: abs(angles[k]))`: the first maximum
fn argmax_abs(idx: impl Iterator<Item = usize>, angles: &[f64]) -> usize {
    let mut best: Option<usize> = None;
    for k in idx {
        match best {
            None => best = Some(k),
            Some(b) if angles[k].abs() > angles[b].abs() => best = Some(k),
            _ => {}
        }
    }
    best.unwrap()
}

fn select_sites(core: &[Pt], angles: &[f64], threshold: f64, spacing: f64, at_ends: bool, closed: bool)
                -> Vec<usize> {
    let m = core.len();
    let mut cum = vec![0.0f64];
    for w in core.windows(2) {
        let last = cum[cum.len() - 1];
        cum.push(last + dist(w[0], w[1]));
    }
    let mut groups: Vec<(usize, usize)> = Vec::new();
    let mut in_group = false;
    let mut start = 0usize;
    for i in 0..m {
        let above = angles[i].abs() >= threshold;
        if above && !in_group {
            in_group = true;
            start = i;
        } else if !above && in_group {
            groups.push((start, i - 1));
            in_group = false;
        }
    }
    if in_group {
        groups.push((start, m - 1));
    }
    let mut candidates: Vec<usize> = Vec::new();
    if closed && groups.len() >= 2 && groups[0].0 == 0 && groups[groups.len() - 1].1 == m - 1 {
        let head = groups.remove(0);
        let tail = groups.pop().unwrap();
        candidates.push(argmax_abs((tail.0..m).chain(0..=head.1), angles));
    }
    for &(gs, ge) in &groups {
        candidates.push(argmax_abs(gs..=ge, angles));
    }
    candidates.sort_by(|&a, &b| cum[a].partial_cmp(&cum[b]).unwrap()); // stable

    let mut accepted = Vec::new();
    let mut last_s = f64::NEG_INFINITY;
    for idx in candidates {
        if cum[idx] - last_s >= spacing {
            accepted.push(idx);
            last_s = cum[idx];
        }
    }
    if at_ends && !closed && m > 0 {
        if accepted.is_empty() || cum[accepted[0]] > 1e-6 {
            accepted.insert(0, 0);
        }
        if accepted[accepted.len() - 1] != m - 1 {
            accepted.push(m - 1);
        }
    }
    accepted
}

fn circle(c: Pt, radius: f64) -> Vec<Pt> {
    let mut pts: Vec<Pt> = (0..CIRCLE_SEGS)
        .map(|k| {
            let a = std::f64::consts::TAU * k as f64 / CIRCLE_SEGS as f64;
            (c.0 + radius * cos(a), c.1 + radius * sin(a))
        })
        .collect();
    pts.push(pts[0]);
    pts
}

fn eyelets(path: &Path, p: &EyeletsParams, seed: i64) -> Vec<Path> {
    let closed = path.is_closed();
    let pts = resample(&path.points, STEP);
    if pts.len() < 2 {
        return vec![];
    }
    // _dedupe_closed
    let core: &[Pt] = if closed && pts.len() > 1 && pts[0] == pts[pts.len() - 1] { &pts[..pts.len() - 1] } else { &pts };
    if core.len() < 2 {
        return vec![];
    }
    let angles = turn_angles(core, closed);
    let norms = normals(core, closed);
    let threshold = radians(3.0 + 87.0 * p.sensitivity);
    let sites = select_sites(core, &angles, threshold, p.spacing, p.at_ends, closed);
    sites
        .into_iter()
        .map(|idx| {
            let radius = p.radius * (0.7 + 0.6 * hash01(idx as i64, seed + 3001));
            let (nx, ny) = norms[idx];
            let sign = if angles[idx].abs() > 1e-6 {
                if angles[idx] > 0.0 { -1.0 } else { 1.0 }
            } else if hash01(idx as i64, seed + 6007) < 0.5 {
                1.0
            } else {
                -1.0
            };
            let cx = core[idx].0 + sign * nx * p.nudge;
            let cy = core[idx].1 + sign * ny * p.nudge;
            Path::open(circle((cx, cy), radius))
        })
        .collect()
}

pub struct Eyelets;

impl EffectModule for Eyelets {
    type P = EyeletsParams;
    const ID: &'static str = "eyelets";

    fn apply(paths: &[Path], p: &EyeletsParams, ctx: &EffectContext) -> Vec<Path> {
        let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        let mut out: Vec<Path> = paths.to_vec();
        // per path, each with its own seed: paths in parallel, appended in input order
        let each: Vec<Vec<Path>> = paths.par_iter().enumerate().map(|(idx, path)| {
            if path.is_closed() && !p.on_closed {
                return Vec::new();
            }
            let seed = (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF;
            eyelets(path, p, seed)
        }).collect();
        out.extend(each.into_iter().flatten());
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn corner_and_ends_get_rings() {
        let p = EyeletsParams::from_json(&serde_json::json!({"spacing": 2})).unwrap();
        let l = Path::open(vec![(0.0, 0.0), (20.0, 0.0), (20.0, 20.0)]);
        let out = Eyelets::apply(&[l.clone()], &p, &EffectContext::default());
        assert_eq!(out[0], l);
        assert_eq!(out.len(), 1 + 3); // start, corner, end
        assert!(out[1..].iter().all(|c| c.points.len() == 21 && c.is_closed()));
    }

    #[test]
    fn argmax_keeps_first() {
        assert_eq!(argmax_abs(0..3, &[1.0, -1.0, 0.5]), 0);
    }
}
