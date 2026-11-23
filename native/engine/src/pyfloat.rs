//! CPython-exact float operations.
//!
//! Most Python float arithmetic is plain IEEE-754 and ports as written. These
//! are the places where CPython does something a naive Rust port would not:
//!
//! * `math.hypot` / `math.dist` are NOT libm `hypot`: CPython 3.12+ computes
//!   them with its own compensated `vector_norm` (fma error-free transforms +
//!   one Newton correction). [`hypot`] / [`dist`] reproduce it.
//! * `a // b` and `a % b` on floats go through `_float_div_mod`, which snaps
//!   the quotient to an integer — not `(a / b).floor()`.
//! * `min(a, b)` / `max(a, b)` keep the FIRST argument on ties (and on NaN).
//! * `repr(float)` and `format(x, "g")` reach output strings (a document's
//!   `source` field), so they are reproduced too.
//!
//! `math.exp/log/pow/atan2/sqrt` call the platform libm in CPython, and
//! Rust's `f64` methods lower to the same libm calls on macOS, so those need
//! no port (and `sqrt` is correctly rounded everywhere). **Except sin/cos:**
//! when one function computes both `x.sin()` and `x.cos()` of the same `x`,
//! LLVM merges them into one `__sincos_stret` call on Darwin, and that routine
//! differs from separate `sin`/`cos` in the last bit for ~0.14% of arguments
//! (measured: 283 of 200k). Always use [`sin`] / [`cos`] from here: they are
//! kept out of line so the merge cannot happen.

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
    let p = |n: i32| -> f64 { f64::from_bits(((n + 1023) as u64) << 52) };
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

