//! numpy's `np.random.default_rng`: `SeedSequence` → `PCG64` → `Generator`, draw for draw.
//!
//! The gesture kits seed every stream with `np.random.default_rng(seed)` (an int, or a list of
//! ints such as `[seed, i, 1]` or CRC-32 tags), so a port reproduces the drawing only if every
//! draw is the same number, drawn in the same order by the same method. Each method here follows
//! numpy 2.2's C (`distributions.c`, `pcg64.h`, `bit_generator.pyx`, `_generator.pyx`):
//!
//! * `SeedSequence`: the entropy as uint32 words (an int splits into little-endian 32-bit words,
//!   0 is one word, a list concatenates its items' words), the 4-word pool built by `hashmix` /
//!   `mix`, and `generate_state(4, uint64)`;
//! * `PCG64`: 128-bit LCG, step then XSL-RR output; `next_uint32` keeps the high half of a 64-bit
//!   draw for the NEXT 32-bit call (`has_uint32`), so 32-bit users (`integers` below 2^32,
//!   `permutation`) and 64-bit users (`random`, `normal`) interleave through that buffer;
//! * `random` = `(next64 >> 11) * 2^-53`, `uniform(lo, hi)` = `fma(hi - lo, random, lo)` (the wheel's C
//!   is FMA-contracted, like `normal`'s `loc + scale * z` and the ziggurat's wedge test);
//! * `integers(n)`: Lemire's bounded method on 32-bit draws when `n - 1 <= 0xFFFFFFFF`;
//! * `choice(k, p)`: one `random()`, then `searchsorted(cumsum(p) / cdf[-1], u, 'right')`;
//! * `normal`: the 256-region ziggurat with numpy's own tables (`data/ziggurat.bin`, extracted
//!   from the installed wheel by `parity/export_ziggurat.py`);
//! * `permutation(n)`: Fisher-Yates from the end with `random_interval` (masked rejection).
//!
//! Checked against numpy itself, stream by stream, by `parity/gesture.py --rng`.

const MULT_HI: u64 = 2549297995355413924;
const MULT_LO: u64 = 4865540595714422341;

const INIT_A: u32 = 0x43b0_d7e5;
const MULT_A: u32 = 0x931e_8875;
const INIT_B: u32 = 0x8b51_f9dd;
const MULT_B: u32 = 0x58f3_8ded;
const MIX_MULT_L: u32 = 0xca01_f9dd;
const MIX_MULT_R: u32 = 0x4973_f715;
const XSHIFT: u32 = 16;
const POOL: usize = 4;

/// One seed item as `_coerce_to_uint32_array` sees it.
#[derive(Clone, Copy, Debug)]
pub enum SeedItem {
    Int(u128),
}

fn int_words(mut n: u128, out: &mut Vec<u32>) {
    if n == 0 {
        out.push(0);
        return;
    }
    while n > 0 {
        out.push((n & 0xFFFF_FFFF) as u32);
        n >>= 32;
    }
}

fn hashmix(value: u32, hash_const: &mut u32) -> u32 {
    let mut v = value ^ *hash_const;
    *hash_const = hash_const.wrapping_mul(MULT_A);
    v = v.wrapping_mul(*hash_const);
    v ^ (v >> XSHIFT)
}

fn mix(x: u32, y: u32) -> u32 {
    let r = MIX_MULT_L.wrapping_mul(x).wrapping_sub(MIX_MULT_R.wrapping_mul(y));
    r ^ (r >> XSHIFT)
}

