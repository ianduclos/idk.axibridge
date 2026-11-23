//! `venation` <- axibridge/sources/venation.py (a `ProcessModule`: Runions' space colonisation).
//!
//! `generate()` is `trajectory(params).state(steps)`: every step's added segments, in order, up
//! to `steps` (clamped to the last step the run yielded). Python runs the trajectory to the
//! axis's upper bound (600) so one cached run serves every scrub position; the state at `steps`
//! only needs the first `steps + 1` yields, so that is all this runs.
//!
//! numpy, operation for operation: attractors from `default_rng(seed).uniform` (row-major, x then
//! y per row; `gesture::nprandom`), `np.sum(x ** 2, axis=1)` is `x0 * x0 + x1 * x1`, the distance
//! matrix is `(a2 + b2) - 2.0 * (attractors @ nodes.T)` with the matmul made by Accelerate as
//! numpy makes it (`npblas`), `argmin` keeps the first minimum, `np.unique` + `np.add.at` sum the
//! pulls per voted node in attractor order starting from 0.0, `np.hypot` is libm `hypot`
//! (rule 19), `attraction ** 2` is CPython's float pow (rule 4).

use crate::geom::{Layer, Path, PathDocument, Pt};
use crate::gesture::nprandom::Rng;
use crate::npblas::matmul_bt;
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{min, pow};
use crate::registry::SourceModule;

const BED_WIDTH: f64 = 300.0;
const BED_HEIGHT: f64 = 218.0;
const MAX_NODES: usize = 8000;

pub struct VenationParams {
    pub steps: i64,
    pub attractors: i64,
    pub width: f64,
    pub height: f64,
    pub step_len: f64,
    pub attraction: f64,
    pub kill: f64,
    pub seed: i64,
}

impl FromParams for VenationParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        Ok(VenationParams {
            steps: r.int("steps", 120, ge_le(0.0, 600.0))?,
            attractors: r.int("attractors", 400, ge_le(10.0, 3000.0))?,
            width: r.float("width", 160.0, ge_le(20.0, 280.0))?,
            height: r.float("height", 140.0, ge_le(20.0, 200.0))?,
            step_len: r.float("step_len", 2.0, ge_le(0.3, 10.0))?,
            attraction: r.float("attraction", 30.0, ge_le(2.0, 120.0))?,
            kill: r.float("kill", 4.0, ge_le(0.5, 40.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 99999.0))?,
        })
    }
}

/// `np.sum(pts ** 2, axis=1)` for rows of two.
fn row_sq(pts: &[f64]) -> Vec<f64> {
    pts.chunks_exact(2).map(|r| r[0] * r[0] + r[1] * r[1]).collect()
}

/// One entry of `np.maximum((a2[:, None] + b2[None, :]) - mm, 0.0)`, where `mm` is
/// `2.0 * attractors @ nodes.T`, which Python parses as `(2.0 * attractors) @ nodes.T`.
/// `np.maximum(x, 0.0)` keeps x when x >= 0.0 (so -0.0 too) and NaN never arises.
#[inline]
fn dist2(a2: f64, b2: f64, mm: f64) -> f64 {
    let d = (a2 + b2) - mm;
    if d >= 0.0 { d } else { 0.0 }
}

/// `np.clip(x, lo, hi)`: `_NPY_MIN(_NPY_MAX(x, lo), hi)` with `a > b ? a : b` / `a < b ? a : b`.
fn np_clip(x: f64, lo: f64, hi: f64) -> f64 {
    let v = if x > lo { x } else { lo };
    if v < hi { v } else { hi }
}

