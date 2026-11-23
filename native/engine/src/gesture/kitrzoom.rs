//! The far Amazon stem zooming in and out along itself (`kit/voices_rzoom.py`, research commit c712045:
//! `zoom_shape` (every schedule), `heading_profile`, `_theta_at`, `_sigma_index`, `pace_warp`, `magnify`
//! (free and steer courses, linear and step headings), `_steer`, `_thin`, `shrink_fit`, `window_frames`,
//! the `river_zoom` voice) and `arrangers_oehlen_found.rotate` / `stem`.
//!
//! numpy element-wise as written (`np.power` of a float base is libm `pow`, `** 2` of an array is
//! `x * x`, `** 1.3` libm `pow`), means and sums pairwise, the principal axis through `np.cov`
//! (`dsyrk`) and `eigh` (`dsyevd`), `(p - c) @ R.T` as Accelerate's small matmul.

use serde_json::{Map, Value};

use crate::geom::Pt;
use crate::pyfloat;

use super::accel;
use super::kit::{Ctx, Mark, Tag};
use super::kitmeasure::mean0;
use super::kitmods::np_pow;
use super::kitnext::matmul_n22;
use super::library;
use super::npmath;
use super::nprandom::Rng;
use super::scipy::{gaussian_filter1d, Mode};

const SIGMAS: [f64; 9] = [0.0, 0.5, 1.0, 2.0, 4.0, 8.0, 16.0, 32.0, 64.0];

fn smoothstep(x: f64) -> f64 {
    let x = if x >= 0.0 || x.is_nan() { x } else { 0.0 };
    let x = if x <= 1.0 || x.is_nan() { x } else { 1.0 };
    x * x * (3.0 - 2.0 * x)
}

fn vmax(v: &[f64]) -> f64 {
    v.iter().copied().fold(f64::NEG_INFINITY, f64::max)
}

fn vmin(v: &[f64]) -> f64 {
    v.iter().copied().fold(f64::INFINITY, f64::min)
}

fn mean(v: &[f64]) -> f64 {
    npmath::sum(v) / v.len() as f64
}

/// `x.std()` (ddof 0): `sqrt(sum((x - mean) ** 2) / n)`.
fn std(v: &[f64]) -> f64 {
    let m = mean(v);
    let sq: Vec<f64> = v.iter().map(|x| (x - m) * (x - m)).collect();
    (npmath::sum(&sq) / v.len() as f64).sqrt()
}

fn cumsum_r0(v: &[f64]) -> Vec<f64> {
    let mut out = vec![0.0];
    out.extend(npmath::cumsum(v));
    out
}