/// `SeedSequence(entropy).generate_state(n64, np.uint64)`.
pub fn seed_sequence_state(entropy: &[u32], n64: usize) -> Vec<u64> {
    let mut pool = [0u32; POOL];
    let mut hc = INIT_A;
    for (i, slot) in pool.iter_mut().enumerate() {
        *slot = hashmix(if i < entropy.len() { entropy[i] } else { 0 }, &mut hc);
    }
    for i_src in 0..POOL {
        for i_dst in 0..POOL {
            if i_src != i_dst {
                let h = hashmix(pool[i_src], &mut hc);
                pool[i_dst] = mix(pool[i_dst], h);
            }
        }
    }
    for &e in entropy.iter().skip(POOL) {
        for i_dst in 0..POOL {
            let h = hashmix(e, &mut hc);
            pool[i_dst] = mix(pool[i_dst], h);
        }
    }
    let mut hb = INIT_B;
    let words: Vec<u32> = (0..2 * n64)
        .map(|i| {
            let mut v = pool[i % POOL] ^ hb;
            hb = hb.wrapping_mul(MULT_B);
            v = v.wrapping_mul(hb);
            v ^ (v >> XSHIFT)
        })
        .collect();
    words.chunks_exact(2).map(|w| w[0] as u64 | (w[1] as u64) << 32).collect()
}

/// numpy's `Generator(PCG64(seed))`.
#[derive(Clone, Debug)]
pub struct Rng {
    state: u128,
    inc: u128,
    has_u32: bool,
    u32_buf: u32,
}

const MULT: u128 = (MULT_HI as u128) << 64 | MULT_LO as u128;

impl Rng {
    /// `np.random.default_rng(n)` for a non-negative int seed.
    pub fn from_int(n: u128) -> Rng {
        Rng::from_items(&[SeedItem::Int(n)])
    }

    /// `np.random.default_rng([a, b, ...])` (each a non-negative int).
    pub fn from_items(items: &[SeedItem]) -> Rng {
        let mut words = Vec::new();
        for it in items {
            match *it {
                SeedItem::Int(n) => int_words(n, &mut words),
            }
        }
        Rng::from_entropy_words(&words)
    }

    pub fn from_entropy_words(words: &[u32]) -> Rng {
        let v = seed_sequence_state(words, 4);
        let initstate = (v[0] as u128) << 64 | v[1] as u128;
        let initseq = (v[2] as u128) << 64 | v[3] as u128;
        let mut r = Rng { state: 0, inc: (initseq << 1) | 1, has_u32: false, u32_buf: 0 };
        r.step();
        r.state = r.state.wrapping_add(initstate);
        r.step();
        r
    }

    /// (state, inc) as `bit_generator.state["state"]` reports them (for the parity check).
    pub fn raw_state(&self) -> (u128, u128) {
        (self.state, self.inc)
    }

    #[inline]
    fn step(&mut self) {
        self.state = self.state.wrapping_mul(MULT).wrapping_add(self.inc);
    }

    #[inline]
    pub fn next_u64(&mut self) -> u64 {
        self.step();
        let s = self.state;
        let x = ((s >> 64) as u64) ^ (s as u64);
        x.rotate_right((s >> 122) as u32)
    }

    #[inline]
    pub fn next_u32(&mut self) -> u32 {
        if self.has_u32 {
            self.has_u32 = false;
            return self.u32_buf;
        }
        let n = self.next_u64();
        self.has_u32 = true;
        self.u32_buf = (n >> 32) as u32;
        n as u32
    }

    /// `Generator.random()`.
    #[inline]
    pub fn random(&mut self) -> f64 {
        (self.next_u64() >> 11) as f64 * (1.0 / 9007199254740992.0)
    }

    /// `Generator.uniform(low, high)` (scalar low and high; one draw per element when given a size).
    /// `random_uniform` is `lower + range * next_double`, FMA-contracted in the wheel (measured).
    #[inline]
    pub fn uniform(&mut self, low: f64, high: f64) -> f64 {
        let range = high - low;
        range.mul_add(self.random(), low)
    }

