//! `lineart_edges` and `lineart_hatch` <- axibridge/sources/lineart_edges.py,
//! lineart_hatch.py and their engine `_lineart.py` (numpy + scipy.ndimage).
//!
//! Every step is written in Python's arithmetic order, on the crate's numpy /
//! scipy models (RESULTS-rsline.md):
//!
//! * `gaussian_filter` / `gaussian_filter1d` (mode `reflect`, truncate 4):
//!   `gesture::scipy`.
//! * `np.tanh`: numpy's own kernel, `gesture::npmath::np_tanh` (libm's differs).
//! * `np.gradient`: `(f[i+1] - f[i-1]) / 2.0`, one-sided `f[1] - f[0]` at the edges.
//! * `np.mod` (float): `npy_divmod`'s remainder (C `fmod`, then the sign fix).
//! * `np.convolve` of a stroke with its (<= 11 tap) box kernel: numpy's
//!   `small_correlate`, `s += d * k` from 0, FMA-contracted in the wheel (measured:
//!   0 of 37,000 outputs differ fused, 7,671 unfused).
//! * `raw @ prev_dir` and `np.linalg.norm`: Accelerate's `cblas_ddot`
//!   (`gesture::accel`), as numpy calls it.
//! * `distance_transform_edt`: exact integer EDT (`gesture::scipy`); on a mask with
//!   no zero, scipy's feature transform is left at (-1, 0), so the distance is
//!   `sqrt((y + 1)^2 + x^2)` (measured on 5 shapes), reproduced here.
//! * `default_rng(seed)`: `gesture::nprandom` (`uniform`, `integers`, `standard_normal`).
//! * Python `math.hypot`, builtin `sum`, `round`, `//`: `pyfloat`.

use std::f64::consts::{FRAC_PI_2, PI};

use crate::geom::{PathDocument, Pt};
use crate::gesture::accel;
use crate::gesture::npmath::{hypot as np_hypot, np_tanh};
use crate::gesture::nprandom::Rng;
use crate::gesture::scipy::{distance_transform_edt, gaussian_filter1d, gaussian_filter2d, Mode};
use crate::image::tone::{apply_value, Tone};
use crate::modules::image_threshold::read_tone_tail;
use crate::modules::pixelgen::{luma_grid, pixel_doc, PixelGen};
use crate::params::{ge_le, FromParams, Params};
use crate::pyfloat::{cos, degrees, floordiv, hypot, max, min, radians, sin, sum};
use crate::registry::SourceModule;

type Line = Vec<Pt>;

/// `AXENGINE_RSLINE=0`: neither id is registered, so every caller falls back to
/// the Python door.
pub fn enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ON.get_or_init(|| {
        std::env::var("AXENGINE_RSLINE")
            .map(|v| !matches!(v.trim().to_ascii_lowercase().as_str(), "0" | "false" | "off" | "no"))
            .unwrap_or(true)
    })
}

// -- numpy element-wise pieces ------------------------------------------------

/// `np.mod(a, b)` for float64 (`npy_divmod`'s remainder).
#[inline]
fn np_mod(a: f64, b: f64) -> f64 {
    let m = a % b; // C fmod
    if b == 0.0 {
        return m;
    }
    if m != 0.0 {
        if (b < 0.0) != (m < 0.0) { m + b } else { m }
    } else {
        0.0f64.copysign(b)
    }
}

/// `_wrap_half_pi(a)`: `np.mod(a + pi/2, pi) - pi/2`.
#[inline]
fn wrap_half_pi(a: f64) -> f64 {
    np_mod(a + FRAC_PI_2, PI) - FRAC_PI_2
}

/// `gy, gx = np.gradient(f)` of a C-order (h, w) grid, h, w >= 2.
fn gradient(f: &[f64], h: usize, w: usize) -> (Vec<f64>, Vec<f64>) {
    let mut gy = vec![0.0; h * w];
    let mut gx = vec![0.0; h * w];
    for y in 0..h {
        for x in 0..w {
            let i = y * w + x;
            gy[i] = if y == 0 {
                (f[i + w] - f[i]) / 1.0
            } else if y == h - 1 {
                (f[i] - f[i - w]) / 1.0
            } else {
                (f[i + w] - f[i - w]) / 2.0
            };
            gx[i] = if x == 0 {
                (f[i + 1] - f[i]) / 1.0
            } else if x == w - 1 {
                (f[i] - f[i - 1]) / 1.0
            } else {
                (f[i + 1] - f[i - 1]) / 2.0
            };
        }
    }
    (gy, gx)
}

fn gauss(a: &[f64], h: usize, w: usize, sigma: f64) -> Vec<f64> {
    gaussian_filter2d(a, h, w, sigma, Mode::Reflect)
}

/// `distance_transform_edt(m)`, including scipy's answer for a mask with no zero.
fn edt(m: &[bool], h: usize, w: usize) -> Vec<f64> {
    if m.iter().all(|&b| b) {
        let mut out = vec![0.0; h * w];
        for y in 0..h {
            for x in 0..w {
                let (dy, dx) = ((y + 1) as i64, x as i64);
                out[y * w + x] = ((dy * dy + dx * dx) as f64).sqrt();
            }
        }
        return out;
    }
    distance_transform_edt(m, h, w)
}

// -- 1. flow_field ---------------------------------------------------------