/// `zoom_shape(shape, n, rng, recur)`.
pub fn zoom_shape(shape: &str, n: usize, rng: &mut Rng, recur: i64) -> Result<Vec<f64>, String> {
    let t = npmath::linspace(0.0, 1.0, n);
    let k = recur.max(1) as usize;
    let sq = |x: f64| x * x;
    Ok(match shape {
        "swell" => t.iter().map(|&x| sq(pyfloat::sin(std::f64::consts::PI * x))).collect(),
        "breath" => {
            let pk = std::f64::consts::PI * k as f64;
            t.iter().map(|&x| sq(pyfloat::sin(pk * x))).collect()
        }
        "ramp_in" => t.iter().map(|&x| np_pow(smoothstep(x), 1.3)).collect(),
        "ramp_out" => t.iter().map(|&x| np_pow(smoothstep(1.0 - x), 1.3)).collect(),
        "push" => {
            let w: Vec<f64> = (0..k).map(|_| rng.uniform(0.6, 1.4)).collect();
            let ws = npmath::sum(&w);
            let mut edges = vec![0.0];
            edges.extend(npmath::cumsum(&w).into_iter().map(|c| c / ws));
            let mut g = vec![0.0; n];
            for e in edges.windows(2) {
                let (a, b) = (e[0], e[1]);
                let depth = rng.uniform(0.55, 1.0);
                let lead = rng.uniform(0.0, 0.25);
                let peak = rng.uniform(0.72, 0.9);
                for i in 0..n {
                    let ph = (t[i] - a) / (b - a);
                    if ph >= 0.0 && ph < 1.0 {
                        let x = ph;
                        let v = if x < peak {
                            np_pow(smoothstep((x - lead) / pyfloat::max(peak - lead, 1e-6)), 1.6)
                        } else {
                            1.0 - smoothstep((x - peak) / (1.0 - peak))
                        };
                        g[i] = depth * v;
                    }
                }
            }
            let f = 1.0 / pyfloat::max(vmax(&g), 1e-9);
            g.iter().map(|v| v * f).collect()
        }
        "pulses" => {
            let mut g = vec![0.0; n];
            let mut cs: Vec<f64> = (0..k).map(|_| rng.uniform(0.08, 0.92)).collect();
            cs.sort_by(|a, b| a.partial_cmp(b).unwrap());
            for c in cs {
                let h = rng.uniform(0.45, 1.0);
                let att = rng.uniform(0.02, 0.16);
                let opts = [rng.uniform(0.2, 0.5), rng.uniform(2.0, 4.0)];
                let dec = att * opts[rng.integers(2) as usize];
                for i in 0..n {
                    let x = if t[i] < c { (c - t[i]) / att } else { (t[i] - c) / dec };
                    let v = h * (-0.5 * x * x).exp();
                    g[i] = if g[i] >= v || g[i].is_nan() { g[i] } else { v };
                }
            }
            let d = pyfloat::max(vmax(&g), 1e-9);
            g.iter().map(|v| v / d).collect()
        }
        "drift" => {
            let z: Vec<f64> = (0..n).map(|_| rng.standard_normal()).collect();
            let x = gaussian_filter1d(&z, n as f64 / (4.0 * k as f64), Mode::Reflect);
            let (m, s) = (mean(&x), pyfloat::max(std(&x), 1e-9));
            let g: Vec<f64> = x.iter().map(|&v| 1.0 / (1.0 + (-1.6 * ((v - m) / s - 0.3)).exp())).collect();
            let (lo, hi) = (vmin(&g), vmax(&g));
            let d = pyfloat::max(hi - lo, 1e-9);
            g.iter().map(|v| (v - lo) / d).collect()
        }
        "dive" => {
            let a = rng.uniform(0.25, 0.4);
            let b = a + rng.uniform(0.25, 0.35);
            let c = pyfloat::min(b + rng.uniform(0.12, 0.2), 0.93);
            let d = c + rng.uniform(0.02, 0.05);
            t.iter().map(|&x| if x < c { np_pow(smoothstep((x - a) / (b - a)), 1.4) } else { 1.0 - smoothstep((x - c) / (d - c)) }).collect()
        }
        "steps" => {
            let mut levels = vec![0.0, 1.0];
            levels.extend((0..(k - 1).max(1)).map(|_| rng.uniform(0.2, 0.8)));
            rng.shuffle(&mut levels);
            let w: Vec<f64> = (0..levels.len()).map(|_| rng.uniform(0.5, 1.5)).collect();
            let ws = npmath::sum(&w);
            let mut edges = vec![0.0];
            edges.extend(npmath::cumsum(&w).into_iter().map(|c| c / ws));
            let mut g = vec![levels[0]; n];
            for i in 1..levels.len() {
                let (e, tw) = (edges[i], rng.uniform(0.03, 0.08));
                let dl = levels[i] - levels[i - 1];
                for j in 0..n {
                    g[j] += dl * smoothstep((t[j] - e + tw / 2.0) / tw);
                }
            }
            g.iter().map(|&v| {
                let v = if v >= 0.0 || v.is_nan() { v } else { 0.0 };
                if v <= 1.0 || v.is_nan() { v } else { 1.0 }
            }).collect()
        }
        _ => return Err(format!("unknown zoom shape {shape:?}")),
    })
}

/// `heading_profile(q)`: (u at segment midpoints, unwrapped heading, total length).
pub(super) fn heading_profile(q: &[Pt]) -> (Vec<f64>, Vec<f64>, f64) {
    let h: Vec<f64> = q.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect();
    let th = npmath::unwrap(&q.windows(2).map(|w| (w[1].1 - w[0].1).atan2(w[1].0 - w[0].0)).collect::<Vec<_>>());
    let u = cumsum_r0(&h);
    let um = u.windows(2).map(|w| 0.5 * (w[0] + w[1])).collect();
    (um, th, u[u.len() - 1])
}