    /// `random_bounded_uint64_fill` for one value in `[0, rng]` (inclusive), unmasked (Lemire).
    pub fn bounded(&mut self, rng: u64) -> u64 {
        if rng == 0 {
            return 0;
        }
        if rng <= 0xFFFF_FFFF {
            if rng == 0xFFFF_FFFF {
                return self.next_u32() as u64;
            }
            let rng_excl = rng as u32 + 1;
            let mut m = self.next_u32() as u64 * rng_excl as u64;
            let mut leftover = m as u32;
            if leftover < rng_excl {
                let threshold = (u32::MAX - rng as u32) % rng_excl;
                while leftover < threshold {
                    m = self.next_u32() as u64 * rng_excl as u64;
                    leftover = m as u32;
                }
            }
            return m >> 32;
        }
        if rng == u64::MAX {
            return self.next_u64();
        }
        let rng_excl = rng + 1;
        let mut m = self.next_u64() as u128 * rng_excl as u128;
        let mut leftover = m as u64;
        if leftover < rng_excl {
            let threshold = (u64::MAX - rng) % rng_excl;
            while leftover < threshold {
                m = self.next_u64() as u128 * rng_excl as u128;
                leftover = m as u64;
            }
        }
        (m >> 64) as u64
    }

    /// `Generator.choice(len(p), size=k, replace=False, p=p)`: rounds of `random(k - found)` against
    /// the cdf of p with the found entries zeroed; each round keeps the first occurrence of each new
    /// index, in draw order.
    pub fn choice_noreplace_p(&mut self, p: &[f64], k: usize) -> Result<Vec<usize>, String> {
        if k > p.len() {
            return Err("Cannot take a larger sample than population when replace is False".into());
        }
        if p.iter().filter(|&&x| x > 0.0).count() < k {
            return Err("Fewer non-zero entries in p than size".into());
        }
        let mut p = p.to_vec();
        let mut found: Vec<usize> = Vec::new();
        while found.len() < k {
            let x: Vec<f64> = (0..k - found.len()).map(|_| self.random()).collect();
            for &j in &found {
                p[j] = 0.0;
            }
            let mut cdf = Vec::with_capacity(p.len());
            let mut acc = 0.0;
            for (i, &v) in p.iter().enumerate() {
                acc = if i == 0 { v } else { acc + v };
                cdf.push(acc);
            }
            let last = cdf[cdf.len() - 1];
            for c in &mut cdf {
                *c /= last;
            }
            let mut seen: Vec<usize> = Vec::new();
            for u in x {
                let j = cdf.partition_point(|&c| c <= u);
                if !seen.contains(&j) {
                    seen.push(j);
                }
            }
            found.extend(seen);
        }
        Ok(found)
    }

    /// `Generator.standard_gamma(shape)` for shape > 1 (Marsaglia and Tsang, numpy's
    /// `random_standard_gamma`). The wheel fuses `V = 1 + c * X` (measured: the plain form misses 589
    /// of 600 streams); the two acceptance tests are written as clang contracts them (they never
    /// changed a decision in 180,000 draws).
    pub fn standard_gamma(&mut self, shape: f64) -> f64 {
        assert!(shape > 1.0, "standard_gamma: only shape > 1 is ported");
        let b = shape - 1.0 / 3.0;
        let c = 1.0 / (9.0 * b).sqrt();
        loop {
            let (x, mut v) = loop {
                let x = self.standard_normal();
                let v = c.mul_add(x, 1.0);
                if v > 0.0 {
                    break (x, v);
                }
            };
            v = v * v * v;
            let u = self.random();
            if u < (-(0.0331 * (x * x))).mul_add(x * x, 1.0) {
                return b * v;
            }
            let lu = if u > 0.0 { u.ln() } else { f64::NEG_INFINITY };
            if lu < (0.5 * x).mul_add(x, b * (1.0 - v + v.ln())) {
                return b * v;
            }
        }
    }

    /// `Generator.gamma(shape, scale)`.
    pub fn gamma(&mut self, shape: f64, scale: f64) -> f64 {
        scale * self.standard_gamma(shape)
    }

    /// `Generator.integers(low, high)` = a value in `[low, high)`.
    pub fn integers_range(&mut self, low: i64, high: i64) -> i64 {
        low + self.bounded((high - 1 - low) as u64) as i64
    }

