//! `_hand_drift/prosody.py` and the regime half of `hand_drift.py`: where r(s) comes from
//! (a dancer's tempo, or a noise-front field) and `_strokes(params, lines)`.

use std::sync::Arc;

use crate::geom::Pt;
use crate::pyfloat;

use super::npmath::{self, interp, median, percentile, pymod, unwrap};
use super::nprandom::{Rng, SeedItem};
use super::regime::{self, maximum, minimum, seg_lengths, smoothstep, Stroke};
use super::scipy::{self, Mode};

const GRID: usize = 160;
const PI: f64 = std::f64::consts::PI;

/// A frozen tempo profile (`hands.load_timing` / `engine._hd_timing`).
#[derive(Clone, Debug)]
pub struct Timing {
    pub t: Vec<f64>,
    pub speed: Vec<f64>,
    pub phi: Vec<f64>,
    pub jitter: Vec<f64>,
    pub fps: f64,
}

fn clip(x: f64, lo: f64, hi: f64) -> f64 {
    minimum(maximum(x, lo), hi)
}

pub fn unwrap_pi(phi: &[f64]) -> Vec<f64> {
    unwrap(&phi.iter().map(|p| 2.0 * p).collect::<Vec<_>>()).into_iter().map(|v| v / 2.0).collect()
}

/// `ink_profile(tm, s_grid, sigma_ink)` -> (q, phi, jitter) per s.
fn ink_profile(tm: &Timing, s_grid: &[f64], sigma_ink: f64) -> (Vec<f64>, Vec<f64>, Vec<f64>, Vec<f64>) {
    let v_floor = 0.5;
    let sp: Vec<f64> = tm.speed.iter().map(|&v| maximum(v, v_floor)).collect();
    let inc: Vec<f64> = (0..sp.len() - 1).map(|i| 0.5 * (sp[i + 1] + sp[i]) / tm.fps).collect();
    let mut dist = vec![0.0];
    dist.extend(npmath::cumsum(&inc));
    let l = s_grid[s_grid.len() - 1];
    let dl = pyfloat::max(dist[dist.len() - 1], 1e-9);
    let s_t: Vec<f64> = dist.iter().map(|d| d / dl * l).collect();
    let step = median(&s_grid.windows(2).map(|w| w[1] - w[0]).collect::<Vec<_>>());
    let n = s_grid.len();
    let mut hist = vec![0.0; n];
    for s in &s_t {
        let i = pyfloat::round(s / step).clamp(0, n as i64 - 1) as usize;
        hist[i] += 1.0;
    }
    let ink = scipy::gaussian_filter1d(&hist, sigma_ink / step, Mode::Nearest);
    let med = pyfloat::max(median(&ink), 1e-12);
    let q: Vec<f64> = ink.iter().map(|v| v / med).collect();
    let t_s = interp(s_grid, &s_t, &tm.t);
    let phi = interp(&t_s, &tm.t, &unwrap_pi(&tm.phi)).into_iter().map(|v| pymod(v, PI)).collect();
    let jit = interp(&t_s, &tm.t, &tm.jitter);
    (q, phi, jit, t_s)
}

pub struct Profiles {
    pub r: Vec<f64>,
    pub mass: Vec<f64>,
    pub phi: Vec<f64>,
    pub jitter: Vec<f64>,
    /// the tempo's time at each s (`dance_t`)
    pub t: Vec<f64>,
}

/// `line_profiles(tm, s_grid, W=, shape_w=, pen=)` (q_line 1, q_mass 6, jitter_gain 1).
fn line_profiles(tm: &Timing, s_grid: &[f64], w: f64, shape_w: f64, pen: f64) -> Profiles {
    line_profiles_q(tm, s_grid, w, shape_w, pen, 6.0, 1.0)
}

/// `line_profiles(..., q_mass=, jitter_gain=)` with q_line 1 and the wrist nib (the kit's
/// `gesture_timing.line_profiles` computes the same r, mass, phi and jitter).
pub fn line_profiles_q(tm: &Timing, s_grid: &[f64], w: f64, shape_w: f64, pen: f64, q_mass: f64, gain: f64) -> Profiles {
    let q_line = 1.0f64;
    let (q, phi, jit, t) = ink_profile(tm, s_grid, 0.6 * w);
    let lql = libm_log(q_line);
    let den = libm_log(q_mass) - lql;
    let r = q.iter().map(|&v| clip(2.0 * (libm_log(maximum(v, 1e-6)) - lql) / den, 0.0, 2.0)).collect();
    let mass = q.iter().map(|&v| {
        let m = maximum(shape_w * (maximum(v, 0.0) / q_mass).sqrt(), w);
        minimum(m, 1.6 * shape_w)
    }).collect();
    let sc = percentile(&tm.jitter.iter().map(|v| v.abs()).collect::<Vec<_>>(), 95.0) + 1e-9;
    let jitter = jit.iter().map(|v| gain * pen * v / sc).collect();
    Profiles { r, mass, phi, jitter, t }
}

