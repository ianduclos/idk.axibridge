//! JavaScript's `Math` as V8 (node 23, arm64) computes it, for ports of JavaScript engines
//! (the Territory bench, `src/territory/`). Not the platform libm: V8 runs fdlibm
//! (`src/base/ieee754.cc`) compiled by clang, which contracts `a*b + c` inside one expression
//! into a fused multiply-add on arm64. The functions below are fdlibm 5.3 (transcribed from
//! OpenJDK 21's `FdLibm.java`, a faithful port) with exactly those contractions ([`fm`]).
//!
//! Measured against node on 400,000 inputs per function (wide ranges, see
//! `parity/territory.py --math`): `exp`, `log`, `tanh`, `atan2` and `hypot` are bit-identical
//! everywhere; `sin` and `cos` are bit-identical below |x| = 136 and differ by one ulp on 38 of
//! 400,000 larger arguments (the engine never passes more than 14); `pow` is NOT V8's: V8's
//! differs from fdlibm's by one ulp on about 4.7 % of inputs for a reason not found (not
//! contraction, not `exp(y log x)`, not the platform's). See the module docs of `territory`.
#![allow(clippy::excessive_precision, clippy::many_single_char_names)]

#[inline]
fn hi(x: f64) -> i32 {
    (x.to_bits() >> 32) as i32
}
#[inline]
fn lo(x: f64) -> i32 {
    x.to_bits() as i32
}
#[inline]
fn with_hi(x: f64, h: i32) -> f64 {
    f64::from_bits((x.to_bits() & 0xffff_ffff) | ((h as u32 as u64) << 32))
}
#[inline]
fn with_lo(x: f64, l: i32) -> f64 {
    f64::from_bits((x.to_bits() & 0xffff_ffff_0000_0000) | (l as u32 as u64))
}
#[inline]
fn hilo(h: i32, l: i32) -> f64 {
    f64::from_bits(((h as u32 as u64) << 32) | (l as u32 as u64))
}
/// `a*b + c` as clang contracts it: one rounding.
#[inline]
fn fm(a: f64, b: f64, c: f64) -> f64 {
    a.mul_add(b, c)
}
pub fn exp(mut x: f64) -> f64 {
    const HALF: [f64; 2] = [0.5, -0.5];
    const HUGE: f64 = 1.0e300;
    const TWOM1000: f64 = 9.33263618503218878990e-302;
    const O_THRESHOLD: f64 = 7.09782712893383973096e+02;
    const U_THRESHOLD: f64 = -7.45133219101941108420e+02;
    const LN2HI: [f64; 2] = [6.93147180369123816490e-01, -6.93147180369123816490e-01];
    const LN2LO: [f64; 2] = [1.90821492927058770002e-10, -1.90821492927058770002e-10];
    const INVLN2: f64 = 1.44269504088896338700e+00;
    const P1: f64 = 1.66666666666666019037e-01;
    const P2: f64 = -2.77777777770155933842e-03;
    const P3: f64 = 6.61375632143793436117e-05;
    const P4: f64 = -1.65339022054652515390e-06;
    const P5: f64 = 4.13813679705723846039e-08;
    let (mut hi_, mut lo_, mut k) = (0.0, 0.0, 0i32);
    let mut hx = hi(x);
    let xsb = ((hx >> 31) & 1) as usize;
    hx &= 0x7fffffff;
    if hx >= 0x40862E42 {
        if hx >= 0x7ff00000 {
            if ((hx & 0xfffff) | lo(x)) != 0 { return x + x; }
            return if xsb == 0 { x } else { 0.0 };
        }
        if x > O_THRESHOLD { return HUGE * HUGE; }
        if x < U_THRESHOLD { return TWOM1000 * TWOM1000; }
    }
    if hx > 0x3fd62e42 {
        if hx < 0x3FF0A2B2 {
            hi_ = x - LN2HI[xsb];
            lo_ = LN2LO[xsb];
            k = 1 - xsb as i32 - xsb as i32;
        } else {
            k = fm(INVLN2, x, HALF[xsb]) as i32;
            let t = k as f64;
            hi_ = fm(-t, LN2HI[0], x);
            lo_ = t * LN2LO[0];
        }
        x = hi_ - lo_;
    } else if hx < 0x3e300000 {
        if HUGE + x > 1.0 { return 1.0 + x; }
    } else {
        k = 0;
    }
    let t = x * x;
    let c = fm(-t, fm(t, fm(t, fm(t, fm(t, P5, P4), P3), P2), P1), x);
    if k == 0 { return 1.0 - ((x * c) / (c - 2.0) - x); }
    let y = 1.0 - ((lo_ - (x * c) / (2.0 - c)) - hi_);
    if k >= -1021 { with_hi(y, hi(y) + (k << 20)) } else { with_hi(y, hi(y) + ((k + 1000) << 20)) * TWOM1000 }
}

