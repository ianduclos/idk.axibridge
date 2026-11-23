//! CPython's `random.Random`: MT19937 with CPython's seeding and its
//! `random()`, `getrandbits`, `randrange`, `randint`, `choice`, `uniform`,
//! `gauss` algorithms (Lib/random.py + Modules/_randommodule.c, 3.13).
//!
//! Only integer seeds are supported (`random.Random(int)`): that is the only
//! form the ported modules use. CPython seeds with `abs(n)` split into 32-bit
//! little-endian words fed to `init_by_array`.

const N: usize = 624;
const M: usize = 397;
const MATRIX_A: u32 = 0x9908_b0df;
const UPPER_MASK: u32 = 0x8000_0000;
const LOWER_MASK: u32 = 0x7fff_ffff;

#[derive(Clone)]
pub struct PyRandom {
    mt: [u32; N],
    mti: usize,
    /// `Random.gauss`'s cached second value
    gauss_next: Option<f64>,
}

impl PyRandom {
    /// `random.Random(seed)` for an integer seed (any sign; CPython uses |seed|).
    pub fn new(seed: i128) -> Self {
        let mut n = seed.unsigned_abs();
        let mut key: Vec<u32> = Vec::new();
        while n > 0 {
            key.push((n & 0xFFFF_FFFF) as u32);
            n >>= 32;
        }
        if key.is_empty() {
            key.push(0);
        }
        let mut r = PyRandom { mt: [0; N], mti: N + 1, gauss_next: None };
        r.init_by_array(&key);
        r
    }

    /// `random.Random(int.from_bytes(data, "big"))` for a non-negative integer
    /// of any size (e.g. a hashlib digest, as `sources/_second_reading*.py` seed).
    pub fn from_be_bytes(data: &[u8]) -> Self {
        // little-endian 32-bit words of the integer, most significant zero words dropped
        let mut key: Vec<u32> = data
            .rchunks(4)
            .map(|c| c.iter().fold(0u32, |acc, &b| (acc << 8) | b as u32))
            .collect();
        while key.len() > 1 && key[key.len() - 1] == 0 {
            key.pop();
        }
        if key.is_empty() {
            key.push(0);
        }
        let mut r = PyRandom { mt: [0; N], mti: N + 1, gauss_next: None };
        r.init_by_array(&key);
        r
    }

    fn init_genrand(&mut self, s: u32) {
        self.mt[0] = s;
        for i in 1..N {
            let prev = self.mt[i - 1];
            self.mt[i] = 1_812_433_253u32
                .wrapping_mul(prev ^ (prev >> 30))
                .wrapping_add(i as u32);
        }
        self.mti = N;
    }

    fn init_by_array(&mut self, key: &[u32]) {
        // `init_genrand(19650218)` is the same state for every seed: computed once.
        static BASE: std::sync::OnceLock<[u32; N]> = std::sync::OnceLock::new();
        self.mt = *BASE.get_or_init(|| {
            let mut r = PyRandom { mt: [0; N], mti: N + 1, gauss_next: None };
            r.init_genrand(19_650_218);
            r.mt
        });
        self.mti = N;
        let mut i = 1usize;
        let mut j = 0usize;
        let len = key.len();
        let mut k = if N > len { N } else { len };
        while k > 0 {
            let prev = self.mt[i - 1];
            self.mt[i] = (self.mt[i] ^ (prev ^ (prev >> 30)).wrapping_mul(1_664_525))
                .wrapping_add(key[j])
                .wrapping_add(j as u32);
            i += 1;
            j += 1;
            if i >= N {
                self.mt[0] = self.mt[N - 1];
                i = 1;
            }
            if j >= len {
                j = 0;
            }
            k -= 1;
        }
        k = N - 1;
        while k > 0 {
            let prev = self.mt[i - 1];
            self.mt[i] = (self.mt[i] ^ (prev ^ (prev >> 30)).wrapping_mul(1_566_083_941))
                .wrapping_sub(i as u32);
            i += 1;
            if i >= N {
                self.mt[0] = self.mt[N - 1];
                i = 1;
            }
            k -= 1;
        }
        self.mt[0] = 0x8000_0000;
    }

