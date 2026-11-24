//! scipy.ndimage as the installed wheel (scipy 1.18.1, arm64) computes it, for the pieces the
//! Hand Drift regimes use. Each model was measured bit for bit against the wheel first
//! (GESTURE-PORT.md "Slice 2"):
//!
//! * `gaussian_filter1d`: the kernel is numpy's (`exp(-0.5 / sigma^2 * x^2)`, divided by its
//!   pairwise sum, radius `int(truncate * sigma + 0.5)`), reversed for `correlate1d`. The
//!   symmetric branch of `NI_Correlate1D` starts from `centre * w0` and adds
//!   `(left + right) * w` for taps from the outside in. The compiled loop is VECTORISED when the
//!   half-width is 10 or more (disassembly: `cmp x26, #0xa`): blocks of 8 taps are multiplied
//!   unfused and added in order, and the remaining taps go through the scalar loop, which is
//!   FMA-contracted. Below 10 taps, every tap is fused.
//! * `gaussian_filter` (2-D): axis 0, then axis 1, each a `gaussian_filter1d`.
//! * `map_coordinates(order=1, mode="nearest")`: floor and fraction of the unclamped coordinate,
//!   indices clamped to the edge, `(v * wy) * wx` summed in C order (row, then column), unfused.
//! * `binary_dilation` / `binary_erosion` with a disc: exact boolean maths, outside = 0.
//! * `binary_dilation(m, iterations=k)` with the default structure (the 3 x 3 cross): k cross
//!   dilations, outside = 0.
//! * `distance_transform_edt(m)` (no sampling, no indices): scipy takes the nearest zero's offset
//!   from its feature transform and returns `sqrt(float(dy) ** 2 + float(dx) ** 2)`, an integer
//!   sum, so any exact EDT gives its bits (here Felzenszwalb-Huttenlocher on exact integers).

use super::npmath;

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Mode {
    Nearest,
    Wrap,
    Reflect,
    /// `mode="constant"`, `cval=0.0`
    Constant,
}

/// `_gaussian_kernel1d(sigma, 0, radius)` reversed (what `correlate1d` receives) and the radius.
pub(crate) fn kernel(sigma: f64, truncate: f64) -> (Vec<f64>, usize) {
    let lw = (truncate * sigma + 0.5) as i64;
    let lw = lw.max(0) as usize;
    let s2 = sigma * sigma;
    let c = -0.5 / s2;
    let phi: Vec<f64> = (-(lw as i64)..=lw as i64).map(|x| libm_exp(c * ((x * x) as f64))).collect();
    let s = npmath::sum(&phi);
    let mut w: Vec<f64> = phi.iter().map(|v| v / s).collect();
    w.reverse();
    (w, lw)
}

fn extend(line: &[f64], lw: usize, mode: Mode) -> Vec<f64> {
    let n = line.len() as i64;
    (-(lw as i64)..n + lw as i64).map(|i| {
        if (0..n).contains(&i) {
            return line[i as usize];
        }
        match mode {
            Mode::Nearest => if i < 0 { line[0] } else { line[n as usize - 1] },
            Mode::Wrap => line[i.rem_euclid(n) as usize],
            Mode::Constant => 0.0,
            Mode::Reflect => {
                let mut j = i;
                while j < 0 || j >= n {
                    j = if j < 0 { -j - 1 } else { 2 * n - j - 1 };
                }
                line[j as usize]
            }
        }
    }).collect()
}

/// `gaussian_filter1d(line, sigma, mode=mode)` (truncate 4.0) of one 1-D line.
pub fn gaussian_filter1d(line: &[f64], sigma: f64, mode: Mode) -> Vec<f64> {
    let (w, lw) = kernel(sigma, 4.0);
    if line.is_empty() {
        return Vec::new();
    }
    let e = extend(line, lw, mode);
    let eps = f64::EPSILON;
    let symmetric = (1..=lw).all(|i| (w[lw + i] - w[lw - i]).abs() <= eps);
    let nv = if lw >= 10 { lw - lw % 8 } else { 0 };
    if symmetric && line.len() >= LANES {
        return symmetric_lanes(&e, &w, lw, nv, line.len());
    }
    (0..line.len()).map(|ll| {
        let c = ll + lw;
        if symmetric {
            let mut acc = e[c] * w[lw];
            for (i, jj) in (1..=lw).rev().enumerate() {
                // jj counts down from lw: the tap pair (c - jj, c + jj) with weight w[lw - jj]
                let t = e[c - jj] + e[c + jj];
                if i < nv {
                    acc += t * w[lw - jj];
                } else {
                    acc = t.mul_add(w[lw - jj], acc);
                }
            }
            acc
        } else {
            // the general branch (never taken by a Gaussian kernel; kept for completeness)
            let mut acc = e[c + lw] * w[2 * lw];
            for k in 0..2 * lw {
                acc = e[c + k - lw].mul_add(w[k], acc);
            }
            acc
        }
    }).collect()
}

const LANES: usize = 8;