fn kernel_sin(x: f64, y: f64, iy: i32) -> f64 {
    const S1: f64 = -0.16666666666666632;
    const S2: f64 = 0.00833333333332249;
    const S3: f64 = -0.0001984126982985795;
    const S4: f64 = 2.7557313707070068e-06;
    const S5: f64 = -2.5050760253406863e-08;
    const S6: f64 = 1.58969099521155e-10;
    let ix = hi(x) & 0x7fffffff;
    if ix < 0x3e400000 && (x as i32) == 0 { return x; }
    let z = x * x;
    let v = z * x;
    let r = fm(z, fm(z, fm(z, fm(z, S6, S5), S4), S3), S2);
    if iy == 0 { fm(v, fm(z, r, S1), x) } else { x - (fm(-v, S1, fm(z, fm(-v, r, 0.5 * y), -y))) }
}

fn kernel_cos(x: f64, y: f64) -> f64 {
    const C1: f64 = 0.0416666666666666;
    const C2: f64 = -0.001388888888887411;
    const C3: f64 = 2.480158728947673e-05;
    const C4: f64 = -2.7557314351390663e-07;
    const C5: f64 = 2.087572321298175e-09;
    const C6: f64 = -1.1359647557788195e-11;
    let ix = hi(x) & 0x7fffffff;
    if ix < 0x3e400000 && (x as i32) == 0 { return 1.0; }
    let z = x * x;
    let r = z * fm(z, fm(z, fm(z, fm(z, fm(z, C6, C5), C4), C3), C2), C1);
    if ix < 0x3FD33333 {
        1.0 - fm(0.5, z, -fm(z, r, -(x * y)))
    } else {
        let qx = if ix > 0x3fe90000 { 0.28125 } else { hilo(ix - 0x00200000, 0) };
        let hz = fm(0.5, z, -qx);
        let a = 1.0 - qx;
        a - (hz - fm(z, r, -(x * y)))
    }
}

/// `__ieee754_rem_pio2` for |x| <= 2^20 * pi/2; None beyond (the engine never goes there).
fn rem_pio2(x: f64) -> Option<(i32, f64, f64)> {
    const NPIO2_HW: [i32; 32] = [
        0x3FF921FB, 0x400921FB, 0x4012D97C, 0x401921FB, 0x401F6A7A, 0x4022D97C, 0x4025FDBB, 0x402921FB, 0x402C463A, 0x402F6A7A,
        0x4031475C, 0x4032D97C, 0x40346B9C, 0x4035FDBB, 0x40378FDB, 0x403921FB, 0x403AB41B, 0x403C463A, 0x403DD85A, 0x403F6A7A,
        0x40407E4C, 0x4041475C, 0x4042106C, 0x4042D97C, 0x4043A28C, 0x40446B9C, 0x404534AC, 0x4045FDBB, 0x4046C6CB, 0x40478FDB,
        0x404858EB, 0x404921FB,
    ];
    const INVPIO2: f64 = 0.6366197723675814;
    const PIO2_1: f64 = 1.5707963267341256;
    const PIO2_1T: f64 = 6.077100506506192e-11;
    const PIO2_2: f64 = 6.077100506303966e-11;
    const PIO2_2T: f64 = 2.0222662487959506e-21;
    const PIO2_3: f64 = 2.0222662487111665e-21;
    const PIO2_3T: f64 = 8.4784276603689e-32;
    let hx = hi(x);
    let ix = hx & 0x7fffffff;
    if ix <= 0x3fe921fb { return Some((0, x, 0.0)); }
    if ix < 0x4002d97c {
        if hx > 0 {
            let mut z = x - PIO2_1;
            if ix != 0x3ff921fb {
                let y0 = z - PIO2_1T;
                return Some((1, y0, (z - y0) - PIO2_1T));
            }
            z -= PIO2_2;
            let y0 = z - PIO2_2T;
            return Some((1, y0, (z - y0) - PIO2_2T));
        }
        let mut z = x + PIO2_1;
        if ix != 0x3ff921fb {
            let y0 = z + PIO2_1T;
            return Some((-1, y0, (z - y0) + PIO2_1T));
        }
        z += PIO2_2;
        let y0 = z + PIO2_2T;
        return Some((-1, y0, (z - y0) + PIO2_2T));
    }
    if ix <= 0x413921fb {
        let mut t = x.abs();
        let n = fm(t, INVPIO2, 0.5) as i32;
        let fnn = n as f64;
        let mut r = fm(-fnn, PIO2_1, t);
        let mut w = fnn * PIO2_1T;
        let mut y0;
        if n < 32 && ix != NPIO2_HW[(n - 1) as usize] {
            y0 = r - w;
        } else {
            let j = ix >> 20;
            y0 = r - w;
            let mut i = j - ((hi(y0) >> 20) & 0x7ff);
            if i > 16 {
                t = r;
                w = fnn * PIO2_2;
                r = t - w;
                w = fm(fnn, PIO2_2T, -((t - r) - w));
                y0 = r - w;
                i = j - ((hi(y0) >> 20) & 0x7ff);
                if i > 49 {
                    t = r;
                    w = fnn * PIO2_3;
                    r = t - w;
                    w = fm(fnn, PIO2_3T, -((t - r) - w));
                    y0 = r - w;
                }
            }
        }
        let y1 = (r - y0) - w;
        return Some(if hx < 0 { (-n, -y0, -y1) } else { (n, y0, y1) });
    }
    None
}