    /// `genrand_uint32`
    pub fn next_u32(&mut self) -> u32 {
        if self.mti >= N {
            let mag01 = [0u32, MATRIX_A];
            let mut kk = 0;
            while kk < N - M {
                let y = (self.mt[kk] & UPPER_MASK) | (self.mt[kk + 1] & LOWER_MASK);
                self.mt[kk] = self.mt[kk + M] ^ (y >> 1) ^ mag01[(y & 1) as usize];
                kk += 1;
            }
            while kk < N - 1 {
                let y = (self.mt[kk] & UPPER_MASK) | (self.mt[kk + 1] & LOWER_MASK);
                self.mt[kk] = self.mt[kk + M - N] ^ (y >> 1) ^ mag01[(y & 1) as usize];
                kk += 1;
            }
            let y = (self.mt[N - 1] & UPPER_MASK) | (self.mt[0] & LOWER_MASK);
            self.mt[N - 1] = self.mt[M - 1] ^ (y >> 1) ^ mag01[(y & 1) as usize];
            self.mti = 0;
        }
        let mut y = self.mt[self.mti];
        self.mti += 1;
        y ^= y >> 11;
        y ^= (y << 7) & 0x9d2c_5680;
        y ^= (y << 15) & 0xefc6_0000;
        y ^= y >> 18;
        y
    }

    /// `random()`: 53-bit float in [0, 1).
    pub fn random(&mut self) -> f64 {
        let a = (self.next_u32() >> 5) as f64;
        let b = (self.next_u32() >> 6) as f64;
        (a * 67_108_864.0 + b) * (1.0 / 9_007_199_254_740_992.0)
    }

    /// `getrandbits(k)` for 0 <= k <= 64.
    pub fn getrandbits(&mut self, k: u32) -> u64 {
        assert!(k <= 64);
        if k == 0 {
            return 0;
        }
        if k <= 32 {
            return (self.next_u32() >> (32 - k)) as u64;
        }
        // little-endian 32-bit words; the last (most significant) word is
        // truncated to the remaining bits
        let lo = self.next_u32() as u64;
        let rem = k - 32;
        let hi = (self.next_u32() >> (32 - rem)) as u64;
        lo | (hi << 32)
    }

    /// `_randbelow_with_getrandbits(n)`, n > 0.
    pub fn randbelow(&mut self, n: u64) -> u64 {
        assert!(n > 0);
        let k = 64 - n.leading_zeros(); // n.bit_length()
        let mut r = self.getrandbits(k);
        while r >= n {
            r = self.getrandbits(k);
        }
        r
    }

    /// `randrange(stop)`
    pub fn randrange(&mut self, stop: i64) -> i64 {
        assert!(stop > 0, "empty range for randrange()");
        self.randbelow(stop as u64) as i64
    }

    /// `randrange(start, stop)` (step 1)
    pub fn randrange2(&mut self, start: i64, stop: i64) -> i64 {
        let width = stop - start;
        assert!(width > 0, "empty range for randrange()");
        start + self.randbelow(width as u64) as i64
    }

    /// `randrange(start, stop, step)`
    pub fn randrange3(&mut self, start: i64, stop: i64, step: i64) -> i64 {
        if step == 1 {
            return self.randrange2(start, stop);
        }
        let width = stop - start;
        assert!(step != 0);
        let n = if step > 0 { (width + step - 1).div_euclid(step) } else { (width + step + 1).div_euclid(step) };
        assert!(n > 0, "empty range for randrange()");
        start + step * self.randbelow(n as u64) as i64
    }

    /// `randint(a, b)` == `randrange(a, b + 1)`
    pub fn randint(&mut self, a: i64, b: i64) -> i64 {
        self.randrange2(a, b + 1)
    }

    /// `choice(seq)` -> the chosen index
    pub fn choice_index(&mut self, len: usize) -> usize {
        assert!(len > 0, "Cannot choose from an empty sequence");
        self.randbelow(len as u64) as usize
    }

    /// `uniform(a, b)` == `a + (b - a) * random()`
    pub fn uniform(&mut self, a: f64, b: f64) -> f64 {
        a + (b - a) * self.random()
    }

    /// `gauss(mu, sigma)` (Box-Muller with a cached second value; not thread-safe in CPython either).
    pub fn gauss(&mut self, mu: f64, sigma: f64) -> f64 {
        let z = match self.gauss_next.take() {
            Some(z) => z,
            None => {
                let x2pi = self.random() * std::f64::consts::TAU;
                let g2rad = (-2.0 * (1.0 - self.random()).ln()).sqrt();
                self.gauss_next = Some(crate::pyfloat::sin(x2pi) * g2rad);
                crate::pyfloat::cos(x2pi) * g2rad
            }
        };
        mu + z * sigma
    }