/// `pace_warp(g, zoom, pace, n)`.
pub(super) fn pace_warp(g: &[f64], zoom: f64, pace: f64, n: usize) -> Vec<f64> {
    let g: Vec<f64> = g.iter().map(|&v| {
        let v = if v >= 0.0 || v.is_nan() { v } else { 0.0 };
        if v <= 1.0 || v.is_nan() { v } else { 1.0 }
    }).collect();
    let w: Vec<f64> = g.iter().map(|&v| pyfloat::pow(zoom, pace * v)).collect();
    let mut tau = cumsum_r0(&w.windows(2).map(|x| 0.5 * (x[1] + x[0])).collect::<Vec<_>>());
    let last = tau[tau.len() - 1];
    for v in tau.iter_mut() {
        *v /= last;
    }
    npmath::interp(&npmath::linspace(0.0, 1.0, n), &tau, &g)
}

/// `rotate(p, c, deg)`: `(p - c) @ R.T + c`.
pub fn rotate(p: &[Pt], c: Pt, deg: f64) -> Vec<Pt> {
    let a = pyfloat::radians(deg);
    let (ca, sa) = (pyfloat::cos(a), pyfloat::sin(a));
    let z: Vec<Pt> = p.iter().map(|q| (q.0 - c.0, q.1 - c.1)).collect();
    matmul_n22(&z, [ca, sa, -sa, ca]).into_iter().map(|q| (q.0 + c.0, q.1 + c.1)).collect()
}

/// The principal axis `np.linalg.eigh(np.cov(q.T))[1][:, -1]`.
pub(super) fn principal_axis(q: &[Pt]) -> Result<Pt, String> {
    let c = accel::cov2(q);
    let (_, v) = accel::eigh2(c)?;
    Ok((v[1], v[3]))
}

#[allow(clippy::too_many_arguments)]
fn steer(mean: &[f64], valley: &[f64], ds: f64, bx: [f64; 4], angle: f64, turn_mm: f64, look_mm: f64, rng: &mut Rng) -> Vec<Pt> {
    let [x0, y0, w, h] = bx;
    let (cx, cy) = (x0 + w / 2.0, y0 + h / 2.0);
    let a = pyfloat::radians(angle);
    let (dx, dy) = (pyfloat::cos(a), pyfloat::sin(a));
    let r = pyfloat::min((w / 2.0 * 0.85) / pyfloat::max(dx.abs(), 1e-9), (h / 2.0 * 0.85) / pyfloat::max(dy.abs(), 1e-9));
    let (mut px, mut py) = (cx - dx * r, cy - dy * r);
    let n = mean.len();
    let mut dval = vec![0.0];
    dval.extend(valley.windows(2).map(|v| v[1] - v[0]));
    let mut psi = a;
    let mut out = Vec::with_capacity(n + 1);
    let lim = ds / turn_mm;
    let m = 0.06 * pyfloat::min(w, h);
    let mut target: Option<Pt> = None;
    let r20 = pyfloat::radians(20.0);
    for i in 0..n {
        out.push((px, py));
        psi += dval[i];
        if target.is_none() {
            let (lx, ly) = (px + look_mm * pyfloat::cos(psi), py + look_mm * pyfloat::sin(psi));
            if !(x0 + m < lx && lx < x0 + w - m && y0 + m < ly && ly < y0 + h - m) {
                let tx = x0 + w * rng.uniform(0.25, 0.75);
                let ty = y0 + h * rng.uniform(0.25, 0.75);
                target = Some((tx, ty));
            }
        }
        if let Some(tg) = target {
            let want = (tg.1 - py).atan2(tg.0 - px);
            let d = pyfloat::fmod(want - psi + std::f64::consts::PI, 2.0 * std::f64::consts::PI) - std::f64::consts::PI;
            psi += pyfloat::max(-lim, pyfloat::min(lim, d));
            if d.abs() < r20 {
                target = None;
            }
        }
        let th = mean[i] + psi;
        px += ds * pyfloat::cos(th);
        py += ds * pyfloat::sin(th);
    }
    out.push((px, py));
    out
}

pub(super) fn thin(n: usize, ds: f64, u: &[f64], ds_max: f64, du_max: f64) -> Vec<usize> {
    let s = |i: usize| i as f64 * ds;
    let mut keep = vec![0];
    let (mut ls, mut lu) = (s(0), u[0]);
    for i in 1..n.saturating_sub(1) {
        if s(i) - ls >= ds_max || u[i] - lu >= du_max {
            keep.push(i);
            ls = s(i);
            lu = u[i];
        }
    }
    keep.push(n - 1);
    keep
}