pub fn sin(x: f64) -> f64 {
    let ix = hi(x) & 0x7fffffff;
    if ix <= 0x3fe921fb { return kernel_sin(x, 0.0, 0); }
    if ix >= 0x7ff00000 { return x - x; }
    match rem_pio2(x) {
        Some((n, y0, y1)) => match n & 3 {
            0 => kernel_sin(y0, y1, 1),
            1 => kernel_cos(y0, y1),
            2 => -kernel_sin(y0, y1, 1),
            _ => -kernel_cos(y0, y1),
        },
        None => x.sin(),
    }
}

pub fn cos(x: f64) -> f64 {
    let ix = hi(x) & 0x7fffffff;
    if ix <= 0x3fe921fb { return kernel_cos(x, 0.0); }
    if ix >= 0x7ff00000 { return x - x; }
    match rem_pio2(x) {
        Some((n, y0, y1)) => match n & 3 {
            0 => kernel_cos(y0, y1),
            1 => -kernel_sin(y0, y1, 1),
            2 => -kernel_cos(y0, y1),
            _ => kernel_sin(y0, y1, 1),
        },
        None => x.cos(),
    }
}

pub fn log(mut x: f64) -> f64 {
    const LN2_HI: f64 = 6.93147180369123816490e-01;
    const LN2_LO: f64 = 1.90821492927058770002e-10;
    const TWO54: f64 = 1.80143985094819840000e+16;
    const LG1: f64 = 6.666666666666735130e-01;
    const LG2: f64 = 3.999999999940941908e-01;
    const LG3: f64 = 2.857142874366239149e-01;
    const LG4: f64 = 2.222219843214978396e-01;
    const LG5: f64 = 1.818357216161805012e-01;
    const LG6: f64 = 1.531383769920937332e-01;
    const LG7: f64 = 1.479819860511658591e-01;
    let mut hx = hi(x);
    let lx = lo(x);
    let mut k = 0i32;
    if hx < 0x00100000 {
        if ((hx & 0x7fffffff) | lx) == 0 { return -TWO54 / 0.0; }
        if hx < 0 { return (x - x) / 0.0; }
        k -= 54;
        x *= TWO54;
        hx = hi(x);
    }
    if hx >= 0x7ff00000 { return x + x; }
    k += (hx >> 20) - 1023;
    hx &= 0x000fffff;
    let i = (hx + 0x95f64) & 0x100000;
    x = with_hi(x, hx | (i ^ 0x3ff00000));
    k += i >> 20;
    let f = x - 1.0;
    if (0x000fffff & (2 + hx)) < 3 {
        if f == 0.0 {
            if k == 0 { return 0.0; }
            let dk = k as f64;
            return fm(dk, LN2_HI, dk * LN2_LO);
        }
        let r = f * f * fm(-0.33333333333333333, f, 0.5);
        if k == 0 { return f - r; }
        let dk = k as f64;
        return fm(dk, LN2_HI, -((fm(-dk, LN2_LO, r)) - f));
    }
    let s = f / (2.0 + f);
    let dk = k as f64;
    let z = s * s;
    let mut i = hx - 0x6147a;
    let w = z * z;
    let j = 0x6b851 - hx;
    let t1 = w * fm(w, fm(w, LG6, LG4), LG2);
    let t2 = z * fm(w, fm(w, fm(w, LG7, LG5), LG3), LG1);
    i |= j;
    let r = t2 + t1;
    if i > 0 {
        let hfsq = 0.5 * f * f;
        if k == 0 { return f - fm(-s, hfsq + r, hfsq); }
        fm(dk, LN2_HI, -((hfsq - fm(s, hfsq + r, dk * LN2_LO)) - f))
    } else {
        if k == 0 { return fm(-s, f - r, f); }
        fm(dk, LN2_HI, -((fm(s, f - r, -(dk * LN2_LO))) - f))
    }
}