    /// `choices(population, weights=weights)[0]` -> the chosen index: the
    /// weights accumulated left to right (`itertools.accumulate`, a plain fold),
    /// then `bisect_right(cum, random() * total, 0, n - 1)`.
    pub fn choices_weighted_index(&mut self, weights: &[f64]) -> usize {
        let n = weights.len();
        assert!(n > 0, "Cannot choose from an empty population");
        let mut cum = Vec::with_capacity(n);
        let mut acc = 0.0f64;
        for (i, &w) in weights.iter().enumerate() {
            acc = if i == 0 { w } else { acc + w };
            cum.push(acc);
        }
        let total = cum[n - 1] + 0.0;
        assert!(total > 0.0, "Total of weights must be greater than zero");
        let x = self.random() * total;
        // bisect_right over cum[0..hi], hi = n - 1
        let (mut lo, mut hi) = (0usize, n - 1);
        while lo < hi {
            let mid = (lo + hi) / 2;
            if x < cum[mid] { hi = mid } else { lo = mid + 1 }
        }
        lo
    }

    /// `sample(range(n), k)` -> the chosen indices, in CPython's order (the
    /// pool method for small populations, the set method otherwise).
    pub fn sample_indices(&mut self, n: usize, k: usize) -> Vec<usize> {
        assert!(k <= n, "Sample larger than population or is negative");
        let mut setsize = 21usize;
        if k > 5 {
            // 4 ** ceil(log(k * 3, 4)), with log(x, 4) = ln(x) / ln(4) as CPython computes it
            let e = ((k as f64 * 3.0).ln() / 4f64.ln()).ceil() as u32;
            setsize += 4usize.pow(e);
        }
        let mut out = Vec::with_capacity(k);
        if n <= setsize {
            let mut pool: Vec<usize> = (0..n).collect();
            for i in 0..k {
                let j = self.randbelow((n - i) as u64) as usize;
                out.push(pool[j]);
                pool[j] = pool[n - i - 1];
            }
        } else {
            let mut selected = std::collections::HashSet::new();
            for _ in 0..k {
                let mut j = self.randbelow(n as u64) as usize;
                while selected.contains(&j) {
                    j = self.randbelow(n as u64) as usize;
                }
                selected.insert(j);
                out.push(j);
            }
        }
        out
    }

    /// `shuffle(x)` in place.
    pub fn shuffle<T>(&mut self, x: &mut [T]) {
        for i in (1..x.len()).rev() {
            let j = self.randbelow((i + 1) as u64) as usize;
            x.swap(i, j);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    // Reference values printed by CPython 3.13:
    //   r = random.Random(s); [r.random() for _ in range(3)], r.getrandbits(32), ...
    #[test]
    fn random_matches_cpython_seed_0() {
        let mut r = PyRandom::new(0);
        assert_eq!(r.random(), 0.8444218515250481);
        assert_eq!(r.random(), 0.7579544029403025);
        assert_eq!(r.random(), 0.420571580830845);
    }

    #[test]
    fn random_matches_cpython_seed_42() {
        let mut r = PyRandom::new(42);
        assert_eq!(r.random(), 0.6394267984578837);
        assert_eq!(r.random(), 0.025010755222666936);
    }

    #[test]
    fn methods_match_cpython_multiword_seed() {
        let mut r = PyRandom::new((1i128 << 40) + 12345);
        assert_eq!(r.random(), 0.31036222241287226);
        assert_eq!(r.getrandbits(40), 493462063);
        assert_eq!(r.randrange(1000), 546);
        assert_eq!(r.randrange3(3, 99, 7), 17);
        assert_eq!(r.randint(-5, 5), -2);
        assert_eq!(r.gauss(0.0, 1.0), 1.2489101920412802);
        assert_eq!(r.gauss(2.0, 3.0), 6.424715656484596);
        assert_eq!(r.uniform(1.0, 4.0), 3.0027868320399893);
        let mut x: Vec<i32> = (0..10).collect();
        r.shuffle(&mut x);
        assert_eq!(x, vec![6, 7, 8, 5, 3, 2, 1, 0, 4, 9]);
        assert_eq!(r.randrange(1 << 33), 7655251975);
    }

    #[test]
    fn big_int_seed_from_digest() {
        // sha256(b"axibridge")
        let hex = "8526b1557934995381520256126aa432e1a412a614259ccd387c4186d9a8e6af";
        let d: Vec<u8> = (0..32).map(|i| u8::from_str_radix(&hex[2 * i..2 * i + 2], 16).unwrap()).collect();
        let mut r = PyRandom::from_be_bytes(&d);
        assert_eq!(r.random(), 0.3496323937706075);
        assert_eq!(r.random(), 0.47077049534176385);
        let mut r = PyRandom::from_be_bytes(&[0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1, 2]);
        assert_eq!(r.random(), 0.6536579270711469);
    }

    #[test]
    fn negative_seed_is_abs() {
        let mut a = PyRandom::new(-42);
        let mut b = PyRandom::new(42);
        assert_eq!(a.random(), b.random());
    }
}