/// `_resample_line(p, step)`.
fn resample_line(p: &[Pt], step: f64) -> Vec<Pt> {
    let seg = seg_lengths(p);
    let mut s = vec![0.0];
    s.extend(npmath::cumsum(&seg));
    let l = s[s.len() - 1];
    if l <= 0.0 || p.len() < 2 {
        return p[..1].to_vec();
    }
    let n = pyfloat::round(l / step).max(2) as usize;
    let t = npmath::linspace(0.0, l, n + 1);
    let xs: Vec<f64> = p.iter().map(|q| q.0).collect();
    let ys: Vec<f64> = p.iter().map(|q| q.1).collect();
    interp(&t, &s, &xs).into_iter().zip(interp(&t, &s, &ys)).collect()
}

/// `danced(lines, tm, W=, shape_w=, pen=, amount=)`.
fn danced(lines: &[Vec<Pt>], tm: &Timing, w: f64, shape_w: f64, pen: f64, amount: f64) -> Vec<Stroke> {
    let step = pyfloat::max(w / 4.0, 0.05);
    let arrs: Vec<Vec<Pt>> = lines.iter().filter(|q| q.len() >= 2).map(|q| resample_line(q, step))
        .filter(|a| a.len() >= 2).collect();
    let lens: Vec<f64> = arrs.iter().map(|a| npmath::sum(&seg_lengths(a))).collect();
    let ltot = pyfloat::sum(lens.iter().copied());
    if ltot <= 0.0 {
        return vec![];
    }
    let n = pyfloat::round(ltot / step).max(2) as usize;
    let s_grid = npmath::linspace(0.0, ltot, n + 1);
    let pr = line_profiles(tm, &s_grid, w, shape_w, pen);
    let phi_u = unwrap_pi(&pr.phi);
    let mut out = Vec::new();
    let mut off = 0.0;
    for (a, l) in arrs.iter().zip(&lens) {
        let mut sl = vec![0.0];
        sl.extend(npmath::cumsum(&seg_lengths(a)));
        let sg: Vec<f64> = sl.iter().map(|v| v + off).collect();
        let r: Vec<f64> = interp(&sg, &s_grid, &pr.r).into_iter().map(|v| clip(amount * v, 0.0, 2.0)).collect();
        let ms = interp(&sg, &s_grid, &pr.mass);
        let jit = interp(&sg, &s_grid, &pr.jitter);
        let gx = npmath::gradient(&a.iter().map(|p| p.0).collect::<Vec<_>>());
        let gy = npmath::gradient(&a.iter().map(|p| p.1).collect::<Vec<_>>());
        let pts: Vec<Pt> = (0..a.len()).map(|i| {
            let nrm = (gx[i] * gx[i] + gy[i] * gy[i]).sqrt() + 1e-12;
            let (tx, ty) = (gx[i] / nrm, gy[i] / nrm);
            (a[i].0 + -ty * jit[i], a[i].1 + tx * jit[i])
        }).collect();
        let phi: Vec<f64> = interp(&sg, &s_grid, &phi_u).into_iter().map(|v| pymod(v, PI)).collect();
        let m = pts.len();
        out.push(regime::make(pts, r, phi, vec![w; m], Some(ms)));
        off += l;
    }
    out
}

/// `_noise_grid(seed, shape, sigma)`: rows x cols, C order.
fn noise_grid(seed: [i64; 2], shape: (usize, usize), sigma: f64) -> Vec<f64> {
    let mut rng = Rng::from_items(&[SeedItem::Int(seed[0] as u128), SeedItem::Int(seed[1] as u128)]);
    let pad = (3.0 * sigma) as usize + 2;
    let (rr, cc) = (shape.0 + 2 * pad, shape.1 + 2 * pad);
    let n: Vec<f64> = (0..rr * cc).map(|_| rng.standard_normal()).collect();
    let f = scipy::gaussian_filter2d(&n, rr, cc, sigma, Mode::Wrap);
    let mut v = Vec::with_capacity(shape.0 * shape.1);
    for i in pad..pad + shape.0 {
        v.extend_from_slice(&f[i * cc + pad..i * cc + pad + shape.1]);
    }
    let mean = npmath::mean(&v);
    let d: Vec<f64> = v.iter().map(|x| x - mean).collect();
    let m2 = npmath::mean(&d);
    let sq: Vec<f64> = d.iter().map(|x| {
        let y = x - m2;
        y * y
    }).collect();
    let std = (npmath::sum(&sq) / sq.len() as f64).sqrt();
    let den = pyfloat::max(std, 1e-12);
    d.iter().map(|x| x / den).collect()
}