pub fn atan(mut x: f64) -> f64 {
    const ATANHI: [f64; 4] = [4.63647609000806093515e-01, 7.85398163397448278999e-01, 9.82793723247329054082e-01, 1.57079632679489655800e+00];
    const ATANLO: [f64; 4] = [2.26987774529616870924e-17, 3.06161699786838301793e-17, 1.39033110312309984516e-17, 6.12323399573676603587e-17];
    const AT: [f64; 11] = [
        3.33333333333329318027e-01, -1.99999999998764832476e-01, 1.42857142725034663711e-01, -1.11111104054623557880e-01,
        9.09088713343650656196e-02, -7.69187620504482999495e-02, 6.66107313738753120669e-02, -5.83357013379057348645e-02,
        4.97687799461593236017e-02, -3.65315727442169155270e-02, 1.62858201153657823623e-02,
    ];
    let hx = hi(x);
    let ix = hx & 0x7fffffff;
    let id: i32;
    if ix >= 0x44100000 {
        if ix > 0x7ff00000 || (ix == 0x7ff00000 && lo(x) != 0) { return x + x; }
        return if hx > 0 { ATANHI[3] + ATANLO[3] } else { -ATANHI[3] - ATANLO[3] };
    }
    if ix < 0x3fdc0000 {
        if ix < 0x3e200000 && 1.0e300 + x > 1.0 { return x; }
        id = -1;
    } else {
        x = x.abs();
        if ix < 0x3ff30000 {
            if ix < 0x3fe60000 { id = 0; x = (fm(2.0, x, -1.0)) / (2.0 + x); } else { id = 1; x = (x - 1.0) / (x + 1.0); }
        } else if ix < 0x40038000 {
            id = 2; x = (x - 1.5) / fm(1.5, x, 1.0);
        } else {
            id = 3; x = -1.0 / x;
        }
    }
    let z = x * x;
    let w = z * z;
    let s1 = z * fm(w, fm(w, fm(w, fm(w, fm(w, AT[10], AT[8]), AT[6]), AT[4]), AT[2]), AT[0]);
    let s2 = w * fm(w, fm(w, fm(w, fm(w, AT[9], AT[7]), AT[5]), AT[3]), AT[1]);
    if id < 0 { return fm(-x, s1 + s2, x); }
    let id = id as usize;
    let z = ATANHI[id] - ((fm(x, s1 + s2, -ATANLO[id])) - x);
    if hx < 0 { -z } else { z }
}

pub fn atan2(y: f64, x: f64) -> f64 {
    const TINY: f64 = 1.0e-300;
    const PI_O_4: f64 = 7.8539816339744827900E-01;
    const PI_O_2: f64 = 1.5707963267948965580E+00;
    const PI: f64 = 3.1415926535897931160E+00;
    const PI_LO: f64 = 1.2246467991473531772E-16;
    let hx = hi(x);
    let ix = hx & 0x7fffffff;
    let lx = lo(x);
    let hy = hi(y);
    let iy = hy & 0x7fffffff;
    let ly = lo(y);
    if x.is_nan() || y.is_nan() { return x + y; }
    if ((hx.wrapping_sub(0x3ff00000)) | lx) == 0 { return atan(y); }
    let m = ((hy >> 31) & 1) | ((hx >> 30) & 2);
    if (iy | ly) == 0 {
        return match m { 0 | 1 => y, 2 => PI + TINY, _ => -PI - TINY };
    }
    if (ix | lx) == 0 { return if hy < 0 { -PI_O_2 - TINY } else { PI_O_2 + TINY }; }
    if ix == 0x7ff00000 {
        if iy == 0x7ff00000 {
            return match m { 0 => PI_O_4 + TINY, 1 => -PI_O_4 - TINY, 2 => 3.0 * PI_O_4 + TINY, _ => -3.0 * PI_O_4 - TINY };
        }
        return match m { 0 => 0.0, 1 => -0.0, 2 => PI + TINY, _ => -PI - TINY };
    }
    if iy == 0x7ff00000 { return if hy < 0 { -PI_O_2 - TINY } else { PI_O_2 + TINY }; }
    let k = (iy - ix) >> 20;
    let z = if k > 60 { fm(0.5, PI_LO, PI_O_2) } else if hx < 0 && k < -60 { 0.0 } else { atan((y / x).abs()) };
    match m { 0 => z, 1 => -z, 2 => PI - (z - PI_LO), _ => (z - PI_LO) - PI }
}