/// The symmetric branch for `LANES` outputs at a time: each output's taps are applied in exactly
/// the single-output order (so every output has the same bits), but the outputs' independent
/// accumulators interleave, which the compiler turns into SIMD lanes instead of one
/// latency-bound chain. The last block overlaps the one before when the length is not a multiple.
fn symmetric_lanes(e: &[f64], w: &[f64], lw: usize, nv: usize, n: usize) -> Vec<f64> {
    let mut out = vec![0.0; n];
    let mut start = 0;
    loop {
        let b = start.min(n - LANES);
        let mut acc = [0.0f64; LANES];
        for (k, a) in acc.iter_mut().enumerate() {
            *a = e[b + k + lw] * w[lw];
        }
        for (i, jj) in (1..=lw).rev().enumerate() {
            let wj = w[lw - jj];
            let lo = &e[b + lw - jj..b + lw - jj + LANES];
            let hi = &e[b + lw + jj..b + lw + jj + LANES];
            if i < nv {
                for k in 0..LANES {
                    acc[k] += (lo[k] + hi[k]) * wj;
                }
            } else {
                for k in 0..LANES {
                    acc[k] = (lo[k] + hi[k]).mul_add(wj, acc[k]);
                }
            }
        }
        out[b..b + LANES].copy_from_slice(&acc);
        if b + LANES >= n {
            break;
        }
        start += LANES;
    }
    out
}

#[cfg(test)]
mod lanes_test {
    use super::*;

    /// the interleaved branch gives the single-output loop's bits
    #[test]
    fn lanes_match_scalar() {
        let mut x = 0x1234_5678_9abc_def0u64;
        let mut rnd = || {
            x ^= x << 13;
            x ^= x >> 7;
            x ^= x << 17;
            (x >> 11) as f64 / (1u64 << 53) as f64 - 0.5
        };
        for &(n, sigma) in &[(8usize, 0.7), (9, 3.0), (17, 2.4), (100, 25.0), (333, 1.1), (1000, 210.0), (64, 400.0)] {
            let line: Vec<f64> = (0..n).map(|_| rnd() * 100.0).collect();
            for mode in [Mode::Nearest, Mode::Wrap, Mode::Reflect] {
                let (w, lw) = kernel(sigma, 4.0);
                let e = extend(&line, lw, mode);
                let nv = if lw >= 10 { lw - lw % 8 } else { 0 };
                let fast = symmetric_lanes(&e, &w, lw, nv, n);
                let slow: Vec<f64> = (0..n).map(|ll| {
                    let c = ll + lw;
                    let mut acc = e[c] * w[lw];
                    for (i, jj) in (1..=lw).rev().enumerate() {
                        let t = e[c - jj] + e[c + jj];
                        if i < nv { acc += t * w[lw - jj]; } else { acc = t.mul_add(w[lw - jj], acc); }
                    }
                    acc
                }).collect();
                assert!(fast.iter().zip(&slow).all(|(a, b)| a.to_bits() == b.to_bits()), "n {n} sigma {sigma} {mode:?}");
            }
        }
    }
}

/// `gaussian_filter(a, sigma, mode=mode)` of a C-order (rows, cols) array.
pub fn gaussian_filter2d(a: &[f64], rows: usize, cols: usize, sigma: f64, mode: Mode) -> Vec<f64> {
    let mut t = vec![0.0; rows * cols];
    for j in 0..cols {
        let col: Vec<f64> = (0..rows).map(|i| a[i * cols + j]).collect();
        for (i, v) in gaussian_filter1d(&col, sigma, mode).into_iter().enumerate() {
            t[i * cols + j] = v;
        }
    }
    let mut out = vec![0.0; rows * cols];
    for i in 0..rows {
        let row = &t[i * cols..(i + 1) * cols];
        out[i * cols..(i + 1) * cols].copy_from_slice(&gaussian_filter1d(row, sigma, mode));
    }
    out
}

/// `map_coordinates(grid, [ys, xs], order=1, mode="nearest")` of a C-order (rows, cols) grid.
pub fn map_coordinates_linear_nearest(g: &[f64], rows: usize, cols: usize, ys: &[f64], xs: &[f64]) -> Vec<f64> {
    let clamp = |i: i64, n: usize| i.clamp(0, n as i64 - 1) as usize;
    ys.iter().zip(xs).map(|(&y, &x)| {
        let y0 = y.floor();
        let x0 = x.floor();
        let (fy, fx) = (y - y0, x - x0);
        let wy = [1.0 - fy, fy];
        let wx = [1.0 - fx, fx];
        let (iy, ix) = (y0 as i64, x0 as i64);
        let mut acc = 0.0;
        for (a, wa) in wy.iter().enumerate() {
            for (b, wb) in wx.iter().enumerate() {
                let v = g[clamp(iy + a as i64, rows) * cols + clamp(ix + b as i64, cols)];
                acc += (v * wa) * wb;
            }
        }
        acc
    }).collect()
}

/// The offsets of `(xx * xx + yy * yy) <= r * r` on `mgrid[-k:k+1, -k:k+1]`, k = ceil(r).
pub fn disc(r: f64) -> Vec<(i64, i64)> {
    let k = r.ceil() as i64;
    let mut out = Vec::new();
    for yy in -k..=k {
        for xx in -k..=k {
            if ((xx * xx + yy * yy) as f64) <= r * r {
                out.push((yy, xx));
            }
        }
    }
    out
}