struct Magnified {
    points: Vec<Pt>,
    zoom: Vec<f64>,
    u: Vec<f64>,
}

#[allow(clippy::too_many_arguments)]
fn magnify(q: &[Pt], g: &[f64], zoom: f64, start: f64, river: f64, far_mm_per_km: f64, channel_w: f64, pace: f64,
           smooth_w: f64, course: &str, bx: [f64; 4], angle: f64, valley_w: f64, turn_mm: f64, max_mm: f64, rng: &mut Rng,
           interp: &str) -> Result<Magnified, String> {
    let (look_mm, step_mm) = (40.0, 0.12);
    let (um, th, ltot) = heading_profile(q);
    let hstep = ltot / (q.len().max(2) - 1) as f64;
    let c = far_mm_per_km / 1000.0;
    let zoom = pyfloat::max(zoom, 1.0);
    let u0 = start * ltot;
    let mut uu = pyfloat::max(pyfloat::min(river * ltot, ltot - u0 - 2.0 * hstep), 10.0 * hstep);
    let gt = pace_warp(g, zoom, pace, 20000);
    let inv: Vec<f64> = gt.iter().map(|&v| 1.0 / pyfloat::pow(zoom, v)).collect();
    let f1 = mean(&inv);
    let mut length_mm = c * uu / f1;
    if length_mm > max_mm {
        uu *= max_mm / length_mm;
        length_mm = max_mm;
    }
    let ds0 = pyfloat::min(step_mm, c * hstep / 3.0);
    let n = (pyfloat::round(length_mm / ds0).max(64) + 1) as usize;
    let ds = length_mm / (n - 1) as f64;
    let zt: Vec<f64> = npmath::interp(&npmath::linspace(0.0, 1.0, n), &npmath::linspace(0.0, 1.0, gt.len()), &gt).into_iter()
        .map(|v| pyfloat::pow(zoom, v)).collect();
    let fc = cumsum_r0(&zt.windows(2).map(|w| 0.5 * (1.0 / w[1] + 1.0 / w[0])).collect::<Vec<_>>());
    let fl = fc[fc.len() - 1];
    let u: Vec<f64> = fc.iter().map(|&f| u0 + uu * f / fl).collect();
    let um_step: Vec<f64> = u.windows(2).map(|w| 0.5 * (w[1] + w[0])).collect();
    let zm: Vec<f64> = zt.windows(2).map(|w| 0.5 * (w[1] + w[0])).collect();
    let theta: Vec<f64> = if interp == "step" {
        let shifted: Vec<f64> = um.iter().map(|x| x - 0.5 * hstep).collect();
        um_step.iter().map(|&x| {
            let r = shifted.partition_point(|&v| v <= x) as i64 - 1;
            th[r.clamp(0, th.len() as i64 - 1) as usize]
        }).collect()
    } else {
        let sig: Vec<f64> = if smooth_w > 0.0 && zoom > 1.0 {
            let lz = zoom.ln();
            zm.iter().map(|&z| smooth_w * channel_w / hstep * z.ln() / lz).collect()
        } else {
            vec![0.0; n - 1]
        };
        let idx = npmath::interp(&sig, &SIGMAS, &(0..9).map(|i| i as f64).collect::<Vec<_>>());
        let stack: Vec<Vec<f64>> = SIGMAS.iter().map(|&s| if s == 0.0 { th.clone() } else { gaussian_filter1d(&th, s, Mode::Nearest) })
            .map(|lv| npmath::interp(&um_step, &um, &lv)).collect();
        (0..um_step.len()).map(|j| {
            let i0 = (idx[j].floor() as i64).clamp(0, 8) as usize;
            let i1 = (i0 + 1).min(8);
            let f = idx[j] - i0 as f64;
            let f = if f >= 0.0 || f.is_nan() { f } else { 0.0 };
            let f = if f <= 1.0 || f.is_nan() { f } else { 1.0 };
            stack[i0][j] * (1.0 - f) + stack[i1][j] * f
        }).collect()
    };
    let pts: Vec<Pt> = match course {
        "free" => {
            let mut pts = vec![(0.0, 0.0)];
            let (mut cx, mut cy) = (0.0, 0.0);
            for (i, &t) in theta.iter().enumerate() {
                let (sx, sy) = (ds * pyfloat::cos(t), ds * pyfloat::sin(t));
                cx = if i == 0 { sx } else { cx + sx };
                cy = if i == 0 { sy } else { cy + sy };
                pts.push((cx, cy));
            }
            let cen = mean0(&pts);
            let ev = principal_axis(&pts.iter().map(|p| (p.0 - cen.0, p.1 - cen.1)).collect::<Vec<_>>())?;
            rotate(&pts, cen, angle - pyfloat::degrees(ev.1.atan2(ev.0)))
        }
        "steer" => {
            let sv = valley_w * channel_w / hstep;
            let valley = npmath::interp(&um_step, &um, &gaussian_filter1d(&th, sv, Mode::Nearest));
            let mean: Vec<f64> = theta.iter().zip(&valley).map(|(a, b)| a - b).collect();
            steer(&mean, &valley, ds, bx, angle, turn_mm, look_mm, rng)
        }
        o => return Err(format!("course must be 'free' or 'steer', got {o:?}")),
    };
    let keep = thin(n, ds, &u, step_mm, hstep / 2.0);
    Ok(Magnified { points: keep.iter().map(|&i| pts[i]).collect(), zoom: keep.iter().map(|&i| zt[i]).collect(),
                   u: keep.iter().map(|&i| u[i]).collect() })
}