pub fn expm1(mut x: f64) -> f64 {
    const HUGE: f64 = 1.0e300;
    const TINY: f64 = 1.0e-300;
    const O_THRESHOLD: f64 = 7.09782712893383973096e+02;
    const LN2_HI: f64 = 6.93147180369123816490e-01;
    const LN2_LO: f64 = 1.90821492927058770002e-10;
    const INVLN2: f64 = 1.44269504088896338700e+00;
    const Q1: f64 = -3.33333333333331316428e-02;
    const Q2: f64 = 1.58730158725481460165e-03;
    const Q3: f64 = -7.93650757867487942473e-05;
    const Q4: f64 = 4.00821782732936239552e-06;
    const Q5: f64 = -2.01099218183624371326e-07;
    let mut hx = hi(x);
    let xsb = hx & (0x80000000u32 as i32);
    hx &= 0x7fffffff;
    let mut c = 0.0;
    let k: i32;
    if hx >= 0x4043687A {
        if hx >= 0x40862E42 {
            if hx >= 0x7ff00000 {
                if ((hx & 0xfffff) | lo(x)) != 0 { return x + x; }
                return if xsb == 0 { x } else { -1.0 };
            }
            if x > O_THRESHOLD { return HUGE * HUGE; }
        }
        if xsb != 0 && x + TINY < 0.0 { return TINY - 1.0; }
    }
    if hx > 0x3fd62e42 {
        let (hi_, lo_);
        if hx < 0x3FF0A2B2 {
            if xsb == 0 { hi_ = x - LN2_HI; lo_ = LN2_LO; k = 1; } else { hi_ = x + LN2_HI; lo_ = -LN2_LO; k = -1; }
        } else {
            k = fm(INVLN2, x, if xsb == 0 { 0.5 } else { -0.5 }) as i32;
            let t = k as f64;
            hi_ = fm(-t, LN2_HI, x);
            lo_ = t * LN2_LO;
        }
        x = hi_ - lo_;
        c = (hi_ - x) - lo_;
    } else if hx < 0x3c900000 {
        let t = HUGE + x;
        return x - (t - (HUGE + x));
    } else {
        k = 0;
    }
    let hfx = 0.5 * x;
    let hxs = x * hfx;
    let r1 = fm(hxs, fm(hxs, fm(hxs, fm(hxs, fm(hxs, Q5, Q4), Q3), Q2), Q1), 1.0);
    let t = fm(-r1, hfx, 3.0);
    let mut e = hxs * ((r1 - t) / fm(-x, t, 6.0));
    if k == 0 { return x - fm(x, e, -hxs); }
    e = fm(x, e - c, -c);
    e -= hxs;
    if k == -1 { return fm(0.5, x - e, -0.5); }
    if k == 1 {
        return if x < -0.25 { -2.0 * (e - (x + 0.5)) } else { fm(2.0, x - e, 1.0) };
    }
    if k <= -2 || k > 56 {
        let y = 1.0 - (e - x);
        let y = with_hi(y, hi(y) + (k << 20));
        return y - 1.0;
    }
    if k < 20 {
        let t = with_hi(1.0, 0x3ff00000 - (0x200000 >> k));
        let y = t - (e - x);
        with_hi(y, hi(y) + (k << 20))
    } else {
        let t = with_hi(1.0, (0x3ff - k) << 20);
        let mut y = x - (e + t);
        y += 1.0;
        with_hi(y, hi(y) + (k << 20))
    }
}

pub fn tanh(x: f64) -> f64 {
    let jx = hi(x);
    let ix = jx & 0x7fffffff;
    if ix >= 0x7ff00000 { return if jx >= 0 { 1.0 / x + 1.0 } else { 1.0 / x - 1.0 }; }
    let z;
    if ix < 0x40360000 {
        if ix < 0x3c800000 { return x * (1.0 + x); }
        if ix >= 0x3ff00000 {
            let t = expm1(2.0 * x.abs());
            z = 1.0 - 2.0 / (t + 2.0);
        } else {
            let t = expm1(-2.0 * x.abs());
            z = -t / (t + 2.0);
        }
    } else {
        z = 1.0 - 1.0e-300;
    }
    if jx >= 0 { z } else { -z }
}