/// The run's yields, each the segments added at that step, at most `limit` of them.
pub fn run(p: &VenationParams, limit: usize) -> Vec<Vec<(Pt, Pt)>> {
    let mut rng = Rng::from_int(p.seed as u128);
    let w = min(p.width, BED_WIDTH - 4.0);
    let h = min(p.height, BED_HEIGHT - 4.0);
    let (ox, oy) = (2.0, 2.0);
    let m0 = p.attractors as usize;
    let mut att: Vec<f64> = Vec::with_capacity(m0 * 2);
    for _ in 0..m0 {
        // np.array([ox, oy]) + rng.uniform([0, 0], [w, h], size=(M, 2))
        let x = rng.uniform(0.0, w);
        let y = rng.uniform(0.0, h);
        att.push(ox + x);
        att.push(oy + y);
    }
    let mut nodes: Vec<f64> = vec![ox + w / 2.0, oy + h];
    let attraction2 = pow(p.attraction, 2.0);
    let kill2 = pow(p.kill, 2.0);
    let mut steps: Vec<Vec<(Pt, Pt)>> = Vec::new();
    while steps.len() < limit {
        let m = att.len() / 2;
        let n = nodes.len() / 2;
        if m == 0 || n >= MAX_NODES {
            steps.push(Vec::new());
            break;
        }
        let a2 = row_sq(&att);
        let b2 = row_sq(&nodes);
        let att2: Vec<f64> = att.iter().map(|v| 2.0 * v).collect();
        let d = matmul_bt(&att2, m, &nodes, n, 2);
        // argmin per row (first minimum), then `nearest_dist2 < attraction2`
        let mut voted: Vec<(usize, usize)> = Vec::new(); // (attractor, node)
        for i in 0..m {
            let row = &d[i * n..(i + 1) * n];
            let (mut best, mut lo) = (0, dist2(a2[i], b2[0], row[0]));
            for j in 1..n {
                let v = dist2(a2[i], b2[j], row[j]);
                if v < lo {
                    best = j;
                    lo = v;
                }
            }
            if lo < attraction2 {
                voted.push((i, best));
            }
        }
        if voted.is_empty() {
            steps.push(Vec::new());
            break;
        }
        // np.unique(voted_nodes) (sorted), np.add.at(sums, inverse, pull) in attractor order
        let mut voters: Vec<usize> = voted.iter().map(|v| v.1).collect();
        voters.sort_unstable();
        voters.dedup();
        let mut sums = vec![[0.0f64; 2]; voters.len()];
        for &(i, nd) in &voted {
            let k = voters.binary_search(&nd).unwrap();
            sums[k][0] += att[2 * i] - nodes[2 * nd];
            sums[k][1] += att[2 * i + 1] - nodes[2 * nd + 1];
        }
        let mut grown: Vec<(usize, f64, [f64; 2])> = Vec::new();
        for (k, s) in sums.iter().enumerate() {
            let mag = s[0].hypot(s[1]);
            if mag > 1e-9 {
                grown.push((voters[k], mag, *s));
            }
        }
        if grown.is_empty() {
            steps.push(Vec::new());
            break;
        }
        grown.truncate(MAX_NODES - n);
        let mut new_tips: Vec<f64> = Vec::with_capacity(grown.len() * 2);
        let mut added = Vec::with_capacity(grown.len());
        for &(nd, mag, s) in &grown {
            let (dx, dy) = (s[0] / mag, s[1] / mag);
            let (ox_, oy_) = (nodes[2 * nd], nodes[2 * nd + 1]);
            let tx = np_clip(ox_ + dx * p.step_len, 0.0, BED_WIDTH);
            let ty = np_clip(oy_ + dy * p.step_len, 0.0, BED_HEIGHT);
            new_tips.push(tx);
            new_tips.push(ty);
            added.push(((ox_, oy_), (tx, ty)));
        }
        nodes.extend_from_slice(&new_tips);
        let k = grown.len();
        let t2 = row_sq(&new_tips);
        let d2 = matmul_bt(&att2, m, &new_tips, k, 2);
        let mut kept = Vec::with_capacity(att.len());
        for i in 0..m {
            let row = &d2[i * k..(i + 1) * k];
            let mut lo = dist2(a2[i], t2[0], row[0]);
            for j in 1..k {
                let v = dist2(a2[i], t2[j], row[j]);
                if v < lo {
                    lo = v;
                }
            }
            if lo > kill2 {
                kept.push(att[2 * i]);
                kept.push(att[2 * i + 1]);
            }
        }
        att = kept;
        steps.push(added);
    }
    steps
}

pub struct Venation;

impl SourceModule for Venation {
    type P = VenationParams;
    const ID: &'static str = "venation";

    fn generate(p: &VenationParams) -> PathDocument {
        let steps = run(p, p.steps as usize + 1);
        let paths: Vec<Path> = steps.into_iter().flatten().map(|(a, b)| Path::new(vec![a, b], false)).collect();
        PathDocument {
            layers: vec![Layer::new(1, "venation", "#26241f", paths)],
            width: Some(p.width),
            height: Some(p.height),
            source: format!("venation {} @ {}", p.seed, p.steps),
        }
    }
}
