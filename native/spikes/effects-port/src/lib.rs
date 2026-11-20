//! Faithful Rust ports of two axibridge effects, for a speed experiment.
//!
//! * `freehand`        <- axibridge/effects/freehand.py
//! * `coherent_jitter` <- axibridge/effects/coherent_jitter.py
//!
//! "Faithful" means: same algorithm, same parameter names/defaults/bounds,
//! same seeding, and the same order of floating-point operations, so that the
//! output is bit-identical to CPython's. Two CPython details matter for that:
//!
//! * `math.dist` / `math.hypot` are NOT libm `hypot`: CPython 3.12+ computes
//!   them with its own compensated `vector_norm` (fma-based error-free
//!   transforms + one Newton correction). `py_hypot2` reproduces it.
//! * The integer hashes run on Python's arbitrary-precision ints and are
//!   masked with `& 0xFFFFFFFF`; since masking is reduction mod 2^32, i64
//!   wrapping arithmetic followed by the same mask gives identical bits
//!   (negative lattice indices included: Python `&` is two's-complement).

pub mod pyfloat {
    /// `frexp` exponent of a finite, non-zero, positive double.
    fn frexp_exp(x: f64) -> i32 {
        let bits = x.to_bits();
        let e = ((bits >> 52) & 0x7ff) as i32;
        if e == 0 {
            // subnormal: normalise by 2^64 first
            let y = x * f64::from_bits(((1023 + 64) as u64) << 52);
            let ey = ((y.to_bits() >> 52) & 0x7ff) as i32;
            return ey - 1022 - 64;
        }
        e - 1022
    }

    /// `ldexp(1.0, k)` exactly (two steps so extreme k stay exact).
    fn pow2(k: i32) -> f64 {
        let half = k / 2;
        let rest = k - half;
        let p = |n: i32| -> f64 {
            // 2^n for n in [-1022, 1023]
            f64::from_bits(((n + 1023) as u64) << 52)
        };
        p(half) * p(rest)
    }

    #[inline(always)]
    fn dl_mul(x: f64, y: f64) -> (f64, f64) {
        let z = x * y;
        let zz = x.mul_add(y, -z);
        (z, zz)
    }

    #[inline(always)]
    fn dl_fast_sum(a: f64, b: f64) -> (f64, f64) {
        let x = a + b;
        let y = (a - x) + b;
        (x, y)
    }

    /// CPython `vector_norm` for n == 2 (Modules/mathmodule.c, 3.12/3.13).
    #[inline]
    fn vector_norm2(a: f64, b: f64, max: f64, found_nan: bool) -> f64 {
        if max.is_infinite() {
            return max;
        }
        if found_nan {
            return f64::NAN;
        }
        if max == 0.0 {
            return max;
        }
        let max_e = frexp_exp(max);
        if max_e < -1023 {
            let dbl_min = f64::MIN_POSITIVE;
            return dbl_min * vector_norm2(a / dbl_min, b / dbl_min, max / dbl_min, found_nan);
        }
        let scale = pow2(-max_e);
        let mut csum = 1.0f64;
        let mut frac1 = 0.0f64;
        let mut frac2 = 0.0f64;
        for x in [a, b] {
            let x = x * scale;
            let pr = dl_mul(x, x);
            let sm = dl_fast_sum(csum, pr.0);
            csum = sm.0;
            frac1 += pr.1;
            frac2 += sm.1;
        }
        let mut h = (csum - 1.0 + (frac1 + frac2)).sqrt();
        let pr = dl_mul(-h, h);
        let sm = dl_fast_sum(csum, pr.0);
        csum = sm.0;
        frac1 += pr.1;
        frac2 += sm.1;
        let x = csum - 1.0 + (frac1 + frac2);
        h += x / (2.0 * h);
        h / scale
    }

    /// `math.hypot(x, y)` as CPython computes it. Built with the
    /// `libm_hypot` feature it calls the platform hypot instead — only to
    /// show what a naive port changes.
    #[inline]
    pub fn py_hypot2(x: f64, y: f64) -> f64 {
        #[cfg(feature = "libm_hypot")]
        {
            return x.hypot(y);
        }
        #[allow(unreachable_code)]
        let a = x.abs();
        let b = y.abs();
        let mut max = 0.0f64;
        let mut found_nan = false;
        for v in [a, b] {
            found_nan |= v.is_nan();
            if v > max {
                max = v;
            }
        }
        vector_norm2(a, b, max, found_nan)
    }

    /// `math.dist(p, q)` for 2-D points.
    #[inline]
    pub fn py_dist(p: (f64, f64), q: (f64, f64)) -> f64 {
        py_hypot2(p.0 - q.0, p.1 - q.1)
    }