/// `shrink_fit(points, box, grow)`: (points, k, offset).
pub(super) fn shrink_fit(p: &[Pt], bx: [f64; 4], grow: bool) -> (Vec<Pt>, f64, Pt) {
    let [x0, y0, w, h] = bx;
    let (mut lo, mut hi) = ((f64::INFINITY, f64::INFINITY), (f64::NEG_INFINITY, f64::NEG_INFINITY));
    for q in p {
        lo = (lo.0.min(q.0), lo.1.min(q.1));
        hi = (hi.0.max(q.0), hi.1.max(q.1));
    }
    let mut k = pyfloat::min(w / pyfloat::max(hi.0 - lo.0, 1e-9), h / pyfloat::max(hi.1 - lo.1, 1e-9));
    if !grow {
        k = pyfloat::min(k, 1.0);
    }
    let off = (x0 + w / 2.0 - (lo.0 + hi.0) / 2.0 * k, y0 + h / 2.0 - (lo.1 + hi.1) / 2.0 * k);
    (p.iter().map(|q| (q.0 * k + off.0, q.1 * k + off.1)).collect(), k, off)
}

fn arclen(q: &[Pt]) -> Vec<f64> {
    cumsum_r0(&q.windows(2).map(|w| {
        let (dx, dy) = (w[1].0 - w[0].0, w[1].1 - w[0].1);
        (dx * dx + dy * dy).sqrt()
    }).collect::<Vec<_>>())
}

fn ptpx(p: &[Pt]) -> f64 {
    let (mut lo, mut hi) = (f64::INFINITY, f64::NEG_INFINITY);
    for q in p {
        lo = lo.min(q.0);
        hi = hi.max(q.0);
    }
    hi - lo
}