pub fn pow(x: f64, y: f64) -> f64 {
    const TWO53: f64 = 9007199254740992.0;
    const HUGE: f64 = 1.0e300;
    const TINY: f64 = 1.0e-300;
    const BP: [f64; 2] = [1.0, 1.5];
    const DP_H: [f64; 2] = [0.0, 5.84962487220764160156e-01];
    const DP_L: [f64; 2] = [0.0, 1.35003920212974897128e-08];
    const L1: f64 = 5.99999999999994648725e-01;
    const L2: f64 = 4.28571428578550184252e-01;
    const L3: f64 = 3.33333329818377432918e-01;
    const L4: f64 = 2.72728123808534006489e-01;
    const L5: f64 = 2.30660745775561754067e-01;
    const L6: f64 = 2.06975017800338417784e-01;
    const P1: f64 = 1.66666666666666019037e-01;
    const P2: f64 = -2.77777777770155933842e-03;
    const P3: f64 = 6.61375632143793436117e-05;
    const P4: f64 = -1.65339022054652515390e-06;
    const P5: f64 = 4.13813679705723846039e-08;
    const LG2: f64 = 6.93147180559945286227e-01;
    const LG2_H: f64 = 6.93147182464599609375e-01;
    const LG2_L: f64 = -1.90465429995776804525e-09;
    const OVT: f64 = 8.0085662595372944372e-17;
    const CP: f64 = 9.61796693925975554329e-01;
    const CP_H: f64 = 9.61796700954437255859e-01;
    const CP_L: f64 = -7.02846165095275826516e-09;
    const IVLN2: f64 = 1.44269504088896338700e+00;
    const IVLN2_H: f64 = 1.44269502162933349609e+00;
    const IVLN2_L: f64 = 1.92596299112661746887e-08;
    let hx = hi(x);
    let lx = lo(x) as u32;
    let hy = hi(y);
    let ly = lo(y) as u32;
    let mut ix = hx & 0x7fffffff;
    let iy = hy & 0x7fffffff;
    if (iy as u32 | ly) == 0 { return 1.0; }
    if hx == 0x3ff00000 && lx == 0 { return 1.0; }
    if ix > 0x7ff00000 || (ix == 0x7ff00000 && lx != 0) || iy > 0x7ff00000 || (iy == 0x7ff00000 && ly != 0) { return x + y; }
    let mut yisint = 0;
    if hx < 0 {
        if iy >= 0x43400000 { yisint = 2; }
        else if iy >= 0x3ff00000 {
            let k = (iy >> 20) - 0x3ff;
            if k > 20 {
                let j = ly >> (52 - k);
                if (j << (52 - k)) == ly { yisint = 2 - (j & 1) as i32; }
            } else if ly == 0 {
                let j = iy >> (20 - k);
                if (j << (20 - k)) == iy { yisint = 2 - (j & 1); }
            }
        }
    }
    if ly == 0 {
        if iy == 0x7ff00000 {
            if ((ix - 0x3ff00000) as u32 | lx) == 0 { return y - y; }
            if ix >= 0x3ff00000 { return if hy >= 0 { y } else { 0.0 }; }
            return if hy < 0 { -y } else { 0.0 };
        }
        if iy == 0x3ff00000 { return if hy < 0 { 1.0 / x } else { x }; }
        if hy == 0x40000000 { return x * x; }
        if hy == 0x3fe00000 && hx >= 0 { return x.sqrt(); }
    }
    let mut ax = x.abs();
    if lx == 0 && (ix == 0x7ff00000 || ix == 0 || ix == 0x3ff00000) {
        let mut z = ax;
        if hy < 0 { z = 1.0 / z; }
        if hx < 0 {
            if ((ix - 0x3ff00000) | yisint) == 0 { z = (z - z) / (z - z); }
            else if yisint == 1 { z = -z; }
        }
        return z;
    }
    let mut n = ((hx as u32) >> 31) as i32 - 1;
    if (n | yisint) == 0 { return (x - x) / (x - x); }
    let mut s = 1.0;
    if (n | (yisint - 1)) == 0 { s = -1.0; }
    let (t1, t2);
    if iy > 0x41e00000 {
        if iy > 0x43f00000 {
            if ix <= 0x3fefffff { return if hy < 0 { HUGE * HUGE } else { TINY * TINY }; }
            if ix >= 0x3ff00000 { return if hy > 0 { HUGE * HUGE } else { TINY * TINY }; }
        }
        if ix < 0x3fefffff { return if hy < 0 { s * HUGE * HUGE } else { s * TINY * TINY }; }
        if ix > 0x3ff00000 { return if hy > 0 { s * HUGE * HUGE } else { s * TINY * TINY }; }
        let t = ax - 1.0;
        let w = (t * t) * fm(-t, fm(-t, 0.25, 0.3333333333333333333333), 0.5);
        let u = IVLN2_H * t;
        let v = fm(t, IVLN2_L, -(w * IVLN2));
        let mut tt1 = u + v;
        tt1 = with_lo(tt1, 0);
        t1 = tt1;
        t2 = v - (t1 - u);
    } else {
        n = 0;
        if ix < 0x00100000 { ax *= TWO53; n -= 53; ix = hi(ax); }
        n += (ix >> 20) - 0x3ff;
        let j = ix & 0x000fffff;
        ix = j | 0x3ff00000;
        let k: usize;
        if j <= 0x3988E { k = 0; } else if j < 0xBB67A { k = 1; } else { k = 0; n += 1; ix -= 0x00100000; }
        ax = with_hi(ax, ix);
        let u = ax - BP[k];
        let v = 1.0 / (ax + BP[k]);
        let ss = u * v;
        let s_h = with_lo(ss, 0);
        let t_h = hilo(((ix >> 1) | 0x20000000) + 0x00080000 + ((k as i32) << 18), 0);
        let t_l = ax - (t_h - BP[k]);
        let s_l = v * fm(-s_h, t_l, fm(-s_h, t_h, u));
        let s2 = ss * ss;
        let mut r = s2 * s2 * fm(s2, fm(s2, fm(s2, fm(s2, fm(s2, L6, L5), L4), L3), L2), L1);
        r = fm(s_l, s_h + ss, r);
        let s2 = s_h * s_h;
        let t_h = with_lo(3.0 + s2 + r, 0);
        let t_l = r - ((t_h - 3.0) - s2);
        let u = s_h * t_h;
        let v = fm(s_l, t_h, t_l * ss);
        let p_h = with_lo(u + v, 0);
        let p_l = v - (p_h - u);
        let z_h = CP_H * p_h;
        let z_l = fm(CP_L, p_h, p_l * CP) + DP_L[k];
        let t = n as f64;
        t1 = with_lo(((z_h + z_l) + DP_H[k]) + t, 0);
        t2 = z_l - (((t1 - t) - DP_H[k]) - z_h);
    }
    let y1 = with_lo(y, 0);
    let p_l = fm(y - y1, t1, y * t2);
    let mut p_h = y1 * t1;
    let mut z = p_l + p_h;
    let j = hi(z);
    let i = lo(z);
    if j >= 0x40900000 {
        if ((j - 0x40900000) | i) != 0 { return s * HUGE * HUGE; }
        if p_l + OVT > z - p_h { return s * HUGE * HUGE; }
    } else if (j & 0x7fffffff) >= 0x4090cc00 {
        if ((j.wrapping_sub(0xc090cc00u32 as i32)) | i) != 0 { return s * TINY * TINY; }
        if p_l <= z - p_h { return s * TINY * TINY; }
    }
    let i = j & 0x7fffffff;
    let mut k = (i >> 20) - 0x3ff;
    let mut n = 0;
    if i > 0x3fe00000 {
        n = j + (0x00100000 >> (k + 1));
        k = ((n & 0x7fffffff) >> 20) - 0x3ff;
        let t = hilo(n & !(0x000fffff >> k), 0);
        n = ((n & 0x000fffff) | 0x00100000) >> (20 - k);
        if j < 0 { n = -n; }
        p_h -= t;
    }
    let t = with_lo(p_l + p_h, 0);
    let u = t * LG2_H;
    let v = fm(p_l - (t - p_h), LG2, t * LG2_L);
    z = u + v;
    let w = v - (z - u);
    let t = z * z;
    let t1 = fm(-t, fm(t, fm(t, fm(t, fm(t, P5, P4), P3), P2), P1), z);
    let r = (z * t1) / (t1 - 2.0) - fm(z, w, w);
    z = 1.0 - (r - z);
    let mut j = hi(z);
    j += n << 20;
    if (j >> 20) <= 0 { z = scalbn(z, n); } else { z = with_hi(z, j); }
    s * z
}

