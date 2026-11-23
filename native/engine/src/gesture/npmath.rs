//! numpy's arithmetic where its order of operations is part of the output.
//!
//! Each was measured against numpy 2.2.6 on this Mac (GESTURE-PORT.md, table (c)):
//!
//! * `np.sum` / `.sum()` / `np.mean` of float64: pairwise. Fewer than 8 values are a left fold
//!   from -0.0; up to 128 use eight accumulators combined as ((r0+r1)+(r2+r3))+((r4+r5)+(r6+r7))
//!   and then the tail; above that, a split at n/2 rounded down to a multiple of 8; and arrays
//!   longer than 8192 are summed in 8192-element chunks, added left to right. `sum(axis=1)` of
//!   a C-contiguous (N, k) array is the same rule per row.
//! * `np.interp`: `fma(slope, x - xp[j], fp[j])` (the wheel's C is FMA-contracted).
//! * `np.argpartition`: the generic introselect of `npysort/selection.cpp` (not SIMD on arm64).
//! * `np.linspace(0, stop, n)`: `i * step + start`, the last value `stop` exactly.
//! * libm where numpy calls libm: `asinh` (Rust's own `asinh` is not libm's), `hypot`.

const PW_BLOCKSIZE: usize = 128;
const BUFSIZE: usize = 8192;

fn pairwise(a: &[f64]) -> f64 {
    let n = a.len();
    if n < 8 {
        let mut r = -0.0;
        for &x in a {
            r += x;
        }
        r
    } else if n <= PW_BLOCKSIZE {
        let mut r = [a[0], a[1], a[2], a[3], a[4], a[5], a[6], a[7]];
        let mut i = 8;
        while i < n - (n % 8) {
            for j in 0..8 {
                r[j] += a[i + j];
            }
            i += 8;
        }
        let mut res = ((r[0] + r[1]) + (r[2] + r[3])) + ((r[4] + r[5]) + (r[6] + r[7]));
        while i < n {
            res += a[i];
            i += 1;
        }
        res
    } else {
        let mut n2 = n / 2;
        n2 -= n2 % 8;
        pairwise(&a[..n2]) + pairwise(&a[n2..])
    }
}

/// `np.sum(a)` of a contiguous float64 array (0.0 for an empty one).
pub fn sum(a: &[f64]) -> f64 {
    let mut res: Option<f64> = None;
    for chunk in a.chunks(BUFSIZE) {
        let v = pairwise(chunk);
        res = Some(match res {
            None => v,
            Some(r) => r + v,
        });
    }
    res.unwrap_or(0.0)
}

/// `np.mean(a)` of a non-empty float64 array.
pub fn mean(a: &[f64]) -> f64 {
    sum(a) / a.len() as f64
}

/// `np.cumsum(a)`: a left fold.
pub fn cumsum(a: &[f64]) -> Vec<f64> {
    let mut out = Vec::with_capacity(a.len());
    let mut acc = 0.0;
    for (i, &x) in a.iter().enumerate() {
        acc = if i == 0 { x } else { acc + x };
        out.push(acc);
    }
    out
}

/// `np.linspace(start, stop, num)` (endpoint=True, num >= 1).
pub fn linspace(start: f64, stop: f64, num: usize) -> Vec<f64> {
    if num == 1 {
        return vec![start];
    }
    let div = (num - 1) as f64;
    let delta = stop - start;
    let step = delta / div;
    let mut y: Vec<f64> = if step == 0.0 {
        (0..num).map(|i| (i as f64 / div) * delta + start).collect()
    } else {
        (0..num).map(|i| i as f64 * step + start).collect()
    };
    y[num - 1] = stop;
    y
}

/// The largest `i` with `xp[i] <= x` (numpy's `binary_search_with_guess` result for keys inside
/// `[xp[0], xp[-1]]`, whatever the guess).
fn last_le(xp: &[f64], x: f64) -> usize {
    xp.partition_point(|&v| v <= x) - 1
}