/// `flow_field(luma, smooth_px)`: edge-tangent angle per pixel, in [-pi/2, pi/2).
pub fn flow_field(luma: &[f64], h: usize, w: usize, smooth_px: f64) -> Vec<f64> {
    if h * w == 0 || h.min(w) < 2 {
        return vec![0.0; h * w];
    }
    let (gy, gx) = gradient(luma, h, w);
    let xx: Vec<f64> = gx.iter().map(|g| g * g).collect();
    let xy: Vec<f64> = gx.iter().zip(&gy).map(|(a, b)| a * b).collect();
    let yy: Vec<f64> = gy.iter().map(|g| g * g).collect();
    let (jxx, (jxy, jyy)) = rayon::join(|| gauss(&xx, h, w, smooth_px),
                                        || rayon::join(|| gauss(&xy, h, w, smooth_px), || gauss(&yy, h, w, smooth_px)));
    (0..h * w)
        .map(|i| {
            let grad = 0.5 * (2.0 * jxy[i]).atan2(jxx[i] - jyy[i]);
            let t = wrap_half_pi(grad + FRAC_PI_2);
            if jxx[i] + jyy[i] < 1e-9 { 0.0 } else { t }
        })
        .collect()
}

// -- 2. edge maps --------------------------------------------------------------

/// `xdog(luma, sigma, k=1.6, tau=0.98, sharpness, threshold)`: a bool ink mask.
pub fn xdog(luma: &[f64], h: usize, w: usize, sigma: f64, sharpness: f64, threshold: f64) -> Vec<bool> {
    if h * w == 0 {
        return Vec::new();
    }
    let (k, tau) = (1.6, 0.98);
    let sigma = max(sigma, 1e-3);
    let (g1, g2) = rayon::join(|| gauss(luma, h, w, sigma), || gauss(luma, h, w, sigma * k));
    let cutoff = 1.0 - threshold;
    g1.iter()
        .zip(&g2)
        .map(|(a, b)| {
            let d = (a - tau * b) / 255.0;
            let response = if d < 0.0 { 1.0 + np_tanh(sharpness * d) } else { 1.0 };
            response < cutoff
        })
        .collect()
}

/// `sobel_edges(luma, threshold)`: gradient magnitude above a fraction of its peak.
pub fn sobel_edges(luma: &[f64], h: usize, w: usize, threshold: f64) -> Vec<bool> {
    if h * w == 0 {
        return Vec::new();
    }
    let (gy, gx) = gradient(luma, h, w);
    let mag: Vec<f64> = gx.iter().zip(&gy).map(|(&a, &b)| np_hypot(a, b)).collect();
    let peak = mag.iter().copied().fold(f64::NEG_INFINITY, f64::max);
    if peak <= 0.0 {
        return vec![false; h * w];
    }
    let cut = threshold * peak;
    mag.iter().map(|&m| m > cut).collect()
}

/// `dark_mass(luma, cut, soften_px)`.
pub fn dark_mass(luma: &[f64], h: usize, w: usize, cut: f64, soften_px: f64) -> Vec<bool> {
    gauss(luma, h, w, soften_px).iter().map(|&v| v < cut).collect()
}

/// `thin_mask(mask)`: Zhang-Suen thinning, both subpasses per iteration.
pub fn thin_mask(mask: &[bool], h: usize, w: usize) -> Vec<bool> {
    let mut img = mask.to_vec();
    if !img.iter().any(|&b| b) {
        return img;
    }
    // the ink pixels still standing (thinning only ever removes)
    let mut live: Vec<usize> = (0..h * w).filter(|&i| img[i]).collect();
    let mut doomed: Vec<usize> = Vec::new();
    loop {
        let mut changed = false;
        for step in 0..2 {
            doomed.clear();
            let at = |img: &[bool], y: i64, x: i64| -> bool {
                y >= 0 && x >= 0 && (y as usize) < h && (x as usize) < w && img[y as usize * w + x as usize]
            };
            for &i in &live {
                if !img[i] {
                    continue;
                }
                let (y, x) = ((i / w) as i64, (i % w) as i64);
                let p2 = at(&img, y - 1, x);
                let p3 = at(&img, y - 1, x + 1);
                let p4 = at(&img, y, x + 1);
                let p5 = at(&img, y + 1, x + 1);
                let p6 = at(&img, y + 1, x);
                let p7 = at(&img, y + 1, x - 1);
                let p8 = at(&img, y, x - 1);
                let p9 = at(&img, y - 1, x - 1);
                let ring = [p2, p3, p4, p5, p6, p7, p8, p9];
                let b = ring.iter().filter(|&&v| v).count();
                let a = (0..8).filter(|&k| !ring[k] && ring[(k + 1) % 8]).count();
                let corners = if step == 0 {
                    !(p2 && p4 && p6) && !(p4 && p6 && p8)
                } else {
                    !(p2 && p4 && p8) && !(p2 && p6 && p8)
                };
                if (2..=6).contains(&b) && a == 1 && corners {
                    doomed.push(i);
                }
            }
            if !doomed.is_empty() {
                for &i in &doomed {
                    img[i] = false;
                }
                changed = true;
            }
        }
        if !changed {
            return img;
        }
        live.retain(|&i| img[i]);
    }
}

// -- 3. trace ------------------------------------------------------------------

