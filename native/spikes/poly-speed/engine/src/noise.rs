//! Lattice hashes, value noise and resampling shared by several modules.
//!
//! The Python integer hashes run on arbitrary-precision ints and are masked
//! with `& 0xFFFFFFFF`. Masking is reduction mod 2^32, and i64 wrapping
//! arithmetic is exact mod 2^64, so wrapping-then-masking gives identical
//! bits, negative lattice indices included (Python `&` is two's complement).

use crate::geom::Pt;
use crate::pyfloat;

/// The shared tail of every lattice hash: mask, two xorshift-multiply rounds,
/// 24 bits scaled to [0, 1].
#[inline(always)]
pub fn finish_hash(h: u64) -> f64 {
    let h = h & 0xFFFF_FFFF;
    let h = ((h ^ (h >> 13)).wrapping_mul(1274126177)) & 0xFFFF_FFFF;
    ((h ^ (h >> 16)) & 0xFF_FFFF) as f64 / 16777215.0
}

/// `effects/coherent_jitter._hash01(ix, iy, seed)`
#[inline(always)]
pub fn hash01_2d(ix: i64, iy: i64, seed: i64) -> f64 {
    let h = ix
        .wrapping_mul(374761393)
        .wrapping_add(iy.wrapping_mul(668265263))
        .wrapping_add(seed.wrapping_mul(2147483647));
    finish_hash(h as u64)
}

/// `_smooth`: quintic fade
#[inline(always)]
pub fn smooth(t: f64) -> f64 {
    t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
}

/// `effects/coherent_jitter._value_noise`: smooth value noise in [-1, 1].
/// `math.floor` returns a Python int; `x - ix` converts it back exactly.
#[inline(always)]
pub fn value_noise(x: f64, y: f64, seed: i64) -> f64 {
    let (flx, fly) = (x.floor(), y.floor());
    let (ix, iy) = (flx as i64, fly as i64);
    let (fx, fy) = (x - flx, y - fly);
    let v00 = hash01_2d(ix, iy, seed);
    let v10 = hash01_2d(ix + 1, iy, seed);
    let v01 = hash01_2d(ix, iy + 1, seed);
    let v11 = hash01_2d(ix + 1, iy + 1, seed);
    let (sx, sy) = (smooth(fx), smooth(fy));
    let top = v00 + (v10 - v00) * sx;
    let bot = v01 + (v11 - v01) * sx;
    2.0 * (top + (bot - top) * sy) - 1.0
}

/// `effects/coherent_jitter._fbm`: fractal sum normalised to [-1, 1]
/// (also used by `sources/flowfield.py`).
#[inline(always)]
pub fn fbm(x: f64, y: f64, seed: i64, octaves: i64) -> f64 {
    let (mut total, mut amp, mut norm) = (0.0f64, 1.0f64, 0.0f64);
    for o in 0..octaves {
        let m = (1i64 << o) as f64; // 2**o, exact
        total += amp * value_noise(x * m, y * m, seed + o * 7919);
        norm += amp;
        amp *= 0.5;
    }
    total / norm
}

/// `_resample(points, step)`: points every `step` mm of arclength, carrying the
/// remainder across segments, always keeping the endpoints. Identical copies
/// live in `effects/freehand.py` and `effects/coherent_jitter.py`.
pub fn resample(points: &[Pt], step: f64) -> Vec<Pt> {
    if points.len() < 2 {
        return points.to_vec();
    }
    let mut out = Vec::with_capacity(points.len());
    out.push(points[0]);
    let mut carry = 0.0f64;
    for w in points.windows(2) {
        let (x0, y0) = w[0];
        let (x1, y1) = w[1];
        let seg = pyfloat::dist((x0, y0), (x1, y1));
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

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hash_matches_python() {
        // python: from axibridge.effects.coherent_jitter import _hash01
        assert_eq!(hash01_2d(0, 0, 0), 0.0);
        assert_eq!(hash01_2d(-3, 7, 12345), 0.8383133315034706);
        assert_eq!(hash01_2d(1 << 40, -(1 << 41), 2147483647), 0.9446497526556106);
    }

    #[test]
    fn resample_keeps_endpoints() {
        let r = resample(&[(0.0, 0.0), (1.0, 0.0), (1.0, 1.05)], 0.5);
        assert_eq!(r.first(), Some(&(0.0, 0.0)));
        assert_eq!(r.last(), Some(&(1.0, 1.05)));
        assert_eq!(r.len(), 6);
        assert_eq!(resample(&[(2.0, 2.0)], 1.0), vec![(2.0, 2.0)]);
    }
}