/// `np.interp(x, xp, fp)` (no left/right given, `xp` increasing, at least 2 points).
pub fn interp(x: &[f64], xp: &[f64], fp: &[f64]) -> Vec<f64> {
    let n = xp.len();
    let slopes: Option<Vec<f64>> =
        (n <= x.len()).then(|| (0..n - 1).map(|i| (fp[i + 1] - fp[i]) / (xp[i + 1] - xp[i])).collect());
    x.iter()
        .map(|&v| {
            if v.is_nan() {
                return v;
            }
            if v > xp[n - 1] {
                return fp[n - 1];
            }
            if v < xp[0] {
                return fp[0];
            }
            let j = last_le(xp, v);
            if j == n - 1 {
                return fp[j];
            }
            if xp[j] == v {
                return fp[j];
            }
            let slope = match &slopes {
                Some(s) => s[j],
                None => (fp[j + 1] - fp[j]) / (xp[j + 1] - xp[j]),
            };
            let mut r = slope.mul_add(v - xp[j], fp[j]);
            if r.is_nan() {
                r = slope.mul_add(v - xp[j + 1], fp[j + 1]);
                if r.is_nan() && fp[j] == fp[j + 1] {
                    r = fp[j];
                }
            }
            r
        })
        .collect()
}

#[inline]
fn less(a: f64, b: f64) -> bool {
    a < b || (b.is_nan() && !a.is_nan())
}

fn msb(mut n: usize) -> i64 {
    let mut d = 0;
    while n > 1 {
        n >>= 1;
        d += 1;
    }
    d
}

/// The arg-partition's working array: (value, index) pairs moved together, so a comparison reads
/// the value beside its index (numpy reads `v[tosort[i]]`; the comparisons and swaps are the same).
struct Sel {
    idx: Vec<(f64, usize)>,
}

impl Sel {
    #[inline]
    fn val(&self, i: usize) -> f64 {
        self.idx[i].0
    }

    fn dumb_select(&mut self, lo: usize, num: usize, kth: usize) {
        for i in 0..=kth {
            let mut mi = i;
            let mut mv = self.val(lo + i);
            for k in i + 1..num {
                if less(self.val(lo + k), mv) {
                    mi = k;
                    mv = self.val(lo + k);
                }
            }
            self.idx.swap(lo + i, lo + mi);
        }
    }

    fn median3_swap(&mut self, low: usize, mid: usize, high: usize) {
        if less(self.val(high), self.val(mid)) {
            self.idx.swap(high, mid);
        }
        if less(self.val(high), self.val(low)) {
            self.idx.swap(high, low);
        }
        if less(self.val(low), self.val(mid)) {
            self.idx.swap(low, mid);
        }
        self.idx.swap(mid, low + 1);
    }

    fn median5(&mut self, o: usize) -> usize {
        if less(self.val(o + 1), self.val(o)) {
            self.idx.swap(o + 1, o);
        }
        if less(self.val(o + 4), self.val(o + 3)) {
            self.idx.swap(o + 4, o + 3);
        }
        if less(self.val(o + 3), self.val(o)) {
            self.idx.swap(o + 3, o);
        }
        if less(self.val(o + 4), self.val(o + 1)) {
            self.idx.swap(o + 4, o + 1);
        }
        if less(self.val(o + 2), self.val(o + 1)) {
            self.idx.swap(o + 2, o + 1);
        }
        if less(self.val(o + 3), self.val(o + 2)) {
            return if less(self.val(o + 3), self.val(o + 1)) { 1 } else { 3 };
        }
        2
    }

    fn median_of_median5(&mut self, o: usize, num: usize) -> usize {
        let nmed = num / 5;
        let mut subleft = 0;
        for i in 0..nmed {
            let m = self.median5(o + subleft);
            self.idx.swap(o + subleft + m, o + i);
            subleft += 5;
        }
        if nmed > 2 {
            self.introselect(o, nmed, nmed / 2, None);
        }
        nmed / 2
    }