fn scalbn(x: f64, n: i32) -> f64 {
    let mut y = x;
    let mut n = n;
    if n > 1023 { y *= f64::from_bits(0x7fe0000000000000); n -= 1023; if n > 1023 { y *= f64::from_bits(0x7fe0000000000000); n -= 1023; if n > 1023 { n = 1023; } } }
    else if n < -1022 { y *= f64::from_bits(0x0010000000000000) * 9007199254740992.0; n += 1022 - 53; if n < -1022 { y *= f64::from_bits(0x0010000000000000) * 9007199254740992.0; n += 1022 - 53; if n < -1022 { n = -1022; } } }
    y * f64::from_bits(((0x3ff + n) as u64) << 52)
}

/// `Math.hypot(a, b)` (V8's builtin: scaled by the larger magnitude, Kahan-summed).
pub fn hypot(a: f64, b: f64) -> f64 {
    hypot_n(&[a, b])
}

/// `Math.hypot(...v)`.
pub fn hypot_n(v: &[f64]) -> f64 {
    let mut max = 0.0f64;
    let mut nan = false;
    for x in v {
        if x.is_nan() {
            nan = true;
        } else if x.abs() > max {
            max = x.abs();
        }
    }
    if max == f64::INFINITY {
        return max;
    }
    if nan {
        return f64::NAN;
    }
    if max == 0.0 {
        return 0.0;
    }
    let (mut sum, mut comp) = (0.0f64, 0.0f64);
    for x in v {
        let n = x.abs() / max;
        let s = n * n - comp;
        let p = sum + s;
        comp = (p - sum) - s;
        sum = p;
    }
    sum.sqrt() * max
}