/// `_dots(edge_map, vertical)`: run midpoints per scan line.
fn dots(m: &[bool], h: usize, w: usize, vertical: bool) -> Vec<Vec<i64>> {
    let (outer, inner) = if vertical { (h, w) } else { (w, h) };
    let at = |s: usize, i: usize| if vertical { m[s * w + i] } else { m[i * w + s] };
    (0..outer)
        .map(|s| {
            let mut row = Vec::new();
            let mut i = 0;
            while i < inner {
                if at(s, i) {
                    let i0 = i;
                    while i < inner && at(s, i) {
                        i += 1;
                    }
                    row.push(((i0 + i - 1) / 2) as i64);
                } else {
                    i += 1;
                }
            }
            row
        })
        .collect()
}

/// `_connect(dots, vertical, tol=2)`. A row's dots are strictly increasing, so the
/// `open_ends[(s, c)]` dict is one index per dot of the previous row.
fn connect(dots: &[Vec<i64>], vertical: bool) -> Vec<Line> {
    let tol = 2i64;
    let mut contours: Vec<Line> = Vec::new();
    let mut prev_idx: Vec<usize> = Vec::new();
    let empty: Vec<i64> = Vec::new();
    for (s, row) in dots.iter().enumerate() {
        let prev = if s > 0 { &dots[s - 1] } else { &empty };
        let mut cur_idx = Vec::with_capacity(row.len());
        for &c in row {
            let (mut closest, mut cdist) = (None, tol + 1);
            for (k, &c0) in prev.iter().enumerate() {
                let d = (c - c0).abs();
                if d < cdist {
                    closest = Some(k);
                    cdist = d;
                }
            }
            let pt: Pt = if vertical { (c as f64, s as f64) } else { (s as f64, c as f64) };
            let idx = match closest {
                Some(k) if cdist <= tol => {
                    let idx = prev_idx[k];
                    contours[idx].push(pt);
                    idx
                }
                _ => {
                    contours.push(vec![pt]);
                    contours.len() - 1
                }
            };
            cur_idx.push(idx);
        }
        prev_idx = cur_idx;
    }
    contours
}

/// Python `int(round(v))` for the traced (integer-valued or smoothed) coordinates.
#[inline]
fn iround(v: f64) -> i64 {
    v.round_ties_even() as i64
}

/// `_dedupe_v_against_h(h_lines, v_lines, w, h, radius=1.5, coverage=0.6)`.
fn dedupe_v_against_h(h_lines: &[Line], v_lines: Vec<Line>, w: usize, h: usize) -> Vec<Line> {
    if h_lines.is_empty() || v_lines.is_empty() {
        return v_lines;
    }
    let mut free = vec![true; h * w];
    let mut any = false;
    for line in h_lines {
        for &(x, y) in line {
            let (xi, yi) = (iround(x), iround(y));
            if 0 <= xi && (xi as usize) < w && 0 <= yi && (yi as usize) < h {
                free[yi as usize * w + xi as usize] = false;
                any = true;
            }
        }
    }
    if !any {
        return v_lines;
    }
    let dist = edt(&free, h, w);
    v_lines
        .into_iter()
        .filter(|line| {
            if line.is_empty() {
                return false;
            }
            let near = line
                .iter()
                .filter(|&&(x, y)| {
                    let (xi, yi) = (iround(x), iround(y));
                    0 <= xi && (xi as usize) < w && 0 <= yi && (yi as usize) < h && dist[yi as usize * w + xi as usize] <= 1.5
                })
                .count();
            (near as f64 / line.len() as f64) < 0.6
        })
        .collect()
}

#[inline]
fn unit(dx: f64, dy: f64) -> Option<(f64, f64)> {
    let n = hypot(dx, dy);
    if n > 1e-9 { Some((dx / n, dy / n)) } else { None }
}

fn fwd_end(p: &[Pt]) -> Option<(f64, f64)> {
    let a = p[p.len().saturating_sub(4)];
    let b = p[p.len() - 1];
    unit(b.0 - a.0, b.1 - a.1)
}

fn fwd_start(p: &[Pt]) -> Option<(f64, f64)> {
    let a = p[0];
    let b = p[(p.len() - 1).min(3)];
    unit(b.0 - a.0, b.1 - a.1)
}

#[inline]
fn angle_deg(a: (f64, f64), b: (f64, f64)) -> f64 {
    let dot = max(-1.0, min(1.0, a.0 * b.0 + a.1 * b.1));
    degrees(dot.acos())
}

/// `_join_ends(strokes, join_angle_deg, tol_px=4.0)`: one greedy pass. A candidate
/// end farther than `tol_px` on either axis cannot pass `d <= best_d` (`hypot` is
/// at least the larger leg), so it is skipped before the `hypot`; nothing else changes.
fn join_ends(strokes: Vec<Line>, join_angle_deg: f64) -> Vec<Line> {
    let tol = 4.0;
    let mut strokes: Vec<Line> = strokes.into_iter().filter(|s| !s.is_empty()).collect();
    let n = strokes.len();
    let mut used = vec![false; n];
    for i in 0..n {
        if used[i] {
            continue;
        }
        let Some(di) = fwd_end(&strokes[i]) else { continue };
        let ei = *strokes[i].last().unwrap();
        let (mut best_j, mut best_rev, mut best_d) = (usize::MAX, false, tol);
        for j in 0..n {
            if j == i || used[j] {
                continue;
            }
            let sj = strokes[j][0];
            if (ei.0 - sj.0).abs() <= tol && (ei.1 - sj.1).abs() <= tol {
                if let Some(dj) = fwd_start(&strokes[j]) {
                    let d = hypot(ei.0 - sj.0, ei.1 - sj.1);
                    if d <= best_d && angle_deg(di, dj) <= join_angle_deg {
                        (best_j, best_rev, best_d) = (j, false, d);
                    }
                }
            }
            let ej = *strokes[j].last().unwrap();
            if (ei.0 - ej.0).abs() <= tol && (ei.1 - ej.1).abs() <= tol {
                if let Some(dje) = fwd_end(&strokes[j]) {
                    let d = hypot(ei.0 - ej.0, ei.1 - ej.1);
                    if d <= best_d && angle_deg(di, (-dje.0, -dje.1)) <= join_angle_deg {
                        (best_j, best_rev, best_d) = (j, true, d);
                    }
                }
            }
        }
        if best_j != usize::MAX {
            let mut tail = std::mem::take(&mut strokes[best_j]);
            if best_rev {
                tail.reverse();
            }
            strokes[i].extend(tail);
            used[best_j] = true;
        }
    }
    strokes.into_iter().zip(used).filter(|(_, u)| !u).map(|(s, _)| s).collect()
}