/// `_grid_shape(aspect, 160)` -> (rows, cols).
fn grid_shape(aspect: f64) -> (usize, usize) {
    let n = GRID as f64;
    if aspect >= 1.0 {
        (GRID, pyfloat::round(n / aspect).max(8) as usize)
    } else {
        (pyfloat::round(n * aspect).max(8) as usize, GRID)
    }
}

/// `noise_fronts(seed, aspect=)`: the field raster, r in [0, 2].
fn noise_fronts(seed: i64, aspect: f64) -> (Vec<f64>, usize, usize) {
    noise_fronts_s(seed, aspect, 0.13)
}

/// `noise_fronts(seed, scale=, aspect=)` (the kit's `regime_field.noise_fronts` is the same raster).
pub fn noise_fronts_s(seed: i64, aspect: f64, scale: f64) -> (Vec<f64>, usize, usize) {
    let (th, bleed_lo, bleed_hi) = ([-0.35f64, 0.55], 0.03f64, 0.6f64);
    let shape = grid_shape(aspect);
    let cell = 1.0 / shape.1.max(1) as f64;
    let n = noise_grid([seed, 0], shape, scale / cell / 2.0);
    let b0 = noise_grid([seed, 1], shape, 1.5 * scale / cell / 2.0);
    let out: Vec<f64> = n.iter().zip(&b0).map(|(&d, &bb)| {
        let b = smoothstep(0.5 + 0.5 * bb);
        let bleed = bleed_lo + (bleed_hi - bleed_lo) * b;
        let bl = maximum(bleed, 1e-6);
        let mut o = 0.0;
        for (e, (v0, v1)) in th.iter().zip([(0.0f64, 1.0f64), (1.0, 2.0)]) {
            o += (v1 - v0) * smoothstep((d - e) / bl + 0.5);
        }
        clip(o, 0.0, 2.0)
    }).collect();
    (out, shape.0, shape.1)
}

/// The regime params of a Hand Drift recipe.
#[derive(Clone, Debug)]
pub struct Regimes {
    pub kind: String,
    pub wrist_nib: bool,
    pub amount: f64,
    pub nib_width: f64,
    pub mass_width: f64,
    pub nib_angle: f64,
    pub ink: String,
}

/// `hand_drift._strokes(params, lines)`.
pub fn strokes(rg: &Regimes, pen: f64, width: f64, height: f64, seed: i64, lines: &[Vec<Pt>],
               timing: &dyn Fn() -> Result<Arc<Timing>, String>) -> Result<Vec<Stroke>, String> {
    let w = rg.nib_width;
    let phi = pyfloat::radians(rg.nib_angle);
    if rg.kind == "timing" {
        let tm = timing()?;
        let sts = danced(lines, &tm, w, rg.mass_width, pen, rg.amount);
        if rg.wrist_nib {
            return Ok(sts);
        }
        return Ok(sts.into_iter().map(|st| {
            let n = st.len();
            regime::make(st.points, st.r, vec![phi; n], st.w, Some(st.mass))
        }).collect());
    }
    let aspect = height / width;
    let (grid, rows, cols) = noise_fronts(seed, aspect);
    let field = |x: &[f64], y: &[f64]| -> Vec<f64> {
        let ys: Vec<f64> = y.iter().map(|&v| clip(v / height, 0.0, 1.0) * rows as f64 - 0.5).collect();
        let xs: Vec<f64> = x.iter().map(|&v| clip(v / width, 0.0, 1.0) * cols as f64 - 0.5).collect();
        scipy::map_coordinates_linear_nearest(&grid, rows, cols, &ys, &xs).into_iter()
            .map(|v| clip(if v.is_nan() { 0.0 } else { v }, 0.0, 2.0)).collect()
    };
    Ok(lines.iter().map(|p| {
        let st = regime::from_field(p, &field, phi, w, rg.mass_width);
        let n = st.len();
        let r = st.r.iter().map(|&v| clip(rg.amount * v, 0.0, 2.0)).collect();
        regime::make(st.points, r, vec![phi; n], vec![w; n], Some(vec![rg.mass_width; n]))
    }).collect())
}

extern "C" {
    #[link_name = "log"]
    fn c_log(x: f64) -> f64;
}

#[inline(never)]
fn libm_log(x: f64) -> f64 {
    unsafe { c_log(x) }
}