    /// `introselect_` on `idx[o .. o + num]`; indices below are relative to `o`.
    fn introselect(&mut self, o: usize, num: usize, kth: usize, mut pivots: Option<&mut Vec<usize>>) {
        let mut low = 0usize;
        let mut high = num - 1;
        if let Some(pv) = pivots.as_deref_mut() {
            while let Some(&p) = pv.last() {
                if p > kth {
                    high = p - 1;
                    break;
                } else if p == kth {
                    return;
                }
                low = p + 1;
                pv.pop();
            }
        }
        // `store_pivot`: only pivots at or above kth are useful to a later, larger kth
        let store = |pv: &mut Option<&mut Vec<usize>>, p: usize| {
            if let Some(v) = pv.as_deref_mut() {
                if p == kth && v.len() == 50 {
                    *v.last_mut().unwrap() = p;
                } else if p >= kth && v.len() < 50 {
                    v.push(p);
                }
            }
        };
        if kth - low < 3 {
            self.dumb_select(o + low, high - low + 1, kth - low);
            store(&mut pivots, kth);
            return;
        }
        if kth == num - 1 {
            let mut maxidx = low;
            let mut maxval = self.val(o + low);
            for k in low + 1..num {
                if !less(self.val(o + k), maxval) {
                    maxidx = k;
                    maxval = self.val(o + k);
                }
            }
            self.idx.swap(o + kth, o + maxidx);
            return;
        }
        let mut depth = msb(num) * 2;
        while low + 1 < high {
            let mut ll = low + 1;
            let mut hh = high;
            if depth > 0 || hh - ll < 5 {
                let mid = low + (high - low) / 2;
                self.median3_swap(o + low, o + mid, o + high);
            } else {
                let mut mid = ll + self.median_of_median5(o + ll, hh - ll);
                mid -= 1;
                self.idx.swap(o + mid, o + low);
                ll -= 1;
                hh += 1;
            }
            depth -= 1;
            let piv = self.val(o + low);
            loop {
                ll += 1;
                while less(self.val(o + ll), piv) {
                    ll += 1;
                }
                hh -= 1;
                while less(piv, self.val(o + hh)) {
                    hh -= 1;
                }
                if hh < ll {
                    break;
                }
                self.idx.swap(o + ll, o + hh);
            }
            self.idx.swap(o + low, o + hh);
            if hh != kth {
                store(&mut pivots, hh);
            }
            if hh >= kth {
                high = hh - 1;
            }
            if hh <= kth {
                low = ll;
            }
        }
        if high == low + 1 && less(self.val(o + high), self.val(o + low)) {
            self.idx.swap(o + high, o + low);
        }
        store(&mut pivots, kth);
    }
}

/// `np.argpartition(v, kth)` (one kth, `kth < len(v)`): the full index order numpy returns.
pub fn argpartition(v: &[f64], kth: usize) -> Vec<usize> {
    let mut s = Sel { idx: v.iter().copied().zip(0..).collect() };
    let mut pivots = Vec::new();
    s.introselect(0, v.len(), kth, Some(&mut pivots));
    s.idx.into_iter().map(|(_, i)| i).collect()
}

extern "C" {
    #[link_name = "asinh"]
    fn c_asinh(x: f64) -> f64;
    #[link_name = "hypot"]
    fn c_hypot(x: f64, y: f64) -> f64;
}

/// `np.arcsinh` (libm's `asinh`; Rust's `f64::asinh` is its own formula).
#[inline(never)]
pub fn asinh(x: f64) -> f64 {
    unsafe { c_asinh(x) }
}