/// `_smooth_line(pts, smooth)`: box moving average, endpoints pinned.
fn smooth_line(pts: Line, smooth: f64) -> Line {
    let n = pts.len();
    if smooth <= 0.0 || n < 3 {
        return pts;
    }
    // max(1, min(int(round(smooth * 5)), (n - 1) // 2))
    let window = 1i64.max(((smooth * 5.0).round_ties_even() as i64).min(((n - 1) / 2) as i64)) as usize;
    let nk = 2 * window + 1;
    let k = 1.0 / nk as f64;
    let conv = |v: &dyn Fn(usize) -> f64| -> Vec<f64> {
        let padded: Vec<f64> = (0..n + 2 * window)
            .map(|i| v((i as i64 - window as i64).clamp(0, n as i64 - 1) as usize))
            .collect();
        (0..n)
            .map(|i| {
                let mut s = 0.0f64;
                for j in 0..nk {
                    s = padded[i + j].mul_add(k, s);
                }
                s
            })
            .collect()
    };
    let mut xs = conv(&|i| pts[i].0);
    let mut ys = conv(&|i| pts[i].1);
    xs[0] = pts[0].0;
    ys[0] = pts[0].1;
    xs[n - 1] = pts[n - 1].0;
    ys[n - 1] = pts[n - 1].1;
    xs.into_iter().zip(ys).collect()
}

fn arc_len(p: &[Pt]) -> f64 {
    sum((0..p.len().saturating_sub(1)).map(|i| hypot(p[i + 1].0 - p[i].0, p[i + 1].1 - p[i].1)))
}

/// `trace(edge_map, join_angle_deg, min_len_px, smooth)`.
pub fn trace(m: &[bool], h: usize, w: usize, join_angle_deg: f64, min_len_px: f64, smooth: f64) -> Vec<Line> {
    if h * w == 0 || !m.iter().any(|&b| b) {
        return Vec::new();
    }
    let (hd, vd) = rayon::join(|| dots(m, h, w, false), || dots(m, h, w, true));
    let h_lines: Vec<Line> = connect(&hd, false).into_iter().filter(|c| c.len() >= 2).collect();
    let v_lines: Vec<Line> = connect(&vd, true).into_iter().filter(|c| c.len() >= 2).collect();
    let v_lines = dedupe_v_against_h(&h_lines, v_lines, w, h);
    let mut all = h_lines;
    all.extend(v_lines);
    let strokes = join_ends(all, join_angle_deg);
    strokes
        .into_iter()
        .map(|s| smooth_line(s, smooth))
        .filter(|s| arc_len(s) >= min_len_px)
        .collect()
}

// -- 4. streamlines --------------------------------------------------------------

/// `_Occupancy(cell)`: points bucketed by `int(x // cell)`. The callers only ever
/// ask `near(x, y, r) < r`, so `near_lt` answers that, stopping at the first
/// point closer than `r` (the minimum is below `r` then); a point `r` or more
/// away on either axis is never closer, so its `hypot` is skipped.
struct Occupancy {
    cell: f64,
    gw: i64,
    gh: i64,
    buckets: Vec<Vec<Pt>>,
}

impl Occupancy {
    fn new(cell: f64, w: usize, h: usize) -> Occupancy {
        let cell = max(cell, 1e-3);
        let gw = floordiv(w as f64, cell) as i64 + 1;
        let gh = floordiv(h as f64, cell) as i64 + 1;
        Occupancy { cell, gw, gh, buckets: vec![Vec::new(); (gw * gh) as usize] }
    }

    #[inline]
    fn key(&self, x: f64, y: f64) -> (i64, i64) {
        (floordiv(x, self.cell) as i64, floordiv(y, self.cell) as i64)
    }

    fn near_lt(&self, x: f64, y: f64, radius: f64) -> bool {
        let (kx, ky) = self.key(x, y);
        let r = (radius / self.cell).ceil() as i64 + 1;
        for bx in (kx - r).max(0)..=(kx + r).min(self.gw - 1) {
            for by in (ky - r).max(0)..=(ky + r).min(self.gh - 1) {
                for &(px, py) in &self.buckets[(by * self.gw + bx) as usize] {
                    let (dx, dy) = (px - x, py - y);
                    if dx.abs() >= radius || dy.abs() >= radius {
                        continue;
                    }
                    if hypot(dx, dy) < radius {
                        return true;
                    }
                }
            }
        }
        false
    }