/// `binary_dilation(m, structure=disc)` (border 0) of a C-order (h, w) mask.
pub fn binary_dilation(m: &[bool], h: usize, w: usize, s: &[(i64, i64)]) -> Vec<bool> {
    let mut out = vec![false; h * w];
    for y in 0..h {
        for x in 0..w {
            if !m[y * w + x] {
                continue;
            }
            for &(dy, dx) in s {
                let (yy, xx) = (y as i64 + dy, x as i64 + dx);
                if yy >= 0 && xx >= 0 && (yy as usize) < h && (xx as usize) < w {
                    out[yy as usize * w + xx as usize] = true;
                }
            }
        }
    }
    out
}

/// `binary_erosion(m, structure=disc)` (border 0) of a C-order (h, w) mask.
pub fn binary_erosion(m: &[bool], h: usize, w: usize, s: &[(i64, i64)]) -> Vec<bool> {
    let mut out = vec![false; h * w];
    for y in 0..h {
        for x in 0..w {
            if !m[y * w + x] {
                continue;
            }
            out[y * w + x] = s.iter().all(|&(dy, dx)| {
                let (yy, xx) = (y as i64 + dy, x as i64 + dx);
                yy >= 0 && xx >= 0 && (yy as usize) < h && (xx as usize) < w && m[yy as usize * w + xx as usize]
            });
        }
    }
    out
}

extern "C" {
    #[link_name = "exp"]
    fn c_exp(x: f64) -> f64;
}

#[inline(never)]
fn libm_exp(x: f64) -> f64 {
    unsafe { c_exp(x) }
}

/// `binary_dilation(m, iterations=k)` with scipy's default structure (the 3 x 3 cross), border 0.
pub fn binary_dilation_cross(m: &[bool], h: usize, w: usize, iterations: usize) -> Vec<bool> {
    const CROSS: [(i64, i64); 5] = [(-1, 0), (0, -1), (0, 0), (0, 1), (1, 0)];
    let mut out = m.to_vec();
    for _ in 0..iterations {
        out = binary_dilation(&out, h, w, &CROSS);
    }
    out
}

/// One squared-distance pass of Felzenszwalb-Huttenlocher over f (exact i64; `INF` = no site).
pub(crate) fn edt_1d(f: &[i64], out: &mut [i64]) {
    const INF: i64 = i64::MAX / 4;
    let n = f.len();
    let mut v = vec![0usize; n];
    let mut z = vec![0f64; n + 1];
    let mut k: usize = 0;
    let mut any = false;
    for q in 0..n {
        if f[q] >= INF {
            continue;
        }
        if !any {
            v[0] = q;
            z[0] = f64::NEG_INFINITY;
            z[1] = f64::INFINITY;
            k = 0;
            any = true;
            continue;
        }
        loop {
            let p = v[k];
            // intersection of the parabolas at p and q (exact rational compare via f64 of i64 is
            // exact here: values stay far below 2^53)
            let s = ((f[q] + (q * q) as i64) - (f[p] + (p * p) as i64)) as f64 / (2 * (q as i64 - p as i64)) as f64;
            if s <= z[k] {
                if k == 0 {
                    v[0] = q;
                    z[0] = f64::NEG_INFINITY;
                    z[1] = f64::INFINITY;
                    break;
                }
                k -= 1;
                continue;
            }
            k += 1;
            v[k] = q;
            z[k] = s;
            z[k + 1] = f64::INFINITY;
            break;
        }
    }
    if !any {
        for o in out.iter_mut() {
            *o = INF;
        }
        return;
    }
    let mut j = 0;
    for (q, o) in out.iter_mut().enumerate() {
        while z[j + 1] < q as f64 {
            j += 1;
        }
        let d = q as i64 - v[j] as i64;
        *o = d * d + f[v[j]];
    }
}

/// `distance_transform_edt(m)` of a C-order (h, w) mask: the distance from each true pixel to
/// the nearest false one (0 on false pixels). A mask with no false pixel is not supported (scipy
/// returns its uninitialised feature transform there): callers never pass one.
pub fn distance_transform_edt(m: &[bool], h: usize, w: usize) -> Vec<f64> {
    const INF: i64 = i64::MAX / 4;
    let mut g = vec![INF; h * w];
    // columns
    let mut col = vec![0i64; h];
    let mut res = vec![0i64; h];
    for x in 0..w {
        for y in 0..h {
            col[y] = if m[y * w + x] { INF } else { 0 };
        }
        edt_1d(&col, &mut res);
        for y in 0..h {
            g[y * w + x] = res[y];
        }
    }
    let mut out = vec![0.0; h * w];
    let mut row = vec![0i64; w];
    for y in 0..h {
        edt_1d(&g[y * w..(y + 1) * w], &mut row);
        for x in 0..w {
            out[y * w + x] = (row[x] as f64).sqrt();
        }
    }
    out
}