    /// `Generator.integers(n)` = a value in `[0, n)`; `n >= 1`.
    pub fn integers(&mut self, n: u64) -> u64 {
        self.bounded(n - 1)
    }

    /// `Generator.choice(len(p), p=p)` with size None: the index drawn.
    pub fn choice_p(&mut self, p: &[f64]) -> usize {
        let mut cdf = Vec::with_capacity(p.len());
        let mut acc = 0.0;
        for (i, &x) in p.iter().enumerate() {
            acc = if i == 0 { x } else { acc + x };
            cdf.push(acc);
        }
        let last = cdf[cdf.len() - 1];
        for c in &mut cdf {
            *c /= last;
        }
        let u = self.random();
        // searchsorted(side="right"): the first index whose value is > u
        cdf.partition_point(|&c| c <= u)
    }

    /// `Generator.standard_normal()`: numpy's ziggurat.
    pub fn standard_normal(&mut self) -> f64 {
        let z = ziggurat();
        loop {
            let mut r = self.next_u64();
            let idx = (r & 0xff) as usize;
            r >>= 8;
            let sign = r & 0x1;
            let rabs = (r >> 1) & 0x000f_ffff_ffff_ffff;
            let mut x = rabs as f64 * z.wi[idx];
            if sign & 0x1 != 0 {
                x = -x;
            }
            if rabs < z.ki[idx] {
                return x;
            }
            if idx == 0 {
                loop {
                    let xx = -ZIGGURAT_NOR_INV_R * libm_log1p(-self.random());
                    let yy = -libm_log1p(-self.random());
                    if yy + yy > xx * xx {
                        return if (rabs >> 8) & 0x1 != 0 { -(ZIGGURAT_NOR_R + xx) } else { ZIGGURAT_NOR_R + xx };
                    }
                }
            } else {
                // compiled with FMA contraction in the wheel (see the --rng check)
                let u = self.random();
                if (z.fi[idx - 1] - z.fi[idx]).mul_add(u, z.fi[idx]) < libm_exp(-0.5 * x * x) {
                    return x;
                }
            }
        }
    }

    /// `Generator.normal(loc, scale)`: `loc + scale * z`, FMA-contracted in the wheel (measured).
    #[inline]
    pub fn normal(&mut self, loc: f64, scale: f64) -> f64 {
        scale.mul_add(self.standard_normal(), loc)
    }

    /// `random_interval(max)`: masked rejection, 32-bit draws when `max` fits.
    pub fn interval(&mut self, max: u64) -> u64 {
        if max == 0 {
            return 0;
        }
        let mut mask = max;
        mask |= mask >> 1;
        mask |= mask >> 2;
        mask |= mask >> 4;
        mask |= mask >> 8;
        mask |= mask >> 16;
        mask |= mask >> 32;
        if max <= 0xFFFF_FFFF {
            loop {
                let v = self.next_u32() as u64 & mask;
                if v <= max {
                    return v;
                }
            }
        }
        loop {
            let v = self.next_u64() & mask;
            if v <= max {
                return v;
            }
        }
    }