    /// Every stamped point is on the canvas (`grow` checks before it keeps one).
    fn add(&mut self, x: f64, y: f64) {
        let (kx, ky) = self.key(x, y);
        assert!(0 <= kx && kx < self.gw && 0 <= ky && ky < self.gh, "lineart occupancy: a point off the canvas");
        self.buckets[(ky * self.gw + kx) as usize].push((x, y));
    }
}

struct Grid<'a> {
    v: &'a [f64],
    w: usize,
    h: usize,
}

impl Grid<'_> {
    /// `_sample(grid, x, y)`: floor lookup, None outside.
    #[inline]
    fn sample(&self, x: f64, y: f64) -> Option<f64> {
        let (xi, yi) = (x.floor(), y.floor());
        if 0.0 <= xi && xi < self.w as f64 && 0.0 <= yi && yi < self.h as f64 {
            Some(self.v[yi as usize * self.w + xi as usize])
        } else {
            None
        }
    }
}

struct Pass<'a> {
    norm: Grid<'a>,
    field: Option<Grid<'a>>,
    lo: f64,
    hi: f64,
    spacing_px: f64,
    max_len_px: f64,
    fixed_angle: f64,
}

impl Pass<'_> {
    #[inline]
    fn spacing_fn(&self, t: f64) -> f64 {
        self.spacing_px * (1.0 - t) + (self.spacing_px / 2.5) * t
    }

    #[inline]
    fn t_of(&self, v: f64) -> f64 {
        if self.hi <= self.lo { 0.0 } else { max(0.0, min(1.0, (v - self.lo) / (self.hi - self.lo))) }
    }

    #[inline]
    fn angle(&self, x: f64, y: f64) -> Option<f64> {
        match &self.field {
            None => Some(self.fixed_angle),
            Some(f) => f.sample(x, y),
        }
    }

    fn grow(&self, sx: f64, sy: f64, sign: f64, occ: &Occupancy) -> Line {
        let (w, h) = (self.norm.w as f64, self.norm.h as f64);
        let step = 1.0;
        let mut pts = Vec::new();
        let (mut x, mut y) = (sx, sy);
        let mut prev_dir: Option<[f64; 2]> = None;
        let mut length = 0.0;
        let limit = self.max_len_px / 2.0;
        while length < limit {
            if !(0.0 <= x && x < w && 0.0 <= y && y < h) {
                break;
            }
            let Some(v) = self.norm.sample(x, y) else { break };
            if !(self.lo <= v && v <= self.hi) {
                break;
            }
            let sp = self.spacing_fn(self.t_of(v));
            if occ.near_lt(x, y, sp) {
                break;
            }
            pts.push((x, y));
            let Some(ang) = self.angle(x, y) else { break };
            let raw = [cos(ang), sin(ang)];
            let vdir = match prev_dir {
                None => [raw[0] * sign, raw[1] * sign],
                Some(p) => {
                    if accel::dot(&raw, &p) >= 0.0 { raw } else { [-raw[0], -raw[1]] }
                }
            };
            let (mx, my) = (x + 0.5 * step * vdir[0], y + 0.5 * step * vdir[1]);
            let ang2 = if 0.0 <= mx && mx < w && 0.0 <= my && my < h { self.angle(mx, my) } else { None };
            let vdir2 = match ang2 {
                None => vdir,
                Some(a2) => {
                    let raw2 = [cos(a2), sin(a2)];
                    if accel::dot(&raw2, &vdir) >= 0.0 { raw2 } else { [-raw2[0], -raw2[1]] }
                }
            };
            let (nx, ny) = (x + step * vdir2[0], y + step * vdir2[1]);
            length += hypot(nx - x, ny - y);
            let nv = accel::norm(&vdir2);
            prev_dir = Some(if nv > 1e-12 { [vdir2[0] / nv, vdir2[1] / nv] } else { vdir2 });
            x = nx;
            y = ny;
        }
        pts
    }

    /// `_integrate`: both directions from the seed, the backward half reversed.
    fn integrate(&self, sx: f64, sy: f64, occ: &Occupancy) -> Line {
        let fwd = self.grow(sx, sy, 1.0, occ);
        let bwd = self.grow(sx, sy, -1.0, occ);
        let mut out: Line = bwd.into_iter().skip(1).rev().collect();
        out.extend(fwd);
        out
    }

    /// `_grow_pass`: jittered row-major seeds, each accepted line stamped at once.
    fn grow_pass(&self, rng: &mut Rng, occ: &mut Occupancy) -> Vec<Line> {
        let (w, h) = (self.norm.w as f64, self.norm.h as f64);
        let grid = max(self.spacing_px, 1.0);
        let mut lines = Vec::new();
        let mut y = 0.0;
        while y < h {
            let mut x = 0.0;
            while x < w {
                let jx = x + rng.uniform(-grid / 2.0, grid / 2.0);
                let jy = y + rng.uniform(-grid / 2.0, grid / 2.0);
                if let Some(v) = self.norm.sample(jx, jy) {
                    if self.lo <= v && v <= self.hi {
                        let sp = self.spacing_fn(self.t_of(v));
                        if !occ.near_lt(jx, jy, sp) {
                            let line = self.integrate(jx, jy, occ);
                            if line.len() >= 2 {
                                for &(px, py) in &line {
                                    occ.add(px, py);
                                }
                                lines.push(line);
                            }
                        }
                    }
                }
                x += grid;
            }
            y += grid;
        }
        lines
    }
}