/// CPython `vector_norm` (Modules/mathmodule.c, 3.12/3.13). `vec` holds
/// absolute values; `max` is their maximum.
fn vector_norm(vec: &mut [f64], max: f64, found_nan: bool) -> f64 {
    if max.is_infinite() {
        return max;
    }
    if found_nan {
        return f64::NAN;
    }
    if max == 0.0 || vec.len() <= 1 {
        return max;
    }
    let max_e = frexp_exp(max);
    if max_e < -1023 {
        let dbl_min = f64::MIN_POSITIVE;
        for v in vec.iter_mut() {
            *v /= dbl_min;
        }
        return dbl_min * vector_norm(vec, max / dbl_min, found_nan);
    }
    let scale = pow2(-max_e);
    let mut csum = 1.0f64;
    let mut frac1 = 0.0f64;
    let mut frac2 = 0.0f64;
    for &x in vec.iter() {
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

/// `math.hypot(x, y)` as CPython computes it.
#[inline]
pub fn hypot(x: f64, y: f64) -> f64 {
    let mut v = [x.abs(), y.abs()];
    let mut max = 0.0f64;
    let mut found_nan = false;
    for &a in &v {
        found_nan |= a.is_nan();
        if a > max {
            max = a;
        }
    }
    vector_norm(&mut v, max, found_nan)
}

/// `math.hypot(*coords)` for any number of coordinates.
pub fn hypot_n(coords: &[f64]) -> f64 {
    let mut v: Vec<f64> = coords.iter().map(|c| c.abs()).collect();
    let mut max = 0.0f64;
    let mut found_nan = false;
    for &a in &v {
        found_nan |= a.is_nan();
        if a > max {
            max = a;
        }
    }
    vector_norm(&mut v, max, found_nan)
}

/// `math.dist(p, q)` for 2-D points.
#[inline]
pub fn dist(p: (f64, f64), q: (f64, f64)) -> f64 {
    hypot(p.0 - q.0, p.1 - q.1)
}

/// Python `min(a, b)`: keeps `a` unless `b < a`.
#[inline(always)]
pub fn min(a: f64, b: f64) -> f64 {
    if b < a { b } else { a }
}

/// Python `max(a, b)`: keeps `a` unless `b > a`.
#[inline(always)]
pub fn max(a: f64, b: f64) -> f64 {
    if b > a { b } else { a }
}

/// Builtin `sum(floats)` as CPython 3.12+ computes it: NOT a left fold but
/// Neumaier-compensated summation, with the compensation added once at the end
/// (Python/bltinmodule.c `builtin_sum_impl`, float path). The int start value
/// 0 is absorbed by the first item exactly, as `0 + x == x`.
pub fn sum<I: IntoIterator<Item = f64>>(items: I) -> f64 {
    let mut it = items.into_iter();
    let mut f = match it.next() {
        None => return 0.0, // the int 0 in Python; callers needing int-ness handle it
        Some(x) => 0.0 + x,
    };
    let mut c = 0.0f64;
    for x in it {
        let t = f + x;
        if f.abs() >= x.abs() {
            c += (f - t) + x;
        } else {
            c += (x - t) + f;
        }
        f = t;
    }
    if c != 0.0 && c.is_finite() {
        f += c;
    }
    f
}

/// CPython `_float_div_mod`: `(vx // wx, vx % wx)`.
pub fn divmod(vx: f64, wx: f64) -> (f64, f64) {
    let mut m = vx % wx; // Rust's f64 `%` is C fmod
    let mut div = (vx - m) / wx;
    if m != 0.0 {
        if (wx < 0.0) != (m < 0.0) {
            m += wx;
            div -= 1.0;
        }
    } else {
        m = 0.0f64.copysign(wx);
    }
    let floordiv = if div != 0.0 {
        let mut f = div.floor();
        if div - f > 0.5 {
            f += 1.0;
        }
        f
    } else {
        0.0f64.copysign(vx / wx)
    };
    (floordiv, m)
}

/// Python float `a // b`.
#[inline]
pub fn floordiv(a: f64, b: f64) -> f64 {
    divmod(a, b).0
}

/// Python float `a % b`.
#[inline]
pub fn fmod(a: f64, b: f64) -> f64 {
    divmod(a, b).1
}

/// Python `int(x)` for a finite float in i64 range (truncation toward zero).
#[inline(always)]
pub fn int(x: f64) -> i64 {
    x.trunc() as i64
}

/// Python 3 `round(x)` (no ndigits): nearest integer, ties to even.
#[inline(always)]
pub fn round(x: f64) -> i64 {
    x.round_ties_even() as i64
}

/// Python `round(x, ndigits)` for a float: CPython rounds the EXACT binary
/// value to `ndigits` decimals, ties to even (`_Py_dg_dtoa` mode 3), and reads
/// the digits back correctly rounded. Rust's `{:.N}` formatting is the same
/// exact-decimal, ties-to-even rounding, and `parse` is correctly rounded.
pub fn round_ndigits(x: f64, ndigits: usize) -> f64 {
    if !x.is_finite() {
        return x;
    }
    format!("{:.*}", ndigits, x).parse().unwrap()
}

/// `math.sin`: the libm call, never merged with a `cos` (see module docs).
#[inline(never)]
pub fn sin(x: f64) -> f64 {
    x.sin()
}

/// `math.cos`: the libm call, never merged with a `sin` (see module docs).
#[inline(never)]
pub fn cos(x: f64) -> f64 {
    x.cos()
}

/// Python float `x ** y` (`float_pow`: libm `pow` for finite operands).
///
/// NOT `x * x` for `y == 2`: Apple's libm `pow(x, 2.0)` differs from the
/// correctly rounded `x * x` in ~0.13% of arguments (measured: 2577 of 2M in
/// CPython itself), and LLVM folds a constant `powf(2.0)` into `x * x`. The
/// exponent goes through `black_box` so the real libm call always happens. So does the base:
/// LLVM rewrites `pow(10.0, y)` into `exp10(y)` and `pow(2.0, y)` into `exp2(y)` for a constant
/// base, and those are not libm's `pow` (hdist's `np.geomspace` missed by one ulp).
#[inline]
pub fn pow(x: f64, y: f64) -> f64 {
    std::hint::black_box(x).powf(std::hint::black_box(y))
}

/// Python `math.radians` (`x * (pi / 180)`).
#[inline(always)]
pub fn radians(x: f64) -> f64 {
    x * (std::f64::consts::PI / 180.0)
}

/// Python `math.degrees` (`x * (180 / pi)`).
#[inline(always)]
pub fn degrees(x: f64) -> f64 {
    x * (180.0 / std::f64::consts::PI)
}

/// Shortest round-trip digits and decimal exponent of a finite non-zero
/// |x|: x = 0.d1d2d3... * 10^exp10 (i.e. `decpt` in dtoa terms).
fn shortest_digits(x: f64) -> (String, i32) {
    // Rust's `{:e}` prints the shortest round-trip representation, like dtoa mode 0.
    let s = format!("{:e}", x.abs());
    let (mant, exp) = s.split_once('e').unwrap();
    let e: i32 = exp.parse().unwrap();
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    (digits, e + 1)
}

/// Python `repr(float)` / `str(float)`.
pub fn repr(x: f64) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    if x == 0.0 {
        return if x.is_sign_negative() { "-0.0".into() } else { "0.0".into() };
    }
    let sign = if x < 0.0 { "-" } else { "" };
    let (digits, decpt) = shortest_digits(x);
    let n = digits.len() as i32;
    // float_repr_style 'r': fixed when -4 < decpt <= 16, else exponent
    let body = if decpt > -4 && decpt <= 16 {
        if decpt <= 0 {
            format!("0.{}{}", "0".repeat((-decpt) as usize), digits)
        } else if decpt >= n {
            format!("{}{}.0", digits, "0".repeat((decpt - n) as usize))
        } else {
            format!("{}.{}", &digits[..decpt as usize], &digits[decpt as usize..])
        }
    } else {
        let e = decpt - 1;
        let mant = if n == 1 { digits.clone() } else { format!("{}.{}", &digits[..1], &digits[1..]) };
        format!("{}e{}{:02}", mant, if e < 0 { '-' } else { '+' }, e.abs())
    };
    format!("{sign}{body}")
}

/// Python `format(x, "g")` (precision 6).
pub fn format_g(x: f64) -> String {
    format_g_prec(x, 6)
}

/// Python `format(x, ".{p}g")`.
pub fn format_g_prec(x: f64, prec: usize) -> String {
    if x.is_nan() {
        return "nan".into();
    }
    if x.is_infinite() {
        return if x > 0.0 { "inf".into() } else { "-inf".into() };
    }
    let p = prec.max(1);
    if x == 0.0 {
        return if x.is_sign_negative() { "-0".into() } else { "0".into() };
    }
    // exact decimal rounding to p significant digits (Rust rounds the exact
    // binary value half-to-even, as CPython's dtoa does)
    let s = format!("{:.*e}", p - 1, x.abs());
    let (mant, exp) = s.split_once('e').unwrap();
    let e: i32 = exp.parse().unwrap();
    let sign = if x < 0.0 { "-" } else { "" };
    let digits: String = mant.chars().filter(|c| *c != '.').collect();
    let body = if e >= -4 && e < p as i32 {
        let decpt = e + 1;
        let mut s = if decpt <= 0 {
            format!("0.{}{}", "0".repeat((-decpt) as usize), digits)
        } else if decpt as usize >= digits.len() {
            format!("{}{}", digits, "0".repeat(decpt as usize - digits.len()))
        } else {
            format!("{}.{}", &digits[..decpt as usize], &digits[decpt as usize..])
        };
        if s.contains('.') {
            s = s.trim_end_matches('0').trim_end_matches('.').to_string();
        }
        s
    } else {
        let mut m = if digits.len() > 1 { format!("{}.{}", &digits[..1], &digits[1..]) } else { digits };
        if m.contains('.') {
            m = m.trim_end_matches('0').trim_end_matches('.').to_string();
        }
        format!("{}e{}{:02}", m, if e < 0 { '-' } else { '+' }, e.abs())
    };
    format!("{sign}{body}")
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn hypot_simple() {
        assert_eq!(hypot(3.0, 4.0), 5.0);
        assert_eq!(hypot(0.0, 0.0), 0.0);
        assert_eq!(hypot(-2.0, 0.0), 2.0);
        assert!(hypot(f64::NAN, 1.0).is_nan());
        assert_eq!(hypot(f64::INFINITY, f64::NAN), f64::INFINITY);
        assert_eq!(hypot_n(&[3.0, 4.0]), 5.0);
        assert_eq!(hypot_n(&[-7.0]), 7.0);
    }

    #[test]
    fn hypot_known_python_values() {
        // values printed by CPython 3.13: repr(math.hypot(a, b))
        assert_eq!(hypot(0.1, 0.2), 0.223606797749979);
        assert_eq!(hypot(1e-310, 3e-310), 3.1622776601684e-310);
        assert_eq!(hypot(123.456, 7.89e-3), 123.45600025212262);
        assert_eq!(hypot(1e300, 1e300), 1.4142135623730952e+300);
        assert_eq!(hypot_n(&[0.1, 0.2, 0.3]).to_bits(), 0x3FD7F254DAB9CC3A);
    }

    #[test]
    fn format_g_ties_half_even_like_python() {
        assert_eq!(format_g_prec(0.125, 2), "0.12");
        assert_eq!(format_g_prec(2.5, 1), "2");
    }

    #[test]
    fn floordiv_matches_python() {
        assert_eq!(floordiv(7.0, 2.0), 3.0);
        assert_eq!(floordiv(-7.0, 2.0), -4.0);
        assert_eq!(fmod(-7.0, 2.0), 1.0);
        assert_eq!(fmod(7.0, -2.0), -1.0);
        assert_eq!(floordiv(0.0, 1.25), 0.0);
        // the classic: 1 // 0.1 == 9.0 in Python (0.1 is slightly above 1/10)
        assert_eq!(floordiv(1.0, 0.1), 9.0);
        assert_eq!(fmod(1.0, 0.1), 0.09999999999999995);
        assert!(floordiv(-0.0, 3.0).is_sign_negative());
    }

    #[test]
    fn min_max_keep_first() {
        assert!(min(0.0, -0.0).is_sign_positive());
        assert!(max(-0.0, 0.0).is_sign_negative());
        assert!(min(f64::NAN, 1.0).is_nan());
        assert_eq!(min(1.0, f64::NAN), 1.0);
    }

    #[test]
    fn repr_matches_python() {
        let cases = [
            (3.0, "3.0"), (0.1, "0.1"), (-2.5, "-2.5"), (1e16, "1e+16"),
            (1234567890123456.0, "1234567890123456.0"), (1e-5, "1e-05"),
            (0.0001, "0.0001"), (123.456, "123.456"), (1.5e300, "1.5e+300"),
            (0.1 + 0.2, "0.30000000000000004"), (-0.0, "-0.0"), (2e-7, "2e-07"),
        ];
        for (x, s) in cases {
            assert_eq!(repr(x), s, "repr({x:e})");
        }
    }

    #[test]
    fn format_g_matches_python() {
        let cases = [
            (100.0, "100"), (70.5, "70.5"), (1234567.0, "1.23457e+06"), (0.0001, "0.0001"),
            (0.00001234, "1.234e-05"), (123456.0, "123456"), (1.0 / 3.0, "0.333333"),
            (-2.0, "-2"), (0.0, "0"), (999999.5, "1e+06"),
        ];
        for (x, s) in cases {
            assert_eq!(format_g(x), s, "format_g({x:e})");
        }
    }
}