    /// Python `min(a, b)`: keeps `a` unless `b < a`.
    #[inline(always)]
    pub fn py_min(a: f64, b: f64) -> f64 {
        if b < a { b } else { a }
    }

    /// Python `max(a, b)`: keeps `a` unless `b > a`.
    #[inline(always)]
    pub fn py_max(a: f64, b: f64) -> f64 {
        if b > a { b } else { a }
    }
}

use pyfloat::{py_dist, py_hypot2, py_max, py_min};

pub type Pt = (f64, f64);

/// One pen-down polyline, as the effect sees it (`axibridge.model.Path`).
#[derive(Clone, Debug, PartialEq)]
pub struct Path {
    pub points: Vec<Pt>,
    pub filled: bool,
}

impl Path {
    /// `axibridge.model.is_closed`: >= 4 points and first == last.
    pub fn is_closed(&self) -> bool {
        self.points.len() >= 4 && self.points[0] == self.points[self.points.len() - 1]
    }
}

/// The parts of `registry.EffectContext` these two effects read.
#[derive(Clone, Copy, Debug, Default)]
pub struct EffectContext {
    pub translation: (f64, f64),
    pub seed: i64,
}

fn check(name: &str, v: f64, lo: f64, hi: f64) -> Result<(), String> {
    if !(v >= lo && v <= hi) {
        return Err(format!("{name}={v} outside [{lo}, {hi}]"));
    }
    Ok(())
}

/// Shared by both effects (each Python module carries its own identical copy).
fn resample(points: &[Pt], step: f64) -> Vec<Pt> {
    if points.len() < 2 {
        return points.to_vec();
    }
    let mut out = Vec::with_capacity(points.len());
    out.push(points[0]);
    let mut carry = 0.0f64;
    for w in points.windows(2) {
        let (x0, y0) = w[0];
        let (x1, y1) = w[1];
        let seg = py_dist((x0, y0), (x1, y1));
        if seg < 1e-12 {
            continue;
        }
        let mut d = step - carry;
        while d <= seg {
            let t = d / seg;
            out.push((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t));
            d += step;
        }
        carry = seg - (d - step);
    }
    let last = points[points.len() - 1];
    if out[out.len() - 1] != last {
        out.push(last);
    }
    out
}

#[inline(always)]
fn finish_hash(h: u64) -> f64 {
    let h = h & 0xFFFF_FFFF;
    let h = ((h ^ (h >> 13)).wrapping_mul(1274126177)) & 0xFFFF_FFFF;
    ((h ^ (h >> 16)) & 0xFF_FFFF) as f64 / 16777215.0
}

// ---------------------------------------------------------------------------
// freehand
// ---------------------------------------------------------------------------

pub mod freehand {
    use super::*;
    use serde::Deserialize;

    #[derive(Clone, Debug, Deserialize)]
    #[serde(default, deny_unknown_fields)]
    pub struct FreehandParams {
        pub confidence: f64,
        pub correction: f64,
        pub impulsiveness: f64,
        pub tremor: f64,
        pub fatigue: f64,
        pub step: f64,
        pub seed: i64,
    }

    impl Default for FreehandParams {
        fn default() -> Self {
            Self { confidence: 4.0, correction: 0.5, impulsiveness: 0.3, tremor: 0.6,
                   fatigue: 0.2, step: 0.4, seed: 0 }
        }
    }

    impl FreehandParams {
        pub fn validate(&self) -> Result<(), String> {
            check("confidence", self.confidence, 0.5, 30.0)?;
            check("correction", self.correction, 0.0, 1.0)?;
            check("impulsiveness", self.impulsiveness, 0.0, 1.0)?;
            check("tremor", self.tremor, 0.0, 5.0)?;
            check("fatigue", self.fatigue, 0.0, 1.0)?;
            check("step", self.step, 0.1, 2.0)?;
            check("seed", self.seed as f64, 0.0, 99999.0)
        }
    }

    #[inline(always)]
    fn hash01(i: i64, seed: i64) -> f64 {
        let h = i.wrapping_mul(374761393).wrapping_add(seed.wrapping_mul(668265263));
        finish_hash(h as u64)
    }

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

    #[inline(always)]
    fn tremor2(s_mm: f64, seed: i64) -> (f64, f64) {
        let nx = noise1(s_mm / 8.0, seed) + 0.5 * noise1(s_mm / 2.4, seed + 101);
        let ny = noise1(s_mm / 8.0 + 53.7, seed + 7) + 0.5 * noise1(s_mm / 2.4, seed + 211);
        (nx / 1.5, ny / 1.5)
    }