/// `_dash_line(pts, dash, rng)`.
fn dash_line(pts: Line, dash: f64, rng: &mut Rng) -> Vec<Line> {
    let n = pts.len() as i64;
    let min_seg = 3i64;
    if dash <= 0.0 || n < 2 * min_seg {
        return vec![pts];
    }
    let mut segments = Vec::new();
    let mut i = 0i64;
    let max_seg = min_seg.max((n as f64 * (1.0 - dash)).round_ties_even() as i64);
    while i < n {
        let seg_len = if max_seg > min_seg { rng.integers_range(min_seg, max_seg + 1) } else { min_seg };
        let j = n.min(i + seg_len);
        if j - i >= min_seg {
            segments.push(pts[i as usize..j as usize].to_vec());
        }
        let gap = rng.integers_range(1, 2i64.max((seg_len as f64 * dash).round_ties_even() as i64 + 2));
        i = j + gap;
    }
    if segments.is_empty() { vec![pts] } else { segments }
}

pub struct Hatching<'a> {
    pub direction_fixed: bool,
    pub angle_deg: f64,
    pub cross_hatch: bool,
    pub dash: f64,
    pub field: &'a [f64],
}

/// `streamlines(darkness, field, band, spacing_px, max_len_px, seed, ...)`.
pub fn streamlines(darkness: &[f64], h: usize, w: usize, band: (f64, f64), spacing_px: f64, max_len_px: f64,
                   seed: i64, o: &Hatching) -> Vec<Line> {
    if h * w == 0 {
        return Vec::new();
    }
    let (lo, hi) = (min(band.0, band.1), max(band.0, band.1));
    let (lo, hi) = (max(0.0, min(1.0, lo)), max(0.0, min(1.0, hi)));
    let norm: Vec<f64> = darkness.iter().map(|d| d / 255.0).collect();
    let spacing_px = max(spacing_px, 0.5);
    let mut rng = Rng::from_int(seed as u128);
    let is_flow = !o.direction_fixed;
    let fixed_angle = radians(o.angle_deg);
    if is_flow && o.field.is_empty() {
        return Vec::new();
    }
    let cell = max(spacing_px / 2.0, 1.0);
    fn mk<'a>(norm: &'a [f64], field: Option<&'a [f64]>, w: usize, h: usize, lo: f64, hi: f64, spacing_px: f64,
              max_len_px: f64, fixed_angle: f64) -> Pass<'a> {
        Pass { norm: Grid { v: norm, w, h }, field: field.map(|v| Grid { v, w, h }), lo, hi, spacing_px, max_len_px,
               fixed_angle }
    }
    let pass = |field, fixed_angle| mk(&norm, field, w, h, lo, hi, spacing_px, max_len_px, fixed_angle);
    let mut occ = Occupancy::new(cell, w, h);
    let mut lines = pass(if is_flow { Some(o.field) } else { None }, fixed_angle).grow_pass(&mut rng, &mut occ);
    if o.cross_hatch {
        let mut occ2 = Occupancy::new(cell, w, h);
        if is_flow {
            let perp: Vec<f64> = o.field.iter().map(|&f| wrap_half_pi(f + FRAC_PI_2)).collect();
            lines.extend(pass(Some(&perp), fixed_angle).grow_pass(&mut rng, &mut occ2));
        } else {
            lines.extend(pass(None, fixed_angle + PI / 2.0).grow_pass(&mut rng, &mut occ2));
        }
    }
    if o.dash > 0.0 {
        let mut dashed = Vec::new();
        for ln in lines {
            dashed.extend(dash_line(ln, o.dash, &mut rng));
        }
        lines = dashed;
    }
    lines
}

// -- 5. hand -----------------------------------------------------------------------

/// `hand(lines, edge_map, tight, loose, wobble_scale, seed)`.
pub fn hand(lines: Vec<Line>, edge: &[bool], h: usize, w: usize, tight: f64, loose: f64, wobble: f64,
            seed: i64) -> Vec<Line> {
    if wobble == 0.0 || lines.is_empty() {
        return lines;
    }
    let dist = if h * w > 0 {
        let inv: Vec<bool> = edge.iter().map(|&b| !b).collect();
        Some(edt(&inv, h, w))
    } else {
        None
    };
    let mut rng = Rng::from_int(seed as u128);
    let peak_norm = |a: Vec<f64>| -> Vec<f64> {
        let m = a.iter().map(|v| v.abs()).fold(f64::NEG_INFINITY, f64::max);
        if m > 1e-9 { a.iter().map(|v| v / m).collect() } else { a }
    };
    lines
        .into_iter()
        .map(|line| {
            let n = line.len();
            if n < 2 {
                return line;
            }
            let amp: Vec<f64> = match &dist {
                Some(d) => line
                    .iter()
                    .map(|&(x, y)| {
                        let xi = iround(x).clamp(0, w as i64 - 1) as usize;
                        let yi = iround(y).clamp(0, h as i64 - 1) as usize;
                        let t = min(d[yi * w + xi] / 30.0, 1.0);
                        (tight + (loose - tight) * t) * wobble
                    })
                    .collect(),
                None => vec![loose * wobble; n],
            };
            let sigma = max(n as f64 / 8.0, 2.0);
            let zx: Vec<f64> = (0..n).map(|_| rng.standard_normal()).collect();
            let zy: Vec<f64> = (0..n).map(|_| rng.standard_normal()).collect();
            let nx = peak_norm(gaussian_filter1d(&zx, sigma, Mode::Reflect));
            let ny = peak_norm(gaussian_filter1d(&zy, sigma, Mode::Reflect));
            (0..n).map(|i| (line[i].0 + nx[i] * amp[i], line[i].1 + ny[i] * amp[i])).collect()
        })
        .collect()
}