/// `Math.round`: half rounds toward +infinity.
pub fn round(x: f64) -> f64 {
    let r = x.ceil();
    if r - 0.5 > x {
        r - 1.0
    } else {
        r
    }
}

/// `Math.max(a, b)`: NaN wins, +0 beats -0.
pub fn max(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if a > b || (a == b && b == 0.0 && b.is_sign_negative()) {
        a
    } else {
        b
    }
}

/// `Math.min(a, b)`: NaN wins, -0 beats +0.
pub fn min(a: f64, b: f64) -> f64 {
    if a.is_nan() || b.is_nan() {
        f64::NAN
    } else if a < b || (a == b && a == 0.0 && a.is_sign_negative()) {
        a
    } else {
        b
    }
}

/// `Math.sign`.
pub fn sign(x: f64) -> f64 {
    if x.is_nan() || x == 0.0 {
        x
    } else if x > 0.0 {
        1.0
    } else {
        -1.0
    }
}

/// ECMAScript `ToInt32`.
pub fn to_int32(x: f64) -> i32 {
    if !x.is_finite() {
        return 0;
    }
    let t = x.trunc();
    let m = t.rem_euclid(4294967296.0);
    m as u64 as u32 as i32
}

/// ECMAScript `ToUint32`.
pub fn to_uint32(x: f64) -> u32 {
    to_int32(x) as u32
}

#[cfg(test)]
mod tests {
    #[test]
    fn edges() {
        assert_eq!(super::round(2.5), 3.0);
        assert_eq!(super::round(-2.5), -2.0);
        assert_eq!(super::to_int32(4294967296.0 + 5.0), 5);
        assert_eq!(super::to_int32(-1.0), -1);
        assert_eq!(super::to_int32(2147483648.0), -2147483648);
        assert_eq!(super::hypot(3.0, 4.0), 5.0);
        assert_eq!(super::pow(2.0, 10.0), 1024.0);
        assert_eq!(super::exp(0.0), 1.0);
    }

    /// Against V8's own results (`parity/territory.py --math` writes them): every function on
    /// 400,000 inputs. Prints mismatch counts; `pow` and very large `sin`/`cos` are expected
    /// to differ (see the module docs), the rest must not.
    #[test]
    #[ignore]
    fn v8_compare() {
        let Some(path) = std::env::var_os("JSMATH_V8") else { return };
        let b = std::fs::read(path).unwrap();
        let v: Vec<f64> = b.chunks_exact(8).map(|c| f64::from_le_bytes(c.try_into().unwrap())).collect();
        let n = 400_000;
        let (a, bb) = (&v[..n], &v[n..2 * n]);
        let fns: [(&str, fn(f64, f64) -> f64, bool); 8] = [
            ("sin", |x, _| super::sin(x), false),
            ("cos", |x, _| super::cos(x), false),
            ("exp", |x, _| super::exp(x / 20.0), true),
            ("log", |x, _| super::log(x.abs() + 1e-12), true),
            ("tanh", |x, _| super::tanh(x / 5.0), true),
            ("atan2", |x, y| super::atan2(x, y), true),
            ("hypot", |x, y| super::hypot(x, y), true),
            ("pow", |x, y| super::pow(x.abs(), y / 100.0), false),
        ];
        for (k, (name, f, exact)) in fns.iter().enumerate() {
            let o = &v[(2 + k) * n..(3 + k) * n];
            let mut bad = 0;
            let mut bad_small = 0;
            for i in 0..n {
                let r = f(a[i], bb[i]);
                if r.to_bits() != o[i].to_bits() && !(r.is_nan() && o[i].is_nan()) {
                    bad += 1;
                    if a[i].abs() < 136.0 {
                        bad_small += 1;
                    }
                }
            }
            println!("{name}: {bad} mismatches of {n} ({bad_small} with |x| < 136)");
            if *exact {
                assert_eq!(bad, 0, "{name}");
            } else if *name != "pow" {
                assert_eq!(bad_small, 0, "{name} below 136");
            }
        }
    }
}