    /// `Generator.choice(pop, size, replace=False)` without `p` (shuffle on): Floyd's algorithm over
    /// a linear-probing hash set, then `_shuffle_int(size, 1)`; for pop > 10,000 with size > pop / 50
    /// a tail shuffle of `arange(pop)` instead. Both draw with `random_bounded_uint64(0, j)` (Lemire).
    pub fn choice_noreplace(&mut self, pop: usize, size: usize) -> Result<Vec<usize>, String> {
        if size > pop {
            return Err("Cannot take a larger sample than population when replace is False".into());
        }
        let (pop, size) = (pop as u64, size as u64);
        let mut idx: Vec<u64>;
        if pop > 10_000 && size > pop / 50 {
            let mut a: Vec<u64> = (0..pop).collect();
            let first = (pop - size).max(1);
            for i in (first..pop).rev() {
                let j = self.bounded(i) as usize;
                a.swap(i as usize, j);
            }
            idx = a[(pop - size) as usize..].to_vec();
        } else {
            idx = vec![0; size as usize];
            let set_size = (1.2 * size as f64) as u64;
            let mut mask = set_size;
            for sh in [1, 2, 4, 8, 16, 32] {
                mask |= mask >> sh;
            }
            let mut hash = vec![u64::MAX; (mask + 1) as usize];
            for j in (pop - size)..pop {
                let val = self.bounded(j);
                let mut loc = val & mask;
                while hash[loc as usize] != u64::MAX && hash[loc as usize] != val {
                    loc = (loc + 1) & mask;
                }
                if hash[loc as usize] == u64::MAX {
                    hash[loc as usize] = val;
                    idx[(j + size - pop) as usize] = val;
                } else {
                    loc = j & mask;
                    while hash[loc as usize] != u64::MAX {
                        loc = (loc + 1) & mask;
                    }
                    hash[loc as usize] = j;
                    idx[(j + size - pop) as usize] = j;
                }
            }
            for i in (1..size).rev() {
                let j = self.bounded(i) as usize;
                idx.swap(i as usize, j);
            }
        }
        Ok(idx.into_iter().map(|x| x as usize).collect())
    }

    /// `Generator.shuffle(list)` (and of a 1-D array): `random_interval(i)` from the end.
    pub fn shuffle<T>(&mut self, v: &mut [T]) {
        for i in (1..v.len()).rev() {
            let j = self.interval(i as u64) as usize;
            v.swap(i, j);
        }
    }

    /// `Generator.permutation(n)` (an int): `arange(n)` shuffled.
    pub fn permutation(&mut self, n: usize) -> Vec<usize> {
        let mut a: Vec<usize> = (0..n).collect();
        for i in (1..n).rev() {
            let j = self.interval(i as u64) as usize;
            a.swap(i, j);
        }
        a
    }
}

const ZIGGURAT_NOR_R: f64 = 3.6541528853610087963519472518;
const ZIGGURAT_NOR_INV_R: f64 = 0.27366123732975827203338247596;

struct Ziggurat {
    ki: [u64; 256],
    wi: [f64; 256],
    fi: [f64; 256],
}

static ZIGGURAT_BIN: &[u8] = include_bytes!("../../data/ziggurat.bin");

fn ziggurat() -> &'static Ziggurat {
    static Z: std::sync::OnceLock<Ziggurat> = std::sync::OnceLock::new();
    Z.get_or_init(|| {
        let b = ZIGGURAT_BIN;
        assert_eq!(b.len(), 256 * 24, "data/ziggurat.bin");
        let mut z = Ziggurat { ki: [0; 256], wi: [0.0; 256], fi: [0.0; 256] };
        for i in 0..256 {
            z.ki[i] = u64::from_le_bytes(b[8 * i..8 * i + 8].try_into().unwrap());
            z.wi[i] = f64::from_le_bytes(b[2048 + 8 * i..2048 + 8 * i + 8].try_into().unwrap());
            z.fi[i] = f64::from_le_bytes(b[4096 + 8 * i..4096 + 8 * i + 8].try_into().unwrap());
        }
        z
    })
}

extern "C" {
    fn log1p(x: f64) -> f64;
    fn exp(x: f64) -> f64;
}

#[inline(never)]
fn libm_log1p(x: f64) -> f64 {
    unsafe { log1p(x) }
}

#[inline(never)]
fn libm_exp(x: f64) -> f64 {
    unsafe { exp(x) }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn known_state_of_default_rng_zero() {
        // np.random.default_rng(0).bit_generator.state["state"]
        let r = Rng::from_int(0);
        let (s, inc) = r.raw_state();
        assert_eq!(s, 35399562948360463058890781895381311971);
        assert_eq!(inc, 87136372517582989555478159403783844777);
    }
}