/// `window_frames(q, ...)`: (points, zoom, u along the stem) per frame.
#[allow(clippy::too_many_arguments)]
fn window_frames(q: &[Pt], frames: i64, zoom: f64, start: f64, span_w: f64, channel_w: f64, bx: [f64; 4], angle: f64, pan: f64)
                 -> Result<Vec<(Vec<Pt>, f64, Vec<f64>)>, String> {
    let [x0, y0, w, h] = bx;
    let (_, _, ltot) = heading_profile(q);
    let u = arclen(q);
    let w0 = span_w * channel_w;
    let uc0 = start * ltot + w0 / 2.0;
    let far: Vec<Pt> = (0..q.len()).filter(|&i| u[i] >= uc0 - w0 / 2.0 && u[i] <= uc0 + w0 / 2.0).map(|i| q[i]).collect();
    let fm = mean0(&far);
    let ev = principal_axis(&far.iter().map(|p| (p.0 - fm.0, p.1 - fm.1)).collect::<Vec<_>>())?;
    let rot = angle - pyfloat::degrees(ev.1.atan2(ev.0));
    let s0 = 0.96 * w / pyfloat::max(ptpx(&rotate(&far, fm, rot)), 1e-9);
    let kk = frames.max(1);
    let centre = (x0 + w / 2.0, y0 + h / 2.0);
    let xs: Vec<f64> = q.iter().map(|p| p.0).collect();
    let ys: Vec<f64> = q.iter().map(|p| p.1).collect();
    let mut out = Vec::new();
    for k in 0..kk {
        let f = k as f64 / (kk - 1).max(1) as f64;
        let zk = pyfloat::pow(zoom, f);
        let wk = w0 / zk;
        let uc = pyfloat::min(pyfloat::max(uc0 + pan * w0 * f, wk / 2.0), ltot - wk / 2.0);
        let pc = (npmath::interp(&[uc], &u, &xs)[0], npmath::interp(&[uc], &u, &ys)[0]);
        let scale = s0 * zk;
        let mut half = wk / 2.0;
        let mut seg: Vec<Pt> = Vec::new();
        let mut us: Vec<f64> = Vec::new();
        for _ in 0..60 {
            let sel: Vec<usize> = (0..q.len()).filter(|&i| u[i] >= uc - half && u[i] <= uc + half).collect();
            let pts: Vec<Pt> = sel.iter().map(|&i| q[i]).collect();
            seg = rotate(&pts, pc, rot).into_iter().map(|p| ((p.0 - pc.0) * scale, (p.1 - pc.1) * scale)).collect();
            us = sel.iter().map(|&i| u[i]).collect();
            let fits = seg.iter().map(|p| p.0.abs()).fold(f64::NEG_INFINITY, f64::max) <= w / 2.0 * 0.99
                && seg.iter().map(|p| p.1.abs()).fold(f64::NEG_INFINITY, f64::max) <= h / 2.0 * 0.99;
            if seg.len() < 4 || fits {
                break;
            }
            half *= 0.95;
        }
        out.push((seg.into_iter().map(|p| (p.0 + centre.0, p.1 + centre.1)).collect(), zk, us));
    }
    Ok(out)
}

/// `stem(ctx, stems, tile, rank)`: (segment, channel width m, points m) from the frozen library entry.
pub(super) fn stem(ctx: &Ctx, stems: Option<&str>, tile: &str, rank: i64) -> Result<(f64, Vec<Pt>), String> {
    if let Some(id) = stems {
        let fz = library::load_river_stems(ctx.lib, id)?;
        if let Some(&n) = fz.n.get(tile) {
            if let Some((_, wm, q)) = fz.stems.get(&(tile.to_string(), rank.min(n - 1))) {
                return Ok((*wm, q.clone()));
            }
        }
    }
    Err(format!("oehlen_found_river: stem {tile}#{rank} is not frozen in river_stems/{}", stems.unwrap_or("None")))
}

/// The `river_zoom` voice.
pub fn river_zoom(ctx: &Ctx, v: &Map<String, Value>) -> Result<Vec<Mark>, String> {
    let f = |k: &str| v[k].as_f64().unwrap();
    let st = |k: &str| v[k].as_str().unwrap();
    let (wm, q) = stem(ctx, v.get("stems").and_then(Value::as_str), st("tile"), v["rank"].as_i64().unwrap())?;
    let bx = ctx.box_;
    if st("mode") == "window" {
        let fr = window_frames(&q, v["frames"].as_i64().unwrap(), f("zoom"), f("start"), f("span_w"), wm, bx, f("angle"), f("pan"))?;
        return Ok(fr.into_iter().map(|(p, z, u)| {
            let n = p.len();
            let mut m = Mark::new(p);
            m.ch.insert("zoom".into(), vec![z; n]);
            m.ch.insert("u_km".into(), u.iter().map(|x| x / 1000.0).collect());
            m.fit = Some((1.0, (0.0, 0.0)));
            m
        }).collect());
    }
    let schedule = st("schedule");
    let g = zoom_shape(schedule, 4000, &mut ctx.rng(&[Tag::Str("schedule"), Tag::Str(schedule)]), v["recur"].as_i64().unwrap())?;
    let course = st("course");
    let r = magnify(&q, &g, f("zoom"), f("start"), f("river"), f("far_mm_per_km"), wm, f("pace"), f("smooth_w"), course, bx,
                    f("angle"), f("valley_w"), f("turn_mm"), f("max_mm"), &mut ctx.rng(&[Tag::Str("steer")]), st("heading"))?;
    let (pts, k, off) = shrink_fit(&r.points, bx, course == "free");
    let mut m = Mark::new(pts);
    m.ch.insert("zoom".into(), r.zoom);
    m.ch.insert("u_km".into(), r.u.iter().map(|x| x / 1000.0).collect());
    m.fit = Some((k, off));
    Ok(vec![m])
}