    pub fn apply(paths: &[Path], p: &FreehandParams, ctx: &EffectContext) -> Vec<Path> {
        let base_seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        paths
            .iter()
            .enumerate()
            .map(|(idx, path)| draw(path, p, (base_seed + idx as i64 * 7919) & 0x7FFF_FFFF))
            .collect()
    }

    pub fn draw(path: &Path, p: &FreehandParams, seed: i64) -> Path {
        let closed = path.is_closed();
        let ds = py_min(p.step, p.confidence / 8.0);
        let intent = resample(&path.points, ds);
        if intent.len() < 3 {
            return Path { points: path.points.clone(), filled: path.filled };
        }
        let mut cum = Vec::with_capacity(intent.len());
        cum.push(0.0f64);
        for w in intent.windows(2) {
            let last = cum[cum.len() - 1];
            cum.push(last + py_dist(w[0], w[1]));
        }
        let total = cum[cum.len() - 1];
        if total < 2.0 * ds {
            return Path { points: path.points.clone(), filled: path.filled };
        }

        let omega = 2.0 * std::f64::consts::PI / py_max(p.confidence, 0.5);
        let zeta = 0.5 + 0.6 * p.correction;
        let mut seg = 0usize;
        let ncum = cum.len();

        let (mut px, mut py) = intent[0];
        let (mut vx, mut vy) = (0.0f64, 0.0f64);
        // rough capacity: one tick per ds of eye travel, plus settling
        let mut drawn: Vec<Pt> = Vec::with_capacity((total / ds) as usize + 64);
        drawn.push((px, py));
        let mut s_eye = 0.0f64;
        let mut s_hand = 0.0f64;

        macro_rules! tick {
            ($tx:expr, $ty:expr, $speed:expr) => {{
                let tx: f64 = $tx;
                let ty: f64 = $ty;
                let speed: f64 = $speed;
                let wt = py_min(omega * speed, 0.8);
                let tired = p.fatigue * py_min(s_hand / 150.0, 1.5);
                let g = wt * wt / (1.0 + 0.6 * tired);
                let d = 2.0 * zeta * wt;
                let (nx, ny) = tremor2(s_hand, seed);
                let amp = p.tremor * (1.0 + 3.0 * tired);
                vx += g * (tx - px + nx * amp) - d * vx;
                vy += g * (ty - py + ny * amp) - d * vy;
                let step_len = py_hypot2(vx, vy);
                px += vx;
                py += vy;
                s_hand += py_max(step_len, 0.05 * speed);
                drawn.push((px, py));
            }};
        }

        while s_eye < total {
            let pace = 1.0 + 1.2 * p.impulsiveness * noise1(s_eye / 13.0, seed + 977);
            let speed = ds * py_min(py_max(pace, 0.15), 2.5);
            s_eye = py_min(s_eye + speed, total);
            // point_at(min(s_eye + confidence, total))
            let s = py_min(s_eye + p.confidence, total);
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
        let tol = py_max(0.1, 0.25 * p.tremor);
        let n_settle = (3.0 * p.confidence / ds) as i64 + 40; // int() truncates
        for _ in 0..n_settle {
            if py_dist((px, py), (gx, gy)) <= tol {
                break;
            }
            tick!(gx, gy, ds);
        }

        if closed {
            drawn.push(drawn[0]);
        }
        Path { points: drawn, filled: path.filled }
    }
}

// ---------------------------------------------------------------------------
// coherent_jitter
// ---------------------------------------------------------------------------

pub mod coherent_jitter {
    use super::*;
    use serde::Deserialize;

    #[derive(Clone, Debug, Deserialize)]
    #[serde(default, deny_unknown_fields)]
    pub struct CoherentJitterParams {
        pub amplitude: f64,
        pub wavelength: f64,
        pub detail: i64,
        pub step: f64,
        pub seed: i64,
    }

    impl Default for CoherentJitterParams {
        fn default() -> Self {
            Self { amplitude: 1.0, wavelength: 25.0, detail: 2, step: 1.0, seed: 0 }
        }
    }

    impl CoherentJitterParams {
        pub fn validate(&self) -> Result<(), String> {
            check("amplitude", self.amplitude, 0.0, 20.0)?;
            check("wavelength", self.wavelength, 1.0, 300.0)?;
            check("detail", self.detail as f64, 1.0, 4.0)?;
            check("step", self.step, 0.1, 20.0)?;
            check("seed", self.seed as f64, 0.0, 99999.0)
        }
    }