/// `np.hypot` (libm's `hypot`, not CPython's `math.hypot`).
#[inline(never)]
pub fn hypot(x: f64, y: f64) -> f64 {
    unsafe { c_hypot(x, y) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn pairwise_small_is_a_left_fold() {
        let a = [0.1, 0.2, 0.3];
        assert_eq!(sum(&a).to_bits(), ((-0.0f64 + 0.1) + 0.2 + 0.3).to_bits());
    }

    #[test]
    fn linspace_ends_on_stop() {
        let y = linspace(0.0, 10.3, 8);
        assert_eq!(y[0], 0.0);
        assert_eq!(y[7], 10.3);
    }

    #[test]
    fn argpartition_puts_the_k_smallest_first() {
        let v: Vec<f64> = (0..50).map(|i| ((i * 37) % 50) as f64).collect();
        let idx = argpartition(&v, 11);
        let mut first: Vec<f64> = idx[..12].iter().map(|&i| v[i]).collect();
        first.sort_by(f64::total_cmp);
        assert_eq!(first, (0..12).map(|i| i as f64).collect::<Vec<_>>());
    }
}

/// `np.percentile(a, q)` (method linear: virtual index `(n - 1) * (q / 100)`, numpy's `_lerp`).
pub fn percentile(a: &[f64], q: f64) -> f64 {
    quantile(a, q / 100.0)
}

/// `np.quantile(a, q)` (method linear): numpy's percentile without the division by 100.
pub fn quantile(a: &[f64], qq: f64) -> f64 {
    let mut s = a.to_vec();
    s.sort_by(f64::total_cmp);
    let n = s.len();
    let vi = (n - 1) as f64 * qq;
    let lo = vi.floor();
    let g = vi - lo;
    let lo = (lo as usize).min(n - 1);
    let hi = (lo + 1).min(n - 1);
    let d = s[hi] - s[lo];
    if g >= 0.5 { s[hi] - d * (1.0 - g) } else { s[lo] + d * g }
}

/// `np.median(a)`.
pub fn median(a: &[f64]) -> f64 {
    let mut s = a.to_vec();
    s.sort_by(f64::total_cmp);
    let n = s.len();
    if n % 2 == 1 {
        s[n / 2]
    } else {
        sum(&[s[n / 2 - 1], s[n / 2]]) / 2.0
    }
}

/// Python's / numpy's float `%` (`npy_divmod`): the result has the divisor's sign.
pub fn pymod(a: f64, b: f64) -> f64 {
    crate::pyfloat::fmod(a, b)
}

/// `np.unwrap(p)` (period 2*pi, discont pi).
pub fn unwrap(p: &[f64]) -> Vec<f64> {
    let pi = std::f64::consts::PI;
    let mut out = p.to_vec();
    let mut acc = 0.0;
    for i in 1..p.len() {
        let dd = p[i] - p[i - 1];
        let mut ddmod = pymod(dd - (-pi), 2.0 * pi) + (-pi);
        if ddmod == -pi && dd > 0.0 {
            ddmod = pi;
        }
        let mut corr = ddmod - dd;
        if dd.abs() < pi {
            corr = 0.0;
        }
        acc = if i == 1 { corr } else { acc + corr };
        out[i] = p[i] + acc;
    }
    out
}

/// `np.gradient(f)` of a 1-D array (edge order 1), as numpy computes it.
pub fn gradient(f: &[f64]) -> Vec<f64> {
    let n = f.len();
    let mut g = vec![0.0; n];
    for i in 1..n - 1 {
        g[i] = (f[i + 1] - f[i - 1]) / 2.0;
    }
    g[0] = f[1] - f[0];
    g[n - 1] = f[n - 1] - f[n - 2];
    g
}

/// `np.linspace(start, stop, num, endpoint=False)`.
pub fn linspace_open(start: f64, stop: f64, num: usize) -> Vec<f64> {
    let step = (stop - start) / num as f64;
    (0..num).map(|i| i as f64 * step + start).collect()
}