// -- the two generators ----------------------------------------------------------------

/// `_tone_lut(p)` then `lut[clip(round(luma))]`, inverted when asked.
fn toned(rows: &[f64], tone: &Tone, invert: bool) -> Vec<f64> {
    let lut: Vec<f64> = (0..256).map(|v| apply_value(v as f64 / 255.0, tone) * 255.0).collect();
    rows.iter()
        .map(|&l| {
            let b = l.round_ties_even().clamp(0.0, 255.0) as usize;
            if invert { 255.0 - lut[b] } else { lut[b] }
        })
        .collect()
}

fn read_tone(r: &mut Params) -> Result<(bool, Tone), String> {
    let invert = r.bool("invert", false)?;
    let (brightness, contrast, gamma, black_point, white_point) = read_tone_tail(r)?;
    Ok((invert, Tone { brightness, contrast, gamma, black_point, white_point }))
}

pub struct LineartEdgesParams {
    pub g: PixelGen,
    pub invert: bool,
    pub tone: Tone,
    pub sobel: bool,
    pub sigma: f64,
    pub sharpness: f64,
    pub edge_threshold: f64,
    pub mass: f64,
    pub resolution: f64,
    pub ink_fill: bool,
    pub fill_spacing: f64,
    pub join_angle_deg: f64,
    pub min_length: f64,
    pub smoothing: f64,
    pub detail: i64,
    pub carefulness_tight: f64,
    pub carefulness_loose: f64,
    pub wobble: f64,
    pub seed: i64,
}

impl FromParams for LineartEdgesParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let g = PixelGen::read_base(r)?;
        let (invert, tone) = read_tone(r)?;
        Ok(LineartEdgesParams {
            g, invert, tone,
            sobel: r.choice("edge_mode", "xdog", &["xdog", "sobel"])? == "sobel",
            sigma: r.float("sigma", 2.0, ge_le(0.5, 8.0))?,
            sharpness: r.float("sharpness", 20.0, ge_le(1.0, 60.0))?,
            edge_threshold: r.float("edge_threshold", 0.5, ge_le(0.0, 1.0))?,
            mass: r.float("mass", 0.0, ge_le(0.0, 1.0))?,
            resolution: r.float("resolution", 1.0, ge_le(1.0, 2.0))?,
            ink_fill: r.bool("ink_fill", false)?,
            fill_spacing: r.float("fill_spacing", 2.5, ge_le(1.0, 10.0))?,
            join_angle_deg: r.float("join_angle_deg", 50.0, ge_le(0.0, 90.0))?,
            min_length: r.float("min_length", 6.0, ge_le(0.0, 60.0))?,
            smoothing: r.float("smoothing", 0.5, ge_le(0.0, 1.0))?,
            detail: r.int("detail", 2, ge_le(1.0, 16.0))?,
            carefulness_tight: r.float("carefulness_tight", 0.3, ge_le(0.0, 4.0))?,
            carefulness_loose: r.float("carefulness_loose", 1.5, ge_le(0.0, 8.0))?,
            wobble: r.float("wobble", 1.0, ge_le(0.0, 2.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 9999.0))?,
        })
    }
}

/// `_subsample_keep_ends(line, stride)`.
fn subsample_keep_ends(line: Line, stride: i64) -> Line {
    if stride <= 1 || line.len() <= 2 {
        return line;
    }
    let last = *line.last().unwrap();
    let mut out: Line = line.into_iter().step_by(stride as usize).collect();
    if *out.last().unwrap() != last {
        out.push(last);
    }
    out
}

fn gen_edges(p: &LineartEdgesParams) -> Result<PathDocument, String> {
    let (rows, w, h) = luma_grid(&p.g, p.resolution)?;
    let (base_w, _) = p.g.working_dims()?;
    let k = w as f64 / base_w as f64;
    let toned = toned(&rows, &p.tone, p.invert);
    let mut edge = if p.sobel {
        sobel_edges(&toned, h, w, p.edge_threshold)
    } else {
        xdog(&toned, h, w, p.sigma * k, p.sharpness, p.edge_threshold)
    };
    if p.mass > 0.0 {
        let dm = dark_mass(&toned, h, w, 153.0 * p.mass, 1.5 * k);
        for (e, d) in edge.iter_mut().zip(dm) {
            *e |= d;
        }
    }
    // the fill's flow field does not depend on the trace: computed beside it
    let (traced, fill) = rayon::join(
        || {
            let skeleton = thin_mask(&edge, h, w);
            trace(&skeleton, h, w, p.join_angle_deg, p.min_length * k, p.smoothing)
        },
        || {
            if !p.ink_fill {
                return Vec::new();
            }
            let field = flow_field(&toned, h, w, 6.0 * k);
            let dark: Vec<f64> = edge.iter().map(|&b| (b as u8 as f64) * 255.0).collect();
            let o = Hatching { direction_fixed: false, angle_deg: 45.0, cross_hatch: false, dash: 0.0, field: &field };
            streamlines(&dark, h, w, (0.5, 1.0), p.fill_spacing * k, 200.0 * k, p.seed, &o)
        },
    );
    let mut lines: Vec<Line> = traced
        .into_iter()
        .map(|l| subsample_keep_ends(l, p.detail))
        .filter(|l| l.len() >= 2)
        .collect();
    lines.extend(fill);
    let lines = hand(lines, &edge, h, w, p.carefulness_tight * k, p.carefulness_loose * k, p.wobble, p.seed);
    Ok(pixel_doc(&p.g, w, h, lines, "lineart_edges", format!("lineart_edges {}", p.g.image), false))
}