    #[inline(always)]
    fn hash01(ix: i64, iy: i64, seed: i64) -> f64 {
        let h = ix
            .wrapping_mul(374761393)
            .wrapping_add(iy.wrapping_mul(668265263))
            .wrapping_add(seed.wrapping_mul(2147483647));
        finish_hash(h as u64)
    }

    #[inline(always)]
    fn smooth(t: f64) -> f64 {
        t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
    }

    #[inline(always)]
    fn value_noise(x: f64, y: f64, seed: i64) -> f64 {
        let (flx, fly) = (x.floor(), y.floor());
        let (ix, iy) = (flx as i64, fly as i64);
        let (fx, fy) = (x - flx, y - fly);
        let v00 = hash01(ix, iy, seed);
        let v10 = hash01(ix + 1, iy, seed);
        let v01 = hash01(ix, iy + 1, seed);
        let v11 = hash01(ix + 1, iy + 1, seed);
        let (sx, sy) = (smooth(fx), smooth(fy));
        let top = v00 + (v10 - v00) * sx;
        let bot = v01 + (v11 - v01) * sx;
        2.0 * (top + (bot - top) * sy) - 1.0
    }

    #[inline(always)]
    fn fbm(x: f64, y: f64, seed: i64, octaves: i64) -> f64 {
        let (mut total, mut amp, mut norm) = (0.0f64, 1.0f64, 0.0f64);
        for o in 0..octaves {
            let m = (1i64 << o) as f64; // 2**o, exact
            total += amp * value_noise(x * m, y * m, seed + o * 7919);
            norm += amp;
            amp *= 0.5;
        }
        total / norm
    }

    pub fn apply(paths: &[Path], p: &CoherentJitterParams, ctx: &EffectContext) -> Vec<Path> {
        let seed = (p.seed * 31 + ctx.seed) & 0x7FFF_FFFF;
        let (tx, ty) = ctx.translation;
        let inv_wl = 1.0 / p.wavelength;
        paths.iter().map(|path| jitter_one(path, p, seed, tx, ty, inv_wl)).collect()
    }

    pub fn jitter_one(path: &Path, p: &CoherentJitterParams, seed: i64, tx: f64, ty: f64,
                      inv_wl: f64) -> Path {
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
        Path { points: moved, filled: path.filled }
    }
}

// ---------------------------------------------------------------------------
// binary path I/O (little-endian), shared by the CLI
// ---------------------------------------------------------------------------

pub mod io {
    use super::Path;

    pub struct Reader<'a> {
        pub buf: &'a [u8],
        pub pos: usize,
    }

    impl<'a> Reader<'a> {
        pub fn new(buf: &'a [u8]) -> Self { Self { buf, pos: 0 } }
        fn take(&mut self, n: usize) -> &'a [u8] {
            let s = &self.buf[self.pos..self.pos + n];
            self.pos += n;
            s
        }
        pub fn u8(&mut self) -> u8 { self.take(1)[0] }
        pub fn u32(&mut self) -> u32 { u32::from_le_bytes(self.take(4).try_into().unwrap()) }
        pub fn u64(&mut self) -> u64 { u64::from_le_bytes(self.take(8).try_into().unwrap()) }
        pub fn i64(&mut self) -> i64 { i64::from_le_bytes(self.take(8).try_into().unwrap()) }
        pub fn f64(&mut self) -> f64 { f64::from_le_bytes(self.take(8).try_into().unwrap()) }
        pub fn bytes(&mut self, n: usize) -> &'a [u8] { self.take(n) }
    }

    /// paths: u64 count, then per path u8 filled, u64 n, n*(f64 x, f64 y)
    pub fn read_paths(r: &mut Reader) -> Vec<Path> {
        let n = r.u64() as usize;
        let mut out = Vec::with_capacity(n);
        for _ in 0..n {
            let filled = r.u8() != 0;
            let m = r.u64() as usize;
            let mut pts = Vec::with_capacity(m);
            for _ in 0..m {
                let x = r.f64();
                let y = r.f64();
                pts.push((x, y));
            }
            out.push(Path { points: pts, filled });
        }
        out
    }

    pub fn write_paths(out: &mut Vec<u8>, paths: &[Path]) {
        out.extend_from_slice(&(paths.len() as u64).to_le_bytes());
        for p in paths {
            out.push(p.filled as u8);
            out.extend_from_slice(&(p.points.len() as u64).to_le_bytes());
            for &(x, y) in &p.points {
                out.extend_from_slice(&x.to_le_bytes());
                out.extend_from_slice(&y.to_le_bytes());
            }
        }
    }
}