pub struct LineartEdges;

impl SourceModule for LineartEdges {
    type P = LineartEdgesParams;
    const ID: &'static str = "lineart_edges";
    fn generate(p: &LineartEdgesParams) -> PathDocument {
        gen_edges(p).expect("lineart_edges")
    }
    fn try_generate(p: &LineartEdgesParams) -> Result<PathDocument, String> {
        gen_edges(p)
    }
}

pub struct LineartHatchParams {
    pub g: PixelGen,
    pub invert: bool,
    pub tone: Tone,
    pub band_from: f64,
    pub band_to: f64,
    pub fixed: bool,
    pub angle_deg: f64,
    pub field_smooth: f64,
    pub spacing: f64,
    pub max_length: f64,
    pub cross_hatch: bool,
    pub dash: f64,
    pub carefulness_tight: f64,
    pub carefulness_loose: f64,
    pub wobble: f64,
    pub seed: i64,
}

impl FromParams for LineartHatchParams {
    fn read(r: &mut Params) -> Result<Self, String> {
        let g = PixelGen::read_base(r)?;
        let (invert, tone) = read_tone(r)?;
        Ok(LineartHatchParams {
            g, invert, tone,
            band_from: r.float("band_from", 0.4, ge_le(0.0, 1.0))?,
            band_to: r.float("band_to", 1.0, ge_le(0.0, 1.0))?,
            fixed: r.choice("direction", "flow", &["flow", "fixed"])? == "fixed",
            angle_deg: r.float("angle_deg", 45.0, ge_le(0.0, 180.0))?,
            field_smooth: r.float("field_smooth", 8.0, ge_le(1.0, 32.0))?,
            spacing: r.float("spacing", 7.0, ge_le(2.0, 40.0))?,
            max_length: r.float("max_length", 120.0, ge_le(10.0, 400.0))?,
            cross_hatch: r.bool("cross_hatch", false)?,
            dash: r.float("dash", 0.0, ge_le(0.0, 1.0))?,
            carefulness_tight: r.float("carefulness_tight", 0.5, ge_le(0.0, 4.0))?,
            carefulness_loose: r.float("carefulness_loose", 2.0, ge_le(0.0, 8.0))?,
            wobble: r.float("wobble", 1.0, ge_le(0.0, 2.0))?,
            seed: r.int("seed", 0, ge_le(0.0, 9999.0))?,
        })
    }
}

/// `_EDGE_PROBE_SIGMA`
const EDGE_PROBE_SIGMA: f64 = 1.5;

fn gen_hatch(p: &LineartHatchParams) -> Result<PathDocument, String> {
    let (rows, w, h) = luma_grid(&p.g, 1.0)?;
    let toned = toned(&rows, &p.tone, p.invert);
    let darkness: Vec<f64> = toned.iter().map(|t| 255.0 - t).collect();
    // the edge probe does not depend on the hatching: computed beside it
    let (lines, edge) = rayon::join(
        || {
            let field = if p.fixed { vec![0.0; h * w] } else { flow_field(&toned, h, w, p.field_smooth) };
            let band = (min(p.band_from, p.band_to), max(p.band_from, p.band_to));
            let o = Hatching { direction_fixed: p.fixed, angle_deg: p.angle_deg, cross_hatch: p.cross_hatch,
                               dash: p.dash, field: &field };
            streamlines(&darkness, h, w, band, p.spacing, p.max_length, p.seed, &o)
        },
        || xdog(&toned, h, w, EDGE_PROBE_SIGMA, 20.0, 0.5),
    );
    let lines = hand(lines, &edge, h, w, p.carefulness_tight, p.carefulness_loose, p.wobble, p.seed);
    Ok(pixel_doc(&p.g, w, h, lines, "lineart_hatch", format!("lineart_hatch {}", p.g.image), false))
}

pub struct LineartHatch;

impl SourceModule for LineartHatch {
    type P = LineartHatchParams;
    const ID: &'static str = "lineart_hatch";
    fn generate(p: &LineartHatchParams) -> PathDocument {
        gen_hatch(p).expect("lineart_hatch")
    }
    fn try_generate(p: &LineartHatchParams) -> Result<PathDocument, String> {
        gen_hatch(p)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn np_mod_signs() {
        assert_eq!(np_mod(-0.5, PI), PI - 0.5);
        assert_eq!(np_mod(0.0, PI).to_bits(), 0.0f64.to_bits());
        assert_eq!(np_mod(-PI, PI).to_bits(), 0.0f64.to_bits());
    }

    #[test]
    fn thin_keeps_a_line() {
        // a 3 px thick bar thins to one row
        let (h, w) = (7, 12);
        let m: Vec<bool> = (0..h * w).map(|i| (2..5).contains(&(i / w)) && (1..11).contains(&(i % w))).collect();
        let t = thin_mask(&m, h, w);
        assert!(t.iter().filter(|&&b| b).count() >= 6);
        assert!(t.iter().filter(|&&b| b).count() < 12);
    }

    #[test]
    fn edt_no_zero_is_scipys() {
        let d = edt(&[true; 6], 2, 3);
        assert_eq!(d[0], 1.0);
        assert_eq!(d[5], (4.0f64 + 4.0).sqrt());
    }
}
